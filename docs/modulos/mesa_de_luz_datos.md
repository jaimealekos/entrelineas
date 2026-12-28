# Módulo `mesa_de_luz_datos`

Nivel: normal.
Responsabilidad: datos, rutas y miniaturas que necesita la interfaz «Mesa de luz». No toca CSS ni JS;
las plantillas nuevas se crean con el HTML mínimo que piden las pruebas (el aspecto es de `mesa_de_luz_web`).

## Ficheros
- Código: `app/novedades.py` (nuevo), `app/miniaturas.py` (nuevo), `app/storage.py`, `app/models.py`,
  `app/database.py`, `app/services.py`, `app/main.py`, `app/templates/novedades.html` (nuevo),
  `app/templates/archivo.html` (nuevo), `app/templates/dashboard.html` (solo enlaces `/?…` → `/busquedas?…`).
- Pruebas: `tests/test_novedades.py`, `tests/test_miniaturas.py`, `tests/test_mesa_de_luz_rutas.py`.
- Vecinos de referencia para el estilo: `app/services.py`, `tests/test_ficha_foto.py`.

## Definiciones
- **Fecha** de una foto: `coalesce(captured_at, downloaded_at)`, en UTC, como en todo el programa.
- **Frontera** de una búsqueda: la de la cookie de sesión `novedades` si esa búsqueda está en ella
  (cadena vacía o ilegible = `None`); si no está, `Search.seen_at`.
- **Nueva**: `Asset.seen_at` nulo y `downloaded_at` posterior a la frontera de su búsqueda (mismo criterio
  que `services.ids_destacables`; frontera `None` = nada es nuevo).
- **Copias**: filas con la misma `(agency, external_id)` en búsquedas distintas del mismo usuario. En las vistas
  que mezclan búsquedas se enseña una sola: la de una búsqueda `photographer` antes que la de una `text`; a
  igualdad, la de `id` menor. Es nueva si lo es la fila elegida o cualquiera de sus copias.

## Interfaz pública
### `app/novedades.py`
```python
@dataclass
class Foto:            # fila ligera, nunca un `Asset`: `raw_metadata` pesa
    id: int; search_id: int; search_name: str; agency: str; external_id: str
    title: str | None; caption: str | None; photographer: str | None
    thumbnail_path: str | None; width: int | None; height: int | None
    seen_at: datetime | None; downloaded_at: datetime; fecha: datetime
    nueva: bool = False
    @property
    def proporcion(self) -> float: ...   # width/height redondeado a 3; 1.5 si falta alguna medida
    @property
    def titular(self) -> str: ...        # title o, si no hay, caption; máximo 90 caracteres, cortado en palabra y con «…»

@dataclass
class Reportaje:
    search_id: int; search_name: str; agency: str; titular: str; fecha: datetime; fotos: list[Foto]

@dataclass
class Dia:
    dia: date; fotos: list[Foto]
    @property
    def busquedas(self) -> list[str]: ...  # nombres sin repetir, en orden de aparición

@dataclass
class FilaLateral:
    id: int; name: str; agency: str; enabled: bool; running: bool; error: str | None
    ultima: datetime | None   # fecha de su foto más reciente
    nuevas: int

@dataclass
class GrupoLateral:
    id: int; titulo: str; filas: list[FilaLateral]

@dataclass
class Lateral:
    grupos: list[GrupoLateral]; nuevas: int; total: int   # `nuevas` sin copias; `total` = fotos guardadas

def fronteras(session, user_id: int, cookie: dict) -> dict[int, datetime | None]
def lateral(session, user_id: int, fronteras: dict) -> Lateral
def fotos_nuevas(session, user_id: int, fronteras: dict, agencia: str = "") -> list[Foto]
def ultimas(session, user_id: int, agencia: str = "", limite: int = 60) -> list[Foto]
def fotos_del_mes(session, user_id: int, year: int, month: int, fronteras: dict, agencia: str = "") -> list[Foto]
def fotos_de_assets(session, ids: list[int], destacadas: set[int]) -> list[Foto]   # conserva el orden de `ids`
def reportajes(fotos: list[Foto]) -> list[Reportaje]
def por_dias(fotos: list[Foto]) -> list[Dia]
def meses(session, user_id: int, agencia: str = "", search_id: int | None = None) -> list[tuple[str, int]]
def agencias(session, user_id: int) -> list[str]
def marcar_todo_visto(session, user_id: int, hasta: datetime) -> None
```
- Todas las listas de fotos: sin copias, de fecha más nueva a más vieja y, a igualdad, `id` descendente.
- `lateral`: grupos y filas en el orden de `services.panel_blocks` (posición), sin una consulta por búsqueda:
  como mucho una consulta para búsquedas, una de grupos, una agregada de fechas y total, una de candidatas a nuevas
  y la de `running_search_ids`. `FilaLateral.nuevas` cuenta las de esa búsqueda (con copias).
