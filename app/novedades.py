"""Datos, filtros y agrupaciones de la interfaz «Mesa de luz».

Las fotos se leen como filas ligeras (:class:`Foto`), nunca como ``Asset``: las
vistas mezclan búsquedas y ``raw_metadata`` pesa demasiado. Las copias de una
misma foto (mismo ``(agency, external_id)`` en búsquedas distintas del usuario)
se muestran una sola vez; cuando hay una búsqueda de fotógrafo, manda esa.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import and_, case, func, or_, select, tuple_, update
from sqlalchemy.orm import Session

from . import services
from .models import GRUPO_POR_DEFECTO, KIND_PHOTOGRAPHER, Asset, Search, SearchGroup


def _aware(value: datetime | None) -> datetime | None:
    """SQLite devuelve fechas sin zona; se leen siempre como UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@dataclass
class Foto:
    """Fila ligera de una foto, con lo justo para pintarla en la mesa."""

    id: int
    search_id: int
    search_name: str
    agency: str
    external_id: str
    title: str | None
    caption: str | None
    photographer: str | None
    thumbnail_path: str | None
    width: int | None
    height: int | None
    seen_at: datetime | None
    downloaded_at: datetime
    fecha: datetime
    nueva: bool = False

    @property
    def proporcion(self) -> float:
        """Ancho/alto redondeado a 3 decimales; 1.5 (3:2) si falta una medida."""
        if not self.width or not self.height:
            return 1.5
        return round(self.width / self.height, 3)

    @property
    def titular(self) -> str:
        """``title`` (o ``caption`` si no hay) en una línea de 90 como mucho."""
        texto = (self.title or self.caption or "").strip()
        if len(texto) <= 90:
            return texto
        corte = texto[:90]
        if " " in corte:
            corte = corte.rsplit(" ", 1)[0]
        else:
            corte = texto[:89]
        return corte.rstrip() + "…"


@dataclass
class Reportaje:
    """Fotos de una misma búsqueda, día y titular, agrupadas en la mesa."""

    search_id: int
    search_name: str
    agency: str
    titular: str
    fecha: datetime
    fotos: list[Foto]


@dataclass
class Dia:
    dia: date
    fotos: list[Foto]

    @property
    def busquedas(self) -> list[str]:
        nombres: list[str] = []
        vistos: set[str] = set()
        for foto in self.fotos:
            if foto.search_name not in vistos:
                vistos.add(foto.search_name)
                nombres.append(foto.search_name)
        return nombres


@dataclass
class FilaLateral:
    id: int
    name: str
    agency: str
    enabled: bool
    running: bool
    error: str | None
    ultima: datetime | None
    nuevas: int


@dataclass
class GrupoLateral:
    id: int
    titulo: str
    filas: list[FilaLateral]


@dataclass
class Lateral:
    grupos: list[GrupoLateral]
    nuevas: int
    total: int


# Las columnas que necesita una Foto, en el orden en que las lee _foto_de_fila.
_COLUMNAS_FOTO = (
    Asset.id,
    Asset.search_id,
    Search.name,
    Asset.agency,
    Asset.external_id,
    Asset.title,
    Asset.caption,
    Asset.photographer,
    Asset.thumbnail_path,
    Asset.width,
    Asset.height,
    Asset.seen_at,
    Asset.downloaded_at,
    func.coalesce(Asset.captured_at, Asset.downloaded_at),
    Search.kind,
)


def _foto_de_fila(fila) -> Foto:
    vistas = _aware(fila[11]) if fila[11] is not None else None
    descargada = _aware(fila[12])
    return Foto(
        id=fila[0],
        search_id=fila[1],
        search_name=fila[2],
        agency=fila[3],
        external_id=fila[4],
        title=fila[5],
        caption=fila[6],
        photographer=fila[7],
        thumbnail_path=fila[8],
        width=fila[9],
        height=fila[10],
        seen_at=vistas,
        downloaded_at=descargada,
        fecha=_aware(fila[13]) or descargada,
    )


def _es_nueva(foto: Foto, frontera: datetime | None) -> bool:
    if frontera is None or foto.seen_at is not None:
        return False
    return foto.downloaded_at > _aware(frontera)


def _clave_copia(foto: Foto) -> tuple[str, str]:
    return (foto.agency, foto.external_id)


