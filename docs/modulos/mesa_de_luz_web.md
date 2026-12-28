# Módulo `mesa_de_luz_web`

Nivel: normal.
Responsabilidad: aspecto y comportamiento de la interfaz «Mesa de luz» en todas las páginas. Los datos y las rutas
son de `mesa_de_luz_datos.md`, ya implementado. No se toca Python, salvo pruebas.

## Referencia visual
La maqueta aprobada es `build/maquetas/b.html` con `build/maquetas/base.css` y `build/maquetas/comun.js`; capturas en
`build/maquetas/b_{hoy,archivo,persona,foto}.png`. Colores, medidas, letra y disposición se copian de ahí.
El color de acento cambió el 25-12-2026: del ámbar a la paleta Acero (`:root` de `styles.css`).
La maqueta pinta con JS; la app, con Jinja en el servidor. Lo que diga este contrato manda sobre la maqueta.

## Ficheros
- `app/static/styles.css` (se reescribe), `app/static/app.js`, todas las de `app/templates/`, y una nueva
  `app/templates/_fotos.html` con las macros.
- Ya puestos, no se tocan: `app/static/fuentes/{geist,geistmono}-{latin,latin-ext}.woff2` (24-12; antes Hanken y Martian),
  `app/static/icono.svg`, `app/static/icono_peq.svg`, `app/static/icono.png`.
- Pruebas: `tests/test_mesa_de_luz_web.py` (nuevo); las existentes siguen en verde sin cambiarlas.

## Piezas comunes
- Variables de `:root` de la maqueta B. `@font-face` locales con `font-display: swap`; nada se pide a Internet.
- `base.html`: con usuario, rejilla `264px minmax(0,1fr)` con el lateral de la maqueta; sin usuario (login), solo el contenido.
  Favicon: `icono_peq.svg` (`image/svg+xml`) y `icono.png` de reserva.
- Lateral: enlace a `/` con el logo (`logo.md`), que es la entrada a Novedades;
  Búsquedas (`/busquedas`), Archivo (`lateral.total`), Ajustes, Acerca de (`/acerca`); después los grupos: banda de color plegable (`details.bloque`; los plegados, en
  `localStorage`, clave `grupos-plegados`) con el nombre enlazado a `/groups/<id>`, su número de búsquedas y, plegada,
  la suma de nuevas («Sin grupo» vacío no sale); dentro,
  sus búsquedas, enlazadas a `/searches/<id>`, con la cuenta roja si `nuevas` > 0 o, si no, `ultima|dia_corto`
  («–» si no hay). `running`: el indicador que gira. `error`: «⚠» con el error en `title`. Pausada: nombre atenuado.
  Página actual: clase `on` y `aria-current="page"` (en la ficha, la búsqueda de la foto). «Nueva búsqueda»
  (`/searches/new`) es un «+» en la línea de Búsquedas; salir (`POST /logout`), en la cabecera de Ajustes.
  Nombre que no cabe: una línea, se funde con el fondo por el lado con texto oculto y se arrastra para leerlo (sin abrir la búsqueda).
  El lateral conserva su scroll entre páginas (`sessionStorage`, clave `lateral`).
- Hasta 900 px: el lateral se pliega tras una barra superior con el icono, el nombre y un botón «Menú»
  (`aria-expanded`); abierto, ocupa el ancho.
- Macro `filas(fotos, alto)`: filas justificadas como `filas()` de `comun.js`: `flex: <proporcion> 1 <proporcion*alto>px`,
  `aspect-ratio`, relleno final. Clase `nv` si `foto.nueva`. Imagen `/mini/<id>/640`, `loading="lazy"`, `decoding="async"`,
  `alt` = titular. Pie al pasar el ratón o con el foco: búsqueda en negrita y titular. Sin `thumbnail_path`: «sin imagen».
- Macro `chips(agencias, agencia, base)`: «Todas» y una por agencia, como enlaces; solo si hay más de una.
- Con más de una foto por fila el alto no pasa del doble de `alto`; una foto sola no ocupa toda la fila.