- `reportajes`: agrupa por `(search_id, día de la fecha, primeros 18 caracteres del titular en minúsculas)`;
  de más fotos a menos y, a igualdad, el más reciente primero. `titular` y `fecha`, los de su primera foto.
- `meses`: `("2026-12", n)` de nuevo a viejo. Con `search_id`, solo esa búsqueda, contando todas sus filas;
  sin él, sin copias.
- `agencias`: las que tienen alguna búsqueda del usuario, en orden alfabético.
- `marcar_todo_visto`: `seen_at = max(seen_at, hasta)` en cada búsqueda del usuario; no toca las fotos.

### `app/miniaturas.py`
```python
TAMANOS = (240, 640)   # lado mayor en px
def ruta(asset: Asset, lado: int) -> Path | None
def asegura_medidas(session, fotos: list[Foto]) -> None
```
- `ruta`: devuelve el JPEG reducido, `mini_<lado>.jpg` en la misma carpeta que la foto, creándolo si no existe.
  Origen: `thumbnail_path` y, si falta en disco, `preview_path`; sin ninguno, `None`. Nunca amplía. Orientación
  EXIF aplicada, RGB, calidad 80, LANCZOS. Escritura atómica: fichero temporal único en la misma carpeta y
  `os.replace`. Fichero ilegible como imagen: `None` y `log.warning`.
- `asegura_medidas`: para las fotos sin `width`/`height`, lee solo la cabecera del fichero (`Image.open`, ya con
  la orientación EXIF), las guarda en `assets` de una vez y las pone en los objetos `Foto`. Fichero ausente o
  ilegible: se deja sin medidas y sigue. Sin nada que medir, no escribe en la base.