def _sin_copias(filas, fronteras: dict[int, datetime | None] | None = None) -> list[Foto]:
    """Elige una fila por foto y le marca ``nueva`` si lo es ella o una copia.

    ``filas`` son tuplas ``(Foto, kind)``. Preferencia: búsqueda de fotógrafo
    antes que de texto y, a igualdad, ``id`` menor.
    """
    grupos: dict[tuple[str, str], list[tuple[Foto, str, bool]]] = {}
    for foto, kind in filas:
        nueva = False
        if fronteras is not None:
            nueva = _es_nueva(foto, fronteras.get(foto.search_id))
        grupos.setdefault(_clave_copia(foto), []).append((foto, kind, nueva))

    elegidas: list[Foto] = []
    for copias in grupos.values():
        elegida = min(
            copias,
            key=lambda item: (0 if item[1] == KIND_PHOTOGRAPHER else 1, item[0].id),
        )
        foto = elegida[0]
        foto.nueva = any(nueva for _f, _k, nueva in copias)
        elegidas.append(foto)
    return elegidas


def _ordenar(fotos: list[Foto]) -> list[Foto]:
    """De fecha más nueva a más vieja y, a igualdad, ``id`` descendente."""
    return sorted(fotos, key=lambda f: (f.fecha, f.id), reverse=True)


_FECHA = func.coalesce(Asset.captured_at, Asset.downloaded_at)
_MES = func.strftime("%Y-%m", _FECHA)


def _del_usuario(stmt, user_id: int, agencia: str = ""):
    stmt = stmt.join(Search, Asset.search_id == Search.id).where(Search.user_id == user_id)
    return stmt.where(Asset.agency == agencia) if agencia else stmt


def _con_sus_copias(session: Session, user_id: int, agencia: str, condicion) -> list[tuple[Foto, str]]:
    """Las fotos que cumplen ``condicion`` y todas sus copias, con el tipo de búsqueda.

    Hacen falta todas las copias para elegir cuál se enseña, pero no el resto del
    archivo: cargarlo entero hacía esperar a cada página.
    """
    externos = _del_usuario(select(Asset.external_id), user_id, agencia).where(condicion)
    filas = session.execute(
        _del_usuario(select(*_COLUMNAS_FOTO), user_id, agencia).where(Asset.external_id.in_(externos))
    )
    return [(_foto_de_fila(fila), fila[14]) for fila in filas]


# --- fronteras y novedades --------------------------------------------------
def _frontera_de_cookie(valor) -> datetime | None:
    if not isinstance(valor, str) or not valor:
        return None
    try:
        return _aware(datetime.fromisoformat(valor))
    except ValueError:
        return None


def fronteras(session: Session, user_id: int, cookie: dict) -> dict[int, datetime | None]:
    """Frontera efectiva de cada búsqueda del usuario.

    Si la búsqueda está en la cookie manda su valor (vacío o ilegible = None);
    si no, se usa ``Search.seen_at``.
    """
    datos = cookie if isinstance(cookie, dict) else {}
    resultado: dict[int, datetime | None] = {}
    for search_id, seen_at in session.execute(
        select(Search.id, Search.seen_at).where(Search.user_id == user_id)
    ):
        clave = str(search_id)
        if clave in datos:
            resultado[search_id] = _frontera_de_cookie(datos[clave])
        else:
            resultado[search_id] = _aware(seen_at)
    return resultado


def fotos_nuevas(
    session: Session, user_id: int, fronteras: dict, agencia: str = ""
) -> list[Foto]:
    llegadas = [
        and_(Asset.search_id == search_id, Asset.downloaded_at > _aware(frontera))
        for search_id, frontera in fronteras.items()
        if frontera is not None
    ]
    if not llegadas:
        return []
    candidata = and_(Asset.seen_at.is_(None), or_(*llegadas))
    fotos = _sin_copias(_con_sus_copias(session, user_id, agencia, candidata), fronteras)
    return _ordenar([foto for foto in fotos if foto.nueva])


def ultimas(session: Session, user_id: int, agencia: str = "", limite: int = 60) -> list[Foto]:
    claves = (
        _del_usuario(select(Asset.external_id), user_id, agencia)
        .group_by(Asset.agency, Asset.external_id)
        .order_by(func.max(_FECHA).desc(), func.max(Asset.id).desc())
        .limit(limite)
    )
    externos = list(session.scalars(claves))
    pares = _con_sus_copias(session, user_id, agencia, Asset.external_id.in_(externos))
    return _ordenar(_sin_copias(pares))[:limite]


