# Módulo `gestion_busquedas`

Responsabilidad: añadir, editar, borrar, agrupar y ordenar búsquedas y grupos en una sola página,
`/busquedas`, siempre editable. Desaparecen el modo «grupos y orden» (`?order=1`) y la página
`/searches/new`.

## Ficheros
- `app/templates/dashboard.html` (se reescribe), `app/templates/search_form.html` (se borra),
  `app/templates/base.html` (enlace `+` y `{% block scripts %}{% endblock %}` tras `app.js`),
  `app/templates/search_view.html` (enlace Editar), `app/templates/_iconos.html` (iconos nuevos).
- `app/static/gestion.js` (nuevo; solo lo carga `dashboard.html`), `app/static/app.js`, `app/static/styles.css`.
- `app/main.py`, `app/services.py`.
- Pruebas: `tests/test_gestion_busquedas.py` (nuevo) y las que fijaban lo antiguo en
  `tests/test_mesa_de_luz_web.py` y `tests/test_mesa_de_luz_rutas.py`.

## Servidor
`services.py`
- `_siguiente_en_grupo` y `_next_group_position`: `max or -1` falla cuando el máximo es 0 (devuelve 0 y
  repite puesto). Tienen que devolver 0 solo si no hay ninguno (`None`). Las otras copias del patrón
  `... or -1) + 1` del fichero (borrar grupo, huérfanas, `reorder_panel`) usan `_siguiente_en_grupo`.
- `create_search`: si el formulario trae `group_id`, nace al final de ese grupo; si no, en «Sin grupo».
- `update_search`: si cambia de grupo, pasa al final del nuevo; si no cambia, conserva su puesto.

`main.py`
- `locals_to_form` descarta hoy `group_id`: por eso el campo Grupo de la edición no hace nada. Se incluye.
- `_grupo_valido(db, valor, user) -> str`: el id como texto si es un número y el grupo es del usuario; si no, `""`.
  Lo usan el alta y la edición.
- `GET /busquedas?edit=&nueva=&grupo=&alta=`: `edit`, `nueva` y `grupo` son ids (los que no sean del usuario se
  ignoran, sin error; `order` de enlaces viejos también se ignora). Contexto: `blocks`, `all_groups`, `edit_id`,
  `nueva` (`Search` o `None`), `grupo_nuevo` (id o `None`), `foco_alta` (verdadero con `alta` o `nueva`) y
  `grupo_alta`: id del grupo preseleccionado en el alta (el de `nueva`; si no, `grupo`; si no, el primero; si no
  hay grupos, `None`).
- `GET /searches/new`: 303 a `/busquedas?alta=1` (sigue exigiendo usuario).
- `POST /searches`: acepta `group_id` opcional; 303 a `/busquedas?nueva=<id>`.
- `POST /groups`: 303 a `/busquedas?grupo=<id>`. Renombrar y borrar grupo: 303 a `/busquedas`.
- El resto de rutas y `POST /panel/order` no cambian.

## Página
Ancho máximo 860 px, de arriba abajo:
1. **Cabecera** `.tb`: `h1` «Búsquedas» y, en `.r`, `<span id="gestion-estado" role="status">`. Con `nueva`, nace con
   el texto «Añadida «NOMBRE» a GRUPO».
2. **Alta** `form.bq-alta` (`POST /searches`), siempre visible. Etiqueta encima de cada campo: «Fotógrafo o texto»
   (`query`, obligatorio, ocupa lo que sobra), «Tipo», «Agencia», «Grupo» y botón «Añadir» (`.btn.btn-primary`). Ocultos:
   `retention_mode=time`, `retention_months=3`, `enabled=on`. Con `nueva`, Tipo y Agencia vienen con los de esa
   búsqueda. `autofocus` en `query` solo con `foco_alta`. Sin grupos, el desplegable lleva una opción `""` «Sin grupo».
