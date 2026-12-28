# Tira de miniaturas en la ficha de foto

> Desde el 22-12-2026 el aspecto (colores, disposición y pantallas estrechas) lo fija
> `mesa_de_luz_web.md`: hasta 900 px la tira es la misma rejilla, bajo la foto. Aquí manda el comportamiento.

Columna a la derecha de la foto abierta (`/asset/<id>`) con todas las fotos de su
búsqueda, para moverse por ella sin volver a la galería.

## Datos (`app/services.py`)
- `search_strip(session, search_id)`: todas las fotos de la búsqueda en
  `_chrono_order()`, como filas ligeras con SOLO `id`, `thumbnail_path`, `title`,
  `seen_at`, `downloaded_at` y `fecha` (captura o, si falta, descarga; nunca objetos `Asset`: `raw_metadata` pesa y hay
  búsquedas de más de 1.300 fotos). Una consulta.
- `adjacent_asset_ids` desaparece: anterior y siguiente salen de esa misma lista
  en `neighbour_ids(strip, asset_id) -> (prev_id | None, next_id | None)`.

## Ruta (`asset_detail` en `app/main.py`)
- `sin_ver` se calcula como ahora, ANTES de `mark_asset_seen`.
- La tira se lee DESPUÉS de `mark_asset_seen`: la foto abierta ya no cuenta como nueva.
- Las nuevas de la tira son `services.ids_destacables(strip, frontera)`, con la misma
  `frontera` de `_frontera_de_sesion`. Son las mismas que marca la galería.
- A la plantilla: `strip`, `destacadas`, `posicion` (1..n de la foto abierta), `search`.

## Plantilla (`app/templates/asset.html`)
Dentro de `.asset-detail`, entre `.asset-image` y `.asset-meta`:
- `<nav class="tira" aria-label="Fotos de la búsqueda">`.
- Cabecera `.tira-cabecera`: `posicion / total` y, si hay nuevas, `<span class="tira-nuevas">N nuevas</span>`
  («1 nueva» en singular).
- `<div class="tira-lista" id="tira" data-search="<id>">` con un `<a href="/asset/<id>">` por foto:
  clase `nueva` si está en `destacadas`; la abierta, clase `actual` y `aria-current="true"`.
  `title` = título de la foto, con « · nueva» al final si lo es. `tabindex="-1"` en
  todas menos la abierta (el teclado ya tiene ← y →).
  Dentro, `<img loading="lazy" decoding="async" src="/media/<thumbnail_path>" alt="">`
  o, sin miniatura, `<div class="noimg">sin imagen</div>`.
- Antes de la primera foto de cada día, `<div class="tira-dia">` con la fecha larga
  («lunes 21 de diciembre de 2026»). El día es el de `fecha` en UTC, como en el
  calendario de resultados y en la fecha de la galería.

## Aspecto (`app/static/styles.css`, sección «Ficha de foto»)
Respeta las tres reglas de la cabecera del fichero (papel, filetes, sin sombras de adorno).
- `.asset-detail`: grid, columnas `minmax(0, 1fr) 380px`, `column-gap: 28px`, filas
  `auto 1fr`, áreas `"foto tira" "datos tira"`.
- La página se ensancha en la ficha (`.container:has(.asset-detail)`, 1486px) para que la
  tira no le quite sitio a la foto.
- `.tira`: `position: sticky; top: 16px; align-self: start; height: calc(100vh - 32px)`,
  flex en columna, filete izquierdo `1px solid var(--rule)`, `padding-left: 14px`.
- `.tira-cabecera`: `var(--cable)`, mayúsculas, `var(--track)`, color `--muted`,
  `padding-bottom: 8px`. `.tira-nuevas` en `--flag`, en su propia línea.
- `.tira-lista`: `position: relative` (JS usa `offsetTop`), `flex: 1; min-height: 0`,
  `overflow-y: auto`, `overscroll-behavior: contain`, `scrollbar-width: thin`,
  grid de cuatro columnas de 80px con `gap: 8px`, `padding: 4px` (sitio para los marcos).
- Cada `a`: bloque sin borde inferior, `flex: 0 0 auto`; imagen al 100 % de ancho,
  `aspect-ratio: 3 / 2`, `object-fit: cover`, fondo `--paper-3`; al pasar el ratón, `opacity: .88`.
- `.tira-dia`: fila entera, 10.5px, `--muted`, filete inferior; en la fila horizontal, 76px.
- `a.nueva`: `outline: 2px solid var(--flag-vivo)`. `a.actual`: `outline: 2px solid var(--ink)`,
  `outline-offset: 1px`.
- Foto a tamaño real (`.asset-detail:has(img.full)`): `display: block` y la tira oculta,
  para que la foto ampliada no pase por encima.
- Hasta 1200 px de ancho: una columna, áreas `"foto" "tira" "datos"`; la tira pasa a fila
  horizontal: sin sticky, alto automático, sin filete izquierdo ni padding, margen inferior
  22px, lista en flex (fila) con `overflow-x: auto; overflow-y: hidden` y cada `a`
  de 80 px de ancho.

## Comportamiento (`app/static/app.js`)
- La tira conserva su scroll al abrir otra foto de la misma búsqueda (por pestaña, en
  `sessionStorage`) y al volver del tamaño real. Si se llegó pinchando en la tira no se
  mueve nunca; si no, se centra cuando la foto abierta no se vería entera, moviendo SOLO la lista, nunca la página (nada de `scrollIntoView`).
- El `pageshow` con `e.persisted` pasa a `window.location.reload()`: así se refrescan la
  línea roja de la foto y las marcas de la tira. No depende de que haya imagen, y solo
  se registra en la ficha.
- Los enlaces de la tira navegan de forma normal; ← y → siguen igual.

## Criterios de aceptación (pruebas en `tests/test_ficha_foto.py`)
1. La tira lleva todas las fotos de la búsqueda, en el orden de `search_assets`, y ninguna de otra.
2. Las nuevas llevan clase `nueva`; las que no, no.
3. Al abrir una nueva deja de estar marcada en la tira en esa misma carga, y sigue sin
   estarlo al abrir otra; la cuenta de nuevas baja.
4. Solo la abierta lleva `actual`, y la posición es la correcta.
5. Anterior y siguiente siguen como estaban (las pruebas que ya hay pasan sin tocarlas).