def fotos_del_mes(
    session: Session,
    user_id: int,
    year: int,
    month: int,
    fronteras: dict,
    agencia: str = "",
) -> list[Foto]:
    del_mes = _MES == f"{year:04d}-{month:02d}"
    # Las copias se quitan antes de filtrar: si difieren en la fecha, la foto
    # saldría en dos meses y no cuadraría con ``meses``.
    fotos = _sin_copias(_con_sus_copias(session, user_id, agencia, del_mes), fronteras)
    return _ordenar([f for f in fotos if (f.fecha.year, f.fecha.month) == (year, month)])


def fotos_de_assets(session: Session, ids: list[int], destacadas: set[int]) -> list[Foto]:
    if not ids:
        return []
    filas = session.execute(
        select(*_COLUMNAS_FOTO)
        .join(Search, Asset.search_id == Search.id)
        .where(Asset.id.in_(ids))
    ).all()
    por_id: dict[int, Foto] = {}
    for fila in filas:
        foto = _foto_de_fila(fila)
        foto.nueva = foto.id in destacadas
        por_id[foto.id] = foto
    return [por_id[i] for i in ids if i in por_id]


# --- agrupaciones -----------------------------------------------------------
def reportajes(fotos: list[Foto]) -> list[Reportaje]:
    """Agrupa por búsqueda, día y primeros 18 caracteres del titular."""
    grupos: dict[tuple[int, date, str], list[Foto]] = {}
    for foto in fotos:
        clave = (foto.search_id, foto.fecha.date(), foto.titular[:18].lower())
        grupos.setdefault(clave, []).append(foto)

    resultado = []
    for lista in grupos.values():
        primera = lista[0]
        resultado.append(
            Reportaje(
                search_id=primera.search_id,
                search_name=primera.search_name,
                agency=primera.agency,
                titular=primera.titular,
                fecha=primera.fecha,
                fotos=lista,
            )
        )
    resultado.sort(key=lambda r: (len(r.fotos), _aware(r.fecha)), reverse=True)
    return resultado


def por_dias(fotos: list[Foto]) -> list[Dia]:
    grupos: dict[date, list[Foto]] = {}
    for foto in fotos:
        grupos.setdefault(foto.fecha.date(), []).append(foto)
    return [Dia(dia=dia, fotos=grupos[dia]) for dia in sorted(grupos, reverse=True)]


def meses(
    session: Session,
    user_id: int,
    agencia: str = "",
    search_id: int | None = None,
) -> list[tuple[str, int]]:
    # Mismo orden de preferencia que ``_sin_copias``: la primera de cada foto cuenta.
    stmt = _del_usuario(
        select(Asset.agency, Asset.external_id, _MES), user_id, agencia
    ).order_by(Search.kind != KIND_PHOTOGRAPHER, Asset.id)
    if search_id is not None:
        stmt = stmt.where(Asset.search_id == search_id)
    vistas: set[tuple[str, str]] = set()
    cuentas: dict[str, int] = {}
    for agency, external_id, mes in session.execute(stmt):
        if (agency, external_id) not in vistas:
            vistas.add((agency, external_id))
            cuentas[mes] = cuentas.get(mes, 0) + 1
    return sorted(cuentas.items(), reverse=True)


def agencias(session: Session, user_id: int) -> list[str]:
    return list(
        session.scalars(
            select(Search.agency)
            .where(Search.user_id == user_id)
            .distinct()
            .order_by(Search.agency)
        )
    )


def marcar_todo_visto(session: Session, user_id: int, hasta: datetime) -> None:
    limite = _aware(hasta)
    searches = session.scalars(select(Search).where(Search.user_id == user_id))
    for search in searches:
        actual = _aware(search.seen_at)
        if actual is None or actual < limite:
            search.seen_at = limite
    session.commit()


def marcar_fotos_vistas(
    session: Session, user_id: int, ids: list[int], fronteras: dict
) -> None:
    """Marca vistas unas fotos y sus copias, y apaga las búsquedas que queden al día.

    Solo toca ``seen_at`` nulo: una foto ya vista conserva su fecha. Los ids
    ajenos o inexistentes se ignoran. Número fijo de consultas, sin cargar
    ``Asset`` enteros.
    """
    if not ids:
        return
    pares = list(
        dict.fromkeys(
            session.execute(
                _del_usuario(select(Asset.agency, Asset.external_id), user_id).where(
                    Asset.id.in_(ids)
                )
            ).all()
        )
    )
    if not pares:
        return

    par = tuple_(Asset.agency, Asset.external_id)
    afectadas = list(
        session.scalars(
            _del_usuario(select(Asset.search_id).distinct(), user_id).where(
                Asset.seen_at.is_(None), par.in_(pares)
            )
        )
    )
    if not afectadas:
        return

    ahora = services.utcnow()
    session.execute(
        update(Asset)
        .where(
            Asset.seen_at.is_(None),
            Asset.search_id.in_(afectadas),
            par.in_(pares),
        )
        .values(seen_at=ahora)
    )

    _apagar_al_dia(session, afectadas, fronteras)
    session.commit()