### `app/storage.py`
- `to_absolute`: las rutas guardadas en Windows llevan `\`; se cambian por `/` antes de resolver.
- `to_relative`: guarda siempre con `/` (`as_posix()`).
- `remove_asset_files`: borra también `mini_*.jpg` de la carpeta de la foto.

### `app/models.py` y `app/database.py`
- `Asset.width` y `Asset.height`: `int | None`. Migración en `_migrate_assets`, igual que `seen_at`: solo
  `ALTER TABLE ... ADD COLUMN`, sin rellenar.

### `app/services.py`
- `mark_asset_seen` marca también las copias de la foto en las demás búsquedas del mismo usuario.
- `search_strip`: sin cambios.

### Rutas (`app/main.py`), todas con `require_user`
| Ruta | Qué hace |
|---|---|
| `GET /?agencia=` | `novedades.html`. Contexto: `reportajes`, `n_nuevas` (tras el filtro), `dias` (de `ultimas`, solo si no hay nuevas; si no, `[]`), `agencias`, `agencia`, `hasta` (ISO UTC del momento de la consulta). No apaga ninguna luz. `order` o `edit` en la URL: 303 a `/busquedas` con los mismos parámetros |
| `POST /novedades/vistas` (`hasta`) | `marcar_todo_visto`, borra la cookie `novedades`, 303 a `/`. `hasta` ilegible o futuro: 400 |
| `POST /novedades/fotos-vistas` (`ids`) | marca esas fotos y devuelve las cuentas en JSON; contrato novedades_vistas.md |
| `GET /archivo?mes=&agencia=` | `archivo.html`. Contexto: `dias`, `meses`, `mes`, `agencias`, `agencia`. Sin `mes`, el más reciente con fotos. `mes` mal formado: 400 |
| `GET /busquedas?edit=&order=` | lo que hacía `/` (`dashboard.html`) |
| `GET /mini/{asset_id}/{lado}` | JPEG con `Cache-Control: private, max-age=31536000, immutable`. Lado fuera de `TAMANOS`, foto ajena, inexistente o sin fichero: 404 |
- `agencia` desconocida: como si no viniera.
- Antes de pintar, `asegura_medidas` sobre las fotos de la página.
- `search_view` añade al contexto `dias` (`por_dias(fotos_de_assets(...))` de su página), `meses` de esa búsqueda como
  lista de `(mes, n, pagina)`, donde `pagina` es la que contiene la foto más nueva del mes. `group_view` añade `dias`.
- `POST /searches/{id}/run`: campo opcional `volver`; con `busqueda`, 303 a `/searches/{id}`; si no, a `/busquedas`.
- Los demás 303 a `/` de búsquedas y grupos (guardar, borrar, pausar, orden) pasan a `/busquedas`; `POST /searches`
  también. Los de «no existe o no es tuya» y los de login siguen yendo a `/`.
- `_ctx`: si recibe `user`, añade `lateral`, con `object_session(user)` y la cookie de la petición. Se calcula después
  de lo que haga la ruta, así que la foto recién abierta ya no cuenta.
- Filtros Jinja nuevos: `mes_largo` («diciembre de 2026» desde `"2026-12"`), `mes_corto` («dic»),
  `dia_corto` («21 dic», con el año si no es el actual); acepta `date` y `datetime`. `fecha_larga` acepta también `date`.

## Errores
- Las rutas nunca devuelven 500 por una foto cuyo fichero falta.

## Cortes
- `mini_<lado>.jpg` a medio escribir: nunca visible, porque se escribe en un temporal y se renombra. Un temporal
  huérfano lo borra `remove_asset_files` (patrón `mini_*`).
- Dos peticiones a la vez para la misma miniatura: las dos la generan y gana la última; el resultado es el mismo.

## Dependencias
- Externas: ninguna nueva (Pillow ya está).

## Criterio de aceptación
1. Foto llegada tras `seen_at` y sin abrir: sale en `fotos_nuevas`; anterior, abierta o con frontera `None`: no.
2. Con la búsqueda en la cookie, manda la frontera de la cookie aunque `seen_at` haya avanzado.
3. La misma foto en una búsqueda `text` y otra `photographer`: una vez, con el nombre de la `photographer`; `Lateral.nuevas` la cuenta una vez.
4. Abrir una foto marca sus copias; las de otro usuario, no.
5. `reportajes` separa por búsqueda, por día y por titular, y ordena por tamaño.
6. `GET /` no cambia ningún `seen_at`. `POST /novedades/vistas` deja `n_nuevas` a 0, pero una foto llegada después de `hasta` sigue siendo nueva; un `seen_at` posterior a `hasta` no retrocede.
7. Sin nuevas, `/` enseña `dias`; con nuevas, `reportajes`.
8. `/archivo` sin `mes` abre el último con fotos; `?mes=2026-13` da 400; el filtro de agencia deja solo esa.
9. `/mini` reduce a 240 y 640, no amplía una imagen de 100 px, funciona con una ruta guardada con `\`, da 404 en los cuatro casos de la tabla y no deja temporales.
10. `asegura_medidas` guarda las medidas, respeta la orientación EXIF y no revienta con un fichero ausente.
11. Borrar una foto se lleva sus miniaturas y su carpeta.
12. La `pagina` de cada mes es la que contiene su foto más nueva.
13. Base antigua sin `width`/`height`: el arranque añade las columnas y conserva las filas.
14. `lateral` no lanza más consultas con 10 búsquedas que con 2.

## Comando de pruebas
`python -m pytest -q -p no:cacheprovider`
