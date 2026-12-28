# novedades_vistas

En Novedades, la foto que el usuario ve entera al desplazarse queda vista, y las cuentas del menú lateral bajan al momento.

## Reglas
- Solo cuentan las fotos nuevas de la portada (`.im.nv`). «Lo último» y las demás páginas no marcan nada.
- **Nada se marca hasta que el usuario toca el scroll.** En ese instante quedan vistas las que ya estaban enteras en el encuadre; después, cada una en cuanto cumple.
- **Entera en el encuadre**: imagen cargada (`complete && naturalWidth > 0`; una «sin imagen» no espera carga) y su caja completa entre el borde inferior de la cabecera fija `.tb` y el de la ventana, con 1 px de tolerancia. Si es más alta que ese hueco, vale con que lo llene de arriba abajo.
- La página no cambia de sitio ni quita fotos al marcarlas; al volver a cargarla, las vistas ya no salen.

## Servidor
`app/novedades.py`:

    def marcar_fotos_vistas(session, user_id: int, ids: list[int], fronteras: dict) -> None

- Pone `Asset.seen_at = utcnow()` a las fotos `ids` del usuario que no lo tengan y a sus copias (misma `(agency, external_id)`) en cualquier búsqueda suya. No retoca un `seen_at` ya puesto. Ignora ids ajenos o inexistentes. Lista vacía: no hace nada.
- Número fijo de consultas, sin cargar `Asset` enteros (usar `_del_usuario`, `update`).
- Búsquedas afectadas (las de las filas marcadas) con frontera no nula y sin ninguna foto pendiente (`seen_at` nulo y `downloaded_at > frontera`): `Search.seen_at` avanza a la mayor `downloaded_at` de esa búsqueda, nunca atrás. Así se apaga también su luz en `/busquedas` (`services._has_new`). Con pendientes, no se toca.

`app/main.py`, `POST /novedades/fotos-vistas` (`ids: list[int] = Form([])`, `require_user`): marca con las fronteras de la cookie (`novedades.fronteras(db, user.id, _lee_fronteras(request))`) y devuelve JSON con las cuentas de `novedades.lateral`, calculado con esas mismas fronteras:

    {"nuevas": 12, "busquedas": {"19": {"nuevas": 3, "ultima": "20 dic"}}}

`ultima`: `_dia_corto`, o `–` si no hay. Con `ids` vacío solo devuelve las cuentas.

## Plantillas
- `_fotos.html`: cada `.im` lleva `data-foto="<id>"`.
- `base.html`: `data-busqueda="<id>"` en el enlace de cada búsqueda. El HTML inicial no cambia por lo demás.
- `novedades.html`: `data-nuevas="<n_nuevas>"` en el `<p>` de la cabecera; el formulario conserva la clase `marcar-vistas`.

## Navegador (`app/static/app.js`, ES5 como el resto)
Bloque nuevo que solo actúa en `body.v-hoy` con alguna `.im.nv`:
- `history.scrollRestoration = "manual"`: recuperar la posición dispararía un scroll que el usuario no ha hecho.
- Antes del primer gesto se mantiene al día qué fotos están enteras (al arrancar, al cargar cada imagen —`load` en captura—, y en `resize`), sin enviar nada. Al primer gesto se marcan esas y las que lo estén entonces: tirando de la barra o con Fin, las primeras ya se han ido al llegar el evento.
- Gesto: `scroll` de la ventana. Como una página que cabe entera no lo emite, también `wheel` (sin Ctrl), `touchmove` y las teclas de desplazamiento (espacio, flechas arriba y abajo, RePág, AvPág, Inicio, Fin; sin modificadores ni en campos, botones o enlaces enfocados con espacio). Lo que ocurre dentro del lateral (`.sb`) no cuenta, ni desplazarlo.
- Con el menú de pantalla estrecha abierto (`nav-abierto`) no hay gestos ni revisión.
- Revisión, como mucho, una por fotograma (`requestAnimationFrame`), en `scroll`, `resize` y `load`. A la foto marcada se le quita la clase `nv`: no se vuelve a medir ni a enviar.
- Envío: una petición a la vez, con todas las pendientes acumuladas; `fetch` con `keepalive`. Si falla (red, estado no 2xx, redirección al login o respuesta que no es JSON), sus ids vuelven a la cola y se reintentan en el siguiente gesto, nunca en bucle. En `pagehide`, lo pendiente que no esté en vuelo sale con `navigator.sendBeacon`.
- Con la respuesta: cada búsqueda enseña su cuenta `<span class="q">n</span>` o, a 0, `<small>` con `ultima`; la banda de cada grupo, la suma de sus búsquedas (`.q` antes del `<small>`) o nada. Si aparecen fotos nuevas mientras tanto, la cuenta sube.
- Cabecera: `data-nuevas` baja en las fotos confirmadas de esta página: «<b>n fotos</b> desde la última visita» («1 foto»); a 0, «Todo visto» y se oculta el botón de marcar todo.
- `pageshow` con `persisted`: petición con `ids` vacío para poner al día las cuentas.

## Pruebas (`tests/test_novedades_vistas.py`, base en memoria, sin red, como `test_mesa_de_luz_web.py`)
1. Marca las ids y sus copias; no las de otro usuario, ni otras fotos; un `seen_at` anterior no cambia.
2. Tras marcar, `fotos_nuevas` y `lateral` bajan en lo justo; una copia baja en las dos búsquedas.
3. Con todo visto, `Search.seen_at` llega a la última descarga y `_has_new` da falso; con una pendiente no se mueve; nunca retrocede; frontera nula no se toca.
4. La ruta devuelve el JSON de arriba (0 → `ultima`), con cookie de fronteras y con `ids` vacío sin cambiar nada.
5. `GET /` sigue sin marcar nada y lleva `data-foto`, `data-busqueda` y `data-nuevas`.
6. El número de consultas de `marcar_fotos_vistas` no crece con el número de ids.

El comportamiento en el navegador lo comprueba la sesión con Chromium.
