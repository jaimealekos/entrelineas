"""Lógica de la «Mesa de luz»: novedades, copias, reportajes y lateral."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app import novedades, services
from app.database import Base
from app.models import Asset, Search, SearchGroup, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


@pytest.fixture()
def user(session):
    u = User(username="yo", password_hash="x")
    session.add(u)
    session.flush()
    return u


def _search(
    session, user, name, *, agency="ap", kind="text", seen_at=None, position=0, enabled=True
):
    search = Search(
        name=name,
        agency=agency,
        kind=kind,
        query=name,
        user_id=user.id,
        seen_at=seen_at,
        position=position,
        enabled=enabled,
    )
    session.add(search)
    session.flush()
    return search


def _asset(
    session,
    search,
    external_id,
    fecha,
    *,
    seen_at=None,
    title=None,
    caption=None,
    photographer="Ana",
    width=None,
    height=None,
    downloaded_at=None,
):
    moment = fecha
    asset = Asset(
        search_id=search.id,
        agency=search.agency,
        external_id=external_id,
        title=title,
        caption=caption,
        photographer=photographer,
        captured_at=moment,
        downloaded_at=downloaded_at or moment,
        seen_at=seen_at,
        width=width,
        height=height,
        file_bytes=1,
    )
    session.add(asset)
    session.flush()
    return asset


def _utc(day=1, hour=12, month=12, year=2026):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


# --- criterio 1 ------------------------------------------------------------
def test_fotos_nuevas_solo_las_posteriores_sin_abrir_y_con_frontera(session, user):
    frontera = _utc(10)
    search = _search(session, user, "b", seen_at=frontera)
    _asset(session, search, "antigua", _utc(9))
    nueva = _asset(session, search, "nueva", _utc(11))
    _asset(session, search, "abierta", _utc(12), seen_at=_utc(12))
    sesgada = _search(session, user, "sin frontera", seen_at=None)
    _asset(session, sesgada, "nunca", _utc(20))

    resultado = novedades.fotos_nuevas(session, user.id, {search.id: frontera, sesgada.id: None})

    assert [f.id for f in resultado] == [nueva.id]
    assert resultado[0].nueva is True


def test_fronteras_lee_cookie_y_resto_de_seen_at(session, user):
    vista = _utc(5)
    con_cookie = _search(session, user, "con cookie", seen_at=_utc(9))
    sin_cookie = _search(session, user, "sin cookie", seen_at=vista)
    cookie = {str(con_cookie.id): _utc(3).isoformat(), str(sin_cookie.id): "no es fecha"}

    resultado = novedades.fronteras(session, user.id, cookie)

    # La cookie manda aunque seen_at haya avanzado.
    assert resultado[con_cookie.id] == _utc(3)
    # Cadena ilegible = None, no seen_at.
    assert resultado[sin_cookie.id] is None


# --- criterio 2 ------------------------------------------------------------
def test_la_frontera_de_la_cookie_manda_sobre_seen_at(session, user):
    search = _search(session, user, "b", seen_at=_utc(20))
    foto = _asset(session, search, "f", _utc(10))
    cookie = {str(search.id): _utc(5).isoformat()}

    resultado = novedades.fotos_nuevas(session, user.id, novedades.fronteras(session, user.id, cookie))

    assert [f.id for f in resultado] == [foto.id]
    # Con la frontera ya avanzada de seen_at no sería nueva.
    assert novedades.fotos_nuevas(session, user.id, {search.id: _utc(20)}) == []


# --- criterio 3 ------------------------------------------------------------
def test_copia_text_y_photographer_sale_una_vez_con_la_photographer(session, user):
    texto = _search(session, user, "texto", kind="text", seen_at=_utc(1))
    foto = _search(session, user, "fotógrafo", kind="photographer", seen_at=_utc(1))
    _asset(session, texto, "misma", _utc(5))
    _asset(session, foto, "misma", _utc(5))

    resultado = novedades.fotos_nuevas(session, user.id, {texto.id: _utc(1), foto.id: _utc(1)})

    assert len(resultado) == 1
    assert resultado[0].search_id == foto.id
    assert resultado[0].search_name == "fotógrafo"

    lateral = novedades.lateral(session, user.id, {texto.id: _utc(1), foto.id: _utc(1)})
    assert lateral.nuevas == 1


def test_copia_nueva_cuenta_aunque_la_elegida_no_lo_sea(session, user):
    texto = _search(session, user, "texto", kind="text", seen_at=_utc(1))
    foto = _search(session, user, "fotógrafo", kind="photographer", seen_at=_utc(10))
    _asset(session, texto, "misma", _utc(5))
    _asset(session, foto, "misma", _utc(5))

    resultado = novedades.fotos_nuevas(session, user.id, {texto.id: _utc(1), foto.id: _utc(10)})

    assert len(resultado) == 1
    assert resultado[0].search_id == foto.id
    assert resultado[0].nueva is True


# --- criterio 4 ------------------------------------------------------------
def test_abrir_foto_marca_sus_copias_y_no_las_de_otro_usuario(session, user):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    a = _search(session, user, "a", seen_at=_utc(1))
    b = _search(session, user, "b", seen_at=_utc(1))
    ajena = _search(session, otro, "ajena", seen_at=_utc(1))
    original = _asset(session, a, "misma", _utc(5))
    copia = _asset(session, b, "misma", _utc(5))
    de_otro = _asset(session, ajena, "misma", _utc(5))

    services.mark_asset_seen(session, original)

    assert original.seen_at is not None
    assert copia.seen_at is not None
    assert de_otro.seen_at is None


# --- criterio 5 ------------------------------------------------------------
def test_reportajes_separa_por_busqueda_dia_y_titular_y_ordena_por_tamano(session, user):
    a = _search(session, user, "a")
    b = _search(session, user, "b")
    _asset(session, a, "1", _utc(10), title="Terremoto en la ciudad")
    _asset(session, a, "2", _utc(10, 13), title="Terremoto en la ciudad")
    _asset(session, a, "2b", _utc(10, 14), title="Terremoto en la ciudad")
    _asset(session, a, "3", _utc(11), title="Terremoto en la ciudad")
    _asset(session, a, "4", _utc(10), title="Otra cosa distinta")
    _asset(session, b, "5", _utc(10), title="Terremoto en la ciudad")

    fotos = novedades.ultimas(session, user.id)
    grupos = novedades.reportajes(fotos)

    # El grupo grande (3 fotos de la misma búsqueda, día y titular) va primero.
    assert len(grupos[0].fotos) == 3
    assert grupos[0].search_id == a.id
    assert grupos[0].titular == "Terremoto en la ciudad"
    assert grupos[0].fecha == _utc(10, 14)
    # La búsqueda b con la misma foto y día forma su propio reportaje.
    assert {g.search_id for g in grupos if len(g.fotos) == 1} == {a.id, b.id}
    # El titular se agrupa por sus 18 primeros caracteres en minúsculas.
    _asset(session, a, "6", _utc(12), title="TERREMOTO EN LA CIUDAD ampliado")
    _asset(session, a, "7", _utc(12, 13), title="terremoto en la ciudad otro")
    grupos = novedades.reportajes(novedades.ultimas(session, user.id))
    mismo = [g for g in grupos if g.search_id == a.id and len(g.fotos) == 2]
    assert mismo, "dos titulares que comparten los 18 primeros caracteres deben agruparse"


def test_reportajes_empate_por_tamano_va_el_mas_reciente_primero(session, user):
    a = _search(session, user, "a")
    _asset(session, a, "viejo", _utc(10), title="Viejo")
    _asset(session, a, "reciente", _utc(20), title="Reciente")

    grupos = novedades.reportajes(novedades.ultimas(session, user.id))

    assert [g.titular for g in grupos] == ["Reciente", "Viejo"]


# --- dataclasses y utilidades ---------------------------------------------
def test_propiedades_de_foto_y_dia():
    foto = novedades.Foto(
        id=1,
        search_id=1,
        search_name="b",
        agency="ap",
        external_id="x",
        title=None,
        caption="Una frase " * 20,
        photographer=None,
        thumbnail_path=None,
        width=300,
        height=200,
        seen_at=None,
        downloaded_at=_utc(1),
        fecha=_utc(1),
    )
    assert foto.proporcion == 1.5
    foto.width, foto.height = 320, 180
    assert foto.proporcion == round(320 / 180, 3)
    foto.width = None
    assert foto.proporcion == 1.5
    assert len(foto.titular) <= 90
    assert foto.titular.endswith("…")
    assert " " not in foto.titular[-3:]  # no corta a media palabra

    foto.title = "Corta"
    assert foto.titular == "Corta"

    otra = novedades.Foto(
        id=2,
        search_id=2,
        search_name="c",
        agency="ap",
        external_id="y",
        title="Otra",
        caption=None,
        photographer=None,
        thumbnail_path=None,
        width=None,
        height=None,
        seen_at=None,
        downloaded_at=_utc(1),
        fecha=_utc(1),
    )
    dia = novedades.Dia(dia=date(2026, 12, 1), fotos=[foto, otra, foto])
    assert dia.busquedas == ["b", "c"]


def test_ultimas_sin_copias_y_ordenadas(session, user):
    a = _search(session, user, "a", kind="text")
    b = _search(session, user, "b", kind="photographer")
    _asset(session, a, "misma", _utc(5))
    _asset(session, b, "misma", _utc(5))
    _asset(session, b, "otra", _utc(6))

    resultado = novedades.ultimas(session, user.id)

    assert [(f.search_id, f.external_id) for f in resultado] == [
        (b.id, "otra"),
        (b.id, "misma"),
    ]


def test_fotos_del_mes_y_meses(session, user):
    search = _search(session, user, "b")
    _asset(session, search, "dic", _utc(5, month=12))
    _asset(session, search, "nov", _utc(5, month=11))
    _asset(session, search, "dic2", _utc(6, month=12))

    meses = novedades.meses(session, user.id)
    assert meses[0] == ("2026-12", 2)
    assert ("2026-11", 1) in meses
    del_mes = novedades.fotos_del_mes(
        session, user.id, 2026, 12, {search.id: _utc(1, month=12)}
    )
    assert [f.external_id for f in del_mes] == ["dic2", "dic"]
    assert all(f.nueva for f in del_mes)


def test_agencias_y_marcar_todo_visto(session, user):
    s1 = _search(session, user, "uno", agency="reuters", seen_at=_utc(5))
    s2 = _search(session, user, "dos", agency="ap", seen_at=None)
    _asset(session, s1, "f", _utc(10))

    assert novedades.agencias(session, user.id) == ["ap", "reuters"]

    novedades.marcar_todo_visto(session, user.id, _utc(8))
    assert s1.seen_at.replace(tzinfo=timezone.utc) == _utc(8)
    assert s2.seen_at.replace(tzinfo=timezone.utc) == _utc(8)
    # No toca las fotos.
    assert session.scalars(select(Asset.seen_at)).first() is None


def test_fotos_de_assets_conserva_el_orden_y_marca_destacadas(session, user):
    search = _search(session, user, "b")
    a = _asset(session, search, "a", _utc(1))
    b = _asset(session, search, "b", _utc(2))
    c = _asset(session, search, "c", _utc(3))

    resultado = novedades.fotos_de_assets(session, [c.id, a.id, 999], {a.id})

    assert [f.id for f in resultado] == [c.id, a.id]
    assert [f.nueva for f in resultado] == [False, True]


# --- criterio 14 -----------------------------------------------------------
def _contar_consultas(engine):
    cuenta = {"n": 0}

    def antes(conn, cursor, statement, parameters, context, executemany):
        cuenta["n"] += 1

    event.listen(engine, "before_cursor_execute", antes)
    return cuenta, lambda: event.remove(engine, "before_cursor_execute", antes)


def _preparar_lateral(session, user, n):
    grupo = SearchGroup(user_id=user.id, name="G", position=0)
    session.add(grupo)
    session.flush()
    for i in range(n):
        s = _search(session, user, f"b{i}", position=i)
        s.group_id = grupo.id
        _asset(session, s, f"f{i}", _utc(5))
    session.commit()


def test_lateral_no_lanza_mas_consultas_con_diez_busquedas_que_con_dos():
    def medir(n):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        s = sessionmaker(bind=engine)()
        u = User(username="yo", password_hash="x")
        s.add(u)
        s.flush()
        _preparar_lateral(s, u, n)
        fronteras = {row.id: _utc(1) for row in s.scalars(select(Search))}
        # El objeto user debe seguir ligado a la sesión para _ctx/lateral.
        cuenta, quitar = _contar_consultas(engine)
        try:
            novedades.lateral(s, u.id, fronteras)
        finally:
            quitar()
            s.close()
        return cuenta["n"]

    assert medir(10) == medir(2)


def test_lateral_datos_de_filas_y_total(session, user):
    grupo = SearchGroup(user_id=user.id, name="", position=0)
    session.add(grupo)
    session.flush()
    a = _search(session, user, "a", position=0)
    b = _search(session, user, "b", position=1, enabled=False)
    a.group_id = b.group_id = grupo.id
    b.last_error = "fallo"
    _asset(session, a, "f1", _utc(3))
    _asset(session, a, "f2", _utc(7))
    _asset(session, b, "f3", _utc(5), seen_at=_utc(5))
    session.commit()

    lateral = novedades.lateral(session, user.id, {a.id: _utc(1), b.id: _utc(1)})

    assert [g.titulo for g in lateral.grupos] == ["Sin título"]
    filas = {f.id: f for f in lateral.grupos[0].filas}
    assert [f.id for f in lateral.grupos[0].filas] == [a.id, b.id]
    assert filas[a.id].nuevas == 2
    assert filas[a.id].ultima.replace(tzinfo=timezone.utc) == _utc(7)
    assert filas[b.id].nuevas == 0
    assert filas[b.id].enabled is False
    assert filas[b.id].error == "fallo"
    assert lateral.nuevas == 2
    assert lateral.total == 3