def _apagar_al_dia(session: Session, afectadas: list[int], fronteras: dict) -> None:
    """Avanza ``Search.seen_at`` a la última descarga donde no queda nada por ver.

    Sin esto, la luz de la búsqueda seguiría encendida con todas sus fotos vistas.
    """
    pendientes = func.max(
        case((Asset.seen_at.is_(None), Asset.downloaded_at), else_=None)
    )
    filas = session.execute(
        select(Asset.search_id, func.max(Asset.downloaded_at), pendientes)
        .where(Asset.search_id.in_(afectadas))
        .group_by(Asset.search_id)
    ).all()
    vistos = dict(
        session.execute(
            select(Search.id, Search.seen_at).where(Search.id.in_(afectadas))
        ).all()
    )
    cambios = {}
    for search_id, ultima, pendiente in filas:
        frontera = fronteras.get(search_id)
        if frontera is None or ultima is None:
            continue
        if pendiente is not None and _aware(pendiente) > _aware(frontera):
            continue
        propuesta = _aware(ultima)
        actual = _aware(vistos.get(search_id))
        if actual is not None and propuesta <= actual:
            continue
        cambios[search_id] = propuesta

    if cambios:
        session.execute(
            update(Search)
            .where(Search.id.in_(list(cambios)))
            .values(seen_at=case(cambios, value=Search.id))
        )


# --- lateral ----------------------------------------------------------------
def lateral(session: Session, user_id: int, fronteras: dict) -> Lateral:
    """Árbol lateral en el orden del panel, con un número fijo de consultas."""
    grupos = list(
        session.scalars(
            select(SearchGroup)
            .where(SearchGroup.user_id == user_id)
            .order_by(SearchGroup.position, SearchGroup.id)
        )
    )
    busquedas = list(
        session.execute(
            select(
                Search.id,
                Search.group_id,
                Search.name,
                Search.agency,
                Search.enabled,
                Search.last_error,
            )
            .where(Search.user_id == user_id)
            .order_by(Search.position, Search.agency, Search.name, Search.id)
        )
    )
    ids = [b[0] for b in busquedas]

    agregado = {}
    if ids:
        for row in session.execute(
            select(
                Asset.search_id,
                func.count(Asset.id),
                func.max(func.coalesce(Asset.captured_at, Asset.downloaded_at)),
            )
            .where(Asset.search_id.in_(ids))
            .group_by(Asset.search_id)
        ):
            agregado[row[0]] = (row[1], _aware(row[2]))

    corriendo = services.running_search_ids(session, user_id)

    nuevas_por_busqueda: dict[int, int] = {}
    claves_nuevas: set[tuple[str, str]] = set()
    if ids:
        candidatas = session.execute(
            select(
                Asset.search_id,
                Asset.agency,
                Asset.external_id,
                Asset.downloaded_at,
            ).where(Asset.seen_at.is_(None), Asset.search_id.in_(ids))
        ).all()
        for search_id, agency, external_id, descargada in candidatas:
            frontera = fronteras.get(search_id)
            if frontera is not None and _aware(descargada) > _aware(frontera):
                nuevas_por_busqueda[search_id] = nuevas_por_busqueda.get(search_id, 0) + 1
                claves_nuevas.add((agency, external_id))

    por_grupo: dict[int, list[FilaLateral]] = {}
    for search_id, group_id, name, agency, enabled, error in busquedas:
        total_fotos, ultima = agregado.get(search_id, (0, None))
        fila = FilaLateral(
            id=search_id,
            name=name,
            agency=agency,
            enabled=bool(enabled),
            running=search_id in corriendo,
            error=error,
            ultima=ultima,
            nuevas=nuevas_por_busqueda.get(search_id, 0),
        )
        por_grupo.setdefault(group_id, []).append(fila)

    return Lateral(
        grupos=[
            GrupoLateral(
                id=grupo.id,
                titulo=grupo.titulo,
                filas=por_grupo.get(grupo.id, []),
            )
            for grupo in grupos
            # «Sin grupo» existe siempre; vacío solo estorba en el menú.
            if grupo.id in por_grupo or grupo.titulo != GRUPO_POR_DEFECTO
        ],
        nuevas=len(claves_nuevas),
        total=sum(total for total, _fecha in agregado.values()),
    )