3. **Grupos** `div#panel`, un `section.bq-grupo[data-id]` por grupo. «Sin grupo» vacío no se pinta (igual que en el
   menú lateral; misma constante `GRUPO_POR_DEFECTO`).
   - `header.bq-cab`: asa, `input.bq-titulo` con el nombre (`aria-label`, `placeholder="Sin título"`, `autofocus` si es
     `grupo_nuevo`), `small.bq-cuenta` con «N búsquedas», enlace «Ver fotos» a `/groups/<id>` y papelera
     (`POST /groups/<id>/delete`). Con búsquedas dentro, confirmación: «¿Quitar el grupo «X»? Sus búsquedas pasan a «Sin
     grupo».»; vacío, sin confirmación. «Sin grupo» no lleva papelera (con búsquedas no se puede borrar).
   - `ul.bq-lista` con un `li.bq-fila[data-id]#b-<id>` por búsqueda: asa; punto de estado o indicador de trabajo
     (lo de hoy: `.dot`, `.working`, `.paused`); `a.search-name` y, si lo hay, el error; fecha de la novedad
     (`.fresh`; nada si no hay); agencia; acciones: calendario (`.cal-btn`, con `data-search-id`), buscar ahora,
     editar (enlace `/busquedas?edit=<id>#b-<id>` con `aria-expanded` y `aria-controls`) y papelera
     (`POST /searches/<id>/delete`, confirmación «¿Borrar la búsqueda «X» y sus N fotos? No se puede deshacer.»).
     La búsqueda `nueva` lleva la clase `bq-nueva`; las pausadas, `row-off`.
   - Dentro de cada `li`, `div.bq-editar#editar-<id>`, con `hidden` salvo si es `edit_id`: el formulario `.edit-panel` de
     hoy, con los mismos campos y pie. Sin el botón de borrar. «Cancelar» es un enlace a `/busquedas`.
   - `p.bq-vacio` «Grupo vacío. Arrastrar aquí una búsqueda.», visible solo si la lista no tiene filas (CSS, `:has`).
4. **Grupo nuevo** `form.bq-grupo-nuevo` (`POST /groups`), al final, donde va a aparecer: campo `name` obligatorio con
   `aria-label` y `placeholder` «Nombre del grupo nuevo» y botón «Crear grupo».

Los textos que van dentro de `confirm()` salen de `data-confirma` (atributo escapado por Jinja), no de JS incrustado:
un nombre con comillas no puede romper la página. `gestion.js` pregunta al enviar.

Asa: `button.bq-asa[type=button]` con el icono `asa` y `aria-label` «Mover «X». Flechas arriba y abajo.».
Iconos Lucide nuevos en `_iconos.html`: `papelera` (trash-2) `M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M10 11v6M14 11v6`;
`asa` (grip-vertical), seis puntos: `M9 5h.01M9 12h.01M9 19h.01M15 5h.01M15 12h.01M15 19h.01`; `calendario` `M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z`.

## `gestion.js`
Una función anónima; sin dependencias; ES5 como `app.js`. Expone solo `window.gestionOcupada()`.

**Arrastrar** (eventos de puntero; ratón, lápiz y dedo). Empieza en `.bq-asa` con el botón principal y tras mover 4 px.
Mientras dura, los elementos no cambian de sitio: el origen lleva la clase `bq-origen`, una raya `div.bq-marca` señala
dónde caerá y `div.bq-fantasma` (con el nombre) sigue al puntero. Los oyentes de movimiento y suelta van en `document`.
- Búsqueda: sección que contiene la `y` del puntero (o la más cercana); dentro, antes de la primera fila —sin contar
  la arrastrada— cuyo centro quede por debajo de la `y`; si no hay, al final.
- Grupo: `#panel` recibe `bq-plegado`, que oculta listas, avisos de vacío y paneles de edición y deja solo las
  cabeceras; se corrige el scroll para que la cabecera arrastrada siga bajo el puntero. Cae antes del primer grupo cuyo
  centro quede por debajo; si no hay, al final. Al soltar se despliega y el grupo queda a la vista.
- A menos de 60 px del borde superior o inferior de la ventana, la página se desplaza sola (también con el puntero quieto).
- Escape o `pointercancel`: se anula sin cambios. Soltar en el mismo sitio no guarda.

**Teclado**, con el foco en el asa: ↑ y ↓ mueven un puesto. Una búsqueda en el borde pasa al final del grupo anterior o
al principio del siguiente. El foco sigue en el asa; se guarda 400 ms después de la última pulsación.
El estado anuncia «X: puesto 2 de 8 en MADRID» (grupo: «X: puesto 1 de 3»).

**Guardar**: `POST /panel/order` con `{items:[{type:"group",id,label},{type:"search",id},…]}` en el orden de la página,
`keepalive: true`. Una petición a la vez: si llega otra mientras tanto, se envía al terminar con el estado último.
Respuesta no correcta o redirigida (sesión caducada): «No se pudo guardar el orden. Recargar la página y repetir el cambio.», con clase
`order-error`. Correcta: «Guardado».
- Cambiar el nombre de un grupo guarda en `change`; Intro quita el foco del campo.
- Tras mover, la página se pone al día sin recargar: `.bq-cuenta` de cada grupo, el `select[name=group_id]` de la edición de
  esa búsqueda, el nombre del grupo en todos los desplegables y el lateral (orden de `.bloque[data-grupo]` y de
  `[data-busqueda]` dentro de ellos, nombre `.g` y `small` del recuento). «Sin grupo» puede no estar en el lateral: se salta.

