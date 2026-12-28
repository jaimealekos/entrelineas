# Módulo `menu_ficha`

Nivel: normal.
Responsabilidad: barra de acciones encima de la foto en la ficha (`/asset/<id>`) y foto vertical ajustada entera (tareas 8 y 9).

## Ficheros
- Código: `app/services.py`, `app/main.py` (`asset_detail`), `app/templates/asset.html`, `app/static/app.js`, `app/static/styles.css`.
- Pruebas: `tests/test_ficha_foto.py`.
- Documentación: `docs/manual.md` (párrafo «Ficha de foto»).

## Interfaz pública
```python
def next_new_id(strip, asset_id: int, new_ids: set[int]) -> int | None
```
En `services.py`, junto a `neighbour_ids`. Primera foto nueva después de `asset_id` en el orden de la tira; si no hay
ninguna después, la primera desde el principio; `None` si no queda ninguna. Nunca devuelve `asset_id`.
`asset_detail` la pasa a la plantilla como `next_new_id`, calculada con `strip` y `destacadas`.

## Marcado
Primer hijo de `.vi`, antes de `.vi-foto`: `<nav class="fm" aria-label="Acciones de la foto">`, con, en este orden:
1. `<a class="ch" id="volver" href="/searches/<search.id>" title="Volver a la página anterior">← Volver</a>`.
   No lleva `data-volver`: ese sigue siendo el de Escape y va a la búsqueda.
2. Solo si hay `next_new_id`: `<a class="ch fm-nueva" id="siguiente-nueva" href="/asset/<next_new_id>">Siguiente nueva · <n></a>`,
   con `n` = `destacadas|length`. Sin atributo `rel`: las teclas ← → buscan `rel="next"`.
3. `<span class="fm-hueco"></span>`, que empuja el resto a la derecha.
4. `<button type="button" class="ch" id="copiar-pie" data-pie="…">Copiar pie</button>`. `data-pie`: el pie (si falta, el
   título; si faltan los dos, vacío), salto de línea y `<fotógrafo> / <AGENCIA>` (sin fotógrafo, solo `<AGENCIA>`). Escapado por Jinja.
5. Solo si hay `preview_path`: `<a class="ch" id="descargar" href="/media/<preview_path>" download="<agencia>-<external_id>.jpg">Descargar</a>`.
6. Solo si hay `detail_url`: el «Ver en la agencia ↗» actual, movido desde `.no-acciones` (allí deja de estar).

Sin botones de anterior y siguiente.

## Volver
«Página anterior» es la página desde la que se entró a la ficha (Novedades, Archivo, búsqueda, grupo), aunque después se
haya pasado por varias fotos. Se vuelve con el historial, para que el navegador recupere el desplazamiento
(salvo en Novedades con fotos nuevas, que se abre desde arriba a propósito: `scrollRestoration = "manual"`).
- Cada entrada del historial de una ficha guarda en `history.state` su `fichaDepth`: pasos hasta la página de origen.
  Al cargar la ficha: si `history.state` ya lo trae (atrás, adelante o recarga), se respeta. Si no: con
  `document.referrer` del mismo origen y ruta `/asset/…`, el último valor guardado en `sessionStorage["ficha-depth"]`
  más 1, o 0 si ese valor es 0 o no existe; con `document.referrer` del mismo origen y otra ruta, 1; en otro caso, 0.
  Se guarda con `history.replaceState`, conservando lo que hubiera en el estado.
- `sessionStorage["ficha-depth"]` se escribe con el valor de la entrada abierta en cada carga.
- Pulsar «Volver» sin modificador (Ctrl, Meta, Mayús, Alt) y con `0 < fichaDepth < history.length`: `preventDefault()` y
  `history.go(-fichaDepth)`. En cualquier otro caso actúa el enlace, que lleva a la búsqueda (pestaña nueva, enlace pegado, historial agotado).

## Copiar pie
Copia `data-pie`. El panel se sirve por HTTP en la red local, donde `navigator.clipboard` no existe: si no está o falla,
`<textarea>` temporal fuera de la vista y `document.execCommand("copy")`; después se quita y el foco vuelve al botón.
El botón dice «Copiado» o, si no se pudo, «No se pudo copiar», 1500 ms, y vuelve a «Copiar pie». Lleva `aria-live="polite"`.

## Aspecto
- `.vi`: `grid-template-rows: auto minmax(0, 1fr) auto`. La barra tiene fila propia: nunca tapa la foto.
- `.fm`: `display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 10px 24px;` fondo, el de `.vi`; sin borde.
  `.fm-hueco`: `flex: 1`. `.fm-nueva`: texto y borde `var(--n)`; al pasar el ratón, los de `.ch`.
- A tamaño real la barra sigue a la vista.
- En `@media (max-width: 900px)`: `.fm { padding: 10px 14px; }` y `.fm-hueco { display: none; }`.
- `.vi-foto`: añadir `grid-template: minmax(0, 1fr) / minmax(0, 1fr)`, sin lo cual `max-height: 100%` no actúa y las
  verticales se cortan. En `.ft:has(img.full) .vi-foto`: `grid-template: none`, que la foto mayor pueda desplazarse.

## Textos
Impersonales, secos, sin tuteo. En `docs/manual.md`, una viñeta con la barra y sus acciones junto a «Ficha de foto».

## Criterio de aceptación
1. `next_new_id`: la siguiente después de la abierta; da la vuelta; `None` sin nuevas; nunca la propia.
2. Con nuevas, la ficha lleva `siguiente-nueva` con el destino y la cuenta correctos y sin `rel`; sin nuevas, no lo lleva.
3. `volver` apunta a la búsqueda y no lleva `data-volver`; sigue habiendo un solo `data-volver`.
4. `data-pie` con pie, sin pie y sin fotógrafo; comillas y `<` escapados.
5. «Descargar» solo con `preview_path` y con su nombre; «Ver en la agencia» solo con `detail_url`, una vez y dentro de `.fm`.
6. CSS: `.vi-foto` con `grid-template: minmax(0, 1fr) / minmax(0, 1fr)`; ampliado, `none`.
7. Las pruebas existentes siguen verdes.

## Comando de pruebas
`python -m pytest -q -p no:cacheprovider`
