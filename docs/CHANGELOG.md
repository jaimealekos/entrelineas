# Registro de cambios

Formato: [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Versiones: [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

### Cambiado
- El repositorio pasa a llamarse `entrelineas` y el programa vive en `app/`.
- Documentación, comentarios y páginas de las versiones, solo en español.

## [1.5.0] - 2026-12-28

### Añadido
- Portada de novedades, archivo por meses y menú lateral.
- Búsquedas y grupos se gestionan en una sola página, con arrastre y teclado.
- Barra de acciones sobre la foto abierta y tira de miniaturas de su búsqueda.
- `←` y `→` recorren las fotos de una búsqueda.
- La columna de meses destaca el que está a la vista.
- Página «Acerca de».

### Cambiado
- El programa pasa a llamarse entrelíneas, con logotipo y letra nuevos.

### Corregido
- Un titular largo ya no parte la fecha ni corta el recuento de fotos.
- Las fotos verticales se ajustan enteras a la ventana.

## [1.4.0] - 2026-12-16

Sin paquetes publicados.

### Añadido
- Calendario con los días que tienen fotos de cada búsqueda.
- Tope de fichas grandes de Getty y AFP por hora y hueco mínimo entre peticiones.
- Las búsquedas fallidas se repiten al acabar el retroceso de su agencia.
- Zona horaria del contenedor con `TZ`.

### Corregido
- Un 429 a mitad de las descargas ya no pierde fotos: se recogen en la pasada siguiente.
- El login asistido de Reuters abre Chrome sin Playwright.

## [1.3.0] - 2026-12-07

### Añadido
- Grupos de búsquedas con página propia.
- Login automático y asistido de Reuters, los dos opcionales.
- Módulo de descarga propio para Getty y AFP.
- Retroceso por agencia ante un 429 o un 403.

### Cambiado
- Getty se consulta en gettyimages.es.
- El refresco global no baja de 24 h.
- Cambiar la contraseña cierra todas las sesiones del usuario.

### Corregido
- Reuters vuelve a buscar tras el cambio de su web.

## [1.2.2] - 2026-08-28

### Corregido
- Un solo aviso por avería; la sesión de Reuters tiene el suyo.

## [1.2.1] - 2026-08-19

### Corregido
- Un fallo al abrir el navegador ya no afecta a las búsquedas siguientes.

## [1.2.0] - 2026-08-18

### Añadido
- El programa vive en un icono junto al reloj, sin ventana de consola.
- Una búsqueda recién creada se llena sola.

### Cambiado
- El login de Reuters se completa al cerrar la ventana.

## [1.1.0] - 2026-08-09

### Añadido
- Las fotos sin ver salen destacadas.
- El nombre del fotógrafo enlaza a su trabajo en la agencia.

### Corregido
- Búsqueda de AP, login de Reuters en Linux y arranque en macOS.

## [1.0.0] - 2026-08-03

Primera versión pública.