**Editar**: pulsar el lápiz abre o cierra el panel de su fila sin recargar (uno abierto como mucho; al abrir, foco en el
primer campo; `aria-expanded` al día). «Cancelar» y Escape lo cierran, devuelven el formulario a lo que tenía
(`reset`) y el foco al lápiz. Con tecla modificadora, el enlace funciona como enlace.

**Scroll**: al enviar un formulario de `#panel`, se guarda `scrollY` en `sessionStorage` (`busquedas-scroll`); al cargar se
restaura una vez y se borra. Tras pintar, `history.replaceState` deja la dirección en `/busquedas` si traía parámetros.

**`gestionOcupada()`**: verdadero si hay arrastre, guardado pendiente o fallido, un panel de edición abierto, texto en el
campo de alta o de grupo nuevo, o alguna tecla o pulsación dentro de `main` en los últimos 20 s.

`app.js`: se borra todo lo del modo de orden (`ordering` incluido). La recarga cada 20 s se salta si
`window.gestionOcupada && window.gestionOcupada()`. El calendario sigue ahí, sin cambios.

## Aspecto
Manual disegno, capítulos 05 y 06, con las variables que ya usa `styles.css` (paleta Acero); ningún color literal nuevo.
- `.bq-alta`: fondo `--banda`, radio 5 px, relleno 14 px, margen inferior 28 px; rejilla
  `minmax(0,1fr) auto auto auto auto`, separación 10 px, alineada abajo; etiquetas 12 px peso 500 en `--g`; margen
  superior 6 px bajo la cabecera.
- `.bq-cab`: fondo `--banda`, radio 5 px, alto mínimo 40 px, en línea, separación 8 px. `.bq-titulo` sin caja, 14 px peso
  700, color `--a`; borde inferior transparente que pasa a `--barra` al pasar el puntero y a `--a` con foco.
  Grupos separados 24 px.
- `.bq-fila`: rejilla `32px 18px minmax(0,1fr) auto 64px auto`, alto mínimo 44 px, filete inferior `--l`; al pasar el
  puntero, fondo `#26292b` ya existente en la hoja. Panel de edición a todo el ancho, fondo `--p`, relleno 16 px.
- `.bq-asa`: 32×40 px, sin fondo ni borde, `--g`, `cursor: grab`, `touch-action: none`; encima o con foco, `--t`.
- Botones de acción: `.icon-btn` de 32×32 px, `--g`, siempre visibles; papelera, `--n` solo al pasar el puntero.
- `.bq-marca`: raya de 3 px `--a`, posición fija, sin eventos de puntero. `.bq-fantasma`: fondo `--banda-on`, radio 5 px,
  relleno 8 px 12 px, 14 px, sin eventos de puntero, por encima de todo. `.bq-origen`: opacidad .35.
- `.bq-nueva`: barra izquierda de 3 px `--a` (sombra interior, sin mover el texto).
- Hasta 620 px: alta en dos columnas (campo y botón, a todo el ancho); fila `32px 14px minmax(0,1fr) auto` sin fecha,
  agencia ni recuento del grupo; botones de 36 px de ancho; «Ver fotos» y papelera del grupo siguen visibles. Sin desplazamiento horizontal a 360 px.
- Se borran las reglas que queden sin uso (`table.searches`, `.sep-*`, `.row-sep`, `.col-*`, `.order-hint`, `.grip`…),
  comprobando con `grep` que ninguna otra plantilla las usa.

## Criterio de aceptación
1. Alta con grupo: nace al final de ese grupo y redirige a `?nueva=<id>`; con un grupo ajeno, inexistente o no numérico, a «Sin grupo».
2. Dos altas seguidas en un grupo vacío quedan en los puestos 0 y 1; tres, 0, 1 y 2.
3. Editar cambiando de grupo la mueve al final del nuevo; sin cambiarlo, conserva el puesto.
4. `/searches/new` redirige; `/busquedas` con ids ajenos en `edit`, `nueva` o `grupo` responde 200 sin marcar nada.
5. La página trae, a la vez y sin parámetros, alta, asas de grupos y búsquedas, papeleras, edición oculta y grupo nuevo.
6. Un nombre con comillas simples, dobles y `<` sale escapado también en `data-confirma`.
7. «Sin grupo» vacío no se pinta; con búsquedas, sí y sin papelera.
8. En navegador: arrastrar una búsqueda a otro grupo, mover un grupo, teclado, renombrar, editar en la fila y anular con Escape.

## Pruebas
`python -m pytest -q` (el criterio 8 se comprueba aparte, en navegador).