## Páginas
- **Novedades** (`novedades.html`): cabecera fija con título, «N fotos desde la última visita» y chips; botón
  «Marcar todo como visto» (`POST /novedades/vistas` con `hasta`). Un bloque por reportaje, alto 230 si tiene más de 6
  fotos y 260 si no; en su cabecera, nombre (enlace a la búsqueda), titular, agencia, `dia_corto` y número de fotos.
  Sin marco rojo: aquí todo es nuevo. Sin nuevas: «Sin novedades desde la última visita» y, debajo, «Lo último» por días.
- **Archivo** (`archivo.html`): por días con `fecha_larga`, hasta cuatro nombres de búsqueda y número de fotos; alto 112. A la
  derecha, `es` con todos los meses, barra proporcional al mes con más fotos y el mes actual marcado; el año, como
  rótulo al cambiar. Los enlaces conservan `agencia`.
- **Búsqueda** (`search_view.html`): cabecera con nombre, agencia, fotos y MB; «Actualizar ahora» (con `volver=busqueda`) y «Editar»
  (`/busquedas?edit=<id>`). Por días, alto 220. A la derecha, sus meses, con enlace a
  `?page=<pagina>#m-<mes>`; el primer día de cada mes de la página lleva `id="m-<mes>"`. Conserva la paginación, el
  histórico y el estado vacío. Error de la última pasada, visible bajo la cabecera.
- **Grupo** (`group_view.html`): igual, con los chips de sus búsquedas, sin meses.
- **Foto** (`asset.html`): visor de la maqueta (`.ft`): foto entera sin ampliarla más allá de su tamaño, franja invisible a cada lado que pasa de foto (`.fl`)
  (`rel="prev"`/`rel="next"`), pie debajo con titular, texto, fotógrafo (enlace `url_del_fotografo`), agencia, captura y
  descarga; «Ver en la agencia». El resto (crédito, ID, tamaño, palabras clave, metadatos en bruto) en un
  `<details>` «Más datos». A la derecha, la tira: mismo marcado, clases y comportamiento que en `tira_miniaturas.md`, con
  `/mini/<id>/240`. Clic en la foto: tamaño real, con desplazamiento y la tira oculta; si es menor que el visor, centrada. Foto nueva: línea roja discontinua (`sin-ver`), como hoy.
- **Búsquedas** (`dashboard.html`): la tabla actual (estado, calendario, edición, grupos y orden) con el aspecto nuevo y sin
  huecos: la columna del nombre se estira y las demás se ajustan a su contenido.
- **Ajustes** (`settings.html`, estilos `.aj*`): estadísticas y cajas a 760 px fijos (en pantallas menores, el ancho disponible); título de cada caja
  en banda de color; rótulos a 15 px, ayudas a 14,5 px en `#c5c9cb`; sin mayúsculas ni letra fija salvo en rutas y órdenes.
- **Acerca de** (`acerca.html`, estilos `.ac*`): logotipo, versión, créditos, repositorio (sin sinopsis) y los negativos (positivo al pasar el puntero, sin ampliación), sin rótulo ni explicación.
- **Formulario, actividad, login y login asistido**: mismo contenido y campos, con el aspecto nuevo.

## Comportamiento (`app.js`)
- Lo que dependía de `pathname === "/"` pasa a `/busquedas`: recarga cada 20 s, calendario y orden.
- ← y → siguen `a[rel="prev"]` y `a[rel="next"]`; `Escape` en la ficha vuelve a la búsqueda. Dentro de `input`, `select` y `textarea`, ninguna.
- La tira conserva su scroll como hoy.

## Accesibilidad
Contraste mínimo 4,5:1 en texto; foco visible en el color de acento (`--a`); todo se usa con teclado; `prefers-reduced-motion` sin transiciones.

## Criterio de aceptación
1. Ninguna plantilla ni hoja de estilo pide nada a otro servidor (salvo enlaces que abre el usuario).
2. El lateral sale en todas las páginas con usuario y no en el login; la página actual lleva `aria-current="page"`.
3. Novedades con y sin nuevas; el botón manda `hasta`.
4. Los enlaces de meses conservan la agencia y, en una búsqueda, apuntan a su página y ancla.
5. La ficha conserva `rel`, `sin-ver`, `tira`, `actual` y `nueva` (pruebas actuales en verde).
6. Sin desplazamiento horizontal a 1920, 1440, 1024 y 390 px.
7. Un título con `<script>` sale escapado.

## Comando de pruebas
`python -m pytest -q -p no:cacheprovider`
