<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/wordmark-dark.svg">
    <img alt="entrelíneas" src="docs/assets/wordmark.svg" width="380">
  </picture>
</h1>

<p align="center">
  <a href="docs/CHANGELOG.md"><img alt="Versión" src="https://img.shields.io/github/v/release/jaimealekos/entrelineas?label=versi%C3%B3n"></a>
  <a href="LICENSE"><img alt="Licencia: MIT" src="https://img.shields.io/badge/licencia-MIT-green"></a>
  <img alt="Plataforma" src="https://img.shields.io/badge/plataforma-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776ab">
</p>

<p align="center"><strong><!-- SINOPSIS_PROGRAMA -->Vigilante de fotógrafos de agencia: AP, Reuters, AFP y Getty<!-- /SINOPSIS_PROGRAMA --></strong></p>

<p align="center"><!-- DESARROLLO_PROGRAMA -->Busca cada cierto tiempo por fotógrafo o por texto en las&nbsp;cuatro&nbsp;agencias<br><br>Descarga las fotos nuevas con su pie, autor, crédito y fecha, y las archiva en&nbsp;el&nbsp;equipo<br><br>Las reúne en una portada, agrupadas por noticia, y marca las que aún no se&nbsp;han&nbsp;visto<!-- /DESARROLLO_PROGRAMA --></p>

<p align="center"><a href="https://github.com/jaimealekos/entrelineas/releases/latest"><strong>Descarga para Windows, macOS o Linux</strong></a>: descomprimir y abrir entrelineas. No&nbsp;requiere&nbsp;instalación.</p>

![Novedades](docs/screenshots/01-novedades.png)

## Funciones

- **Búsquedas.** Por fotógrafo o por texto, en AP, Reuters, AFP y Getty. Se ordenan en grupos, por arrastre; cada grupo tiene su página con todas sus fotos.
- **Refresco programado.** Todas las búsquedas en un lote, cada 24 h como mínimo, con un adelanto aleatorio. También a petición.
- **Novedades.** Portada con las fotos nuevas de todas las búsquedas, agrupadas por reportaje. Cada foto queda vista cuando aparece entera al desplazarse.
- **Ficha de foto.** Pie, autor, crédito y fecha. Copia el pie, descarga la imagen y abre la foto en la web de la agencia. `←` y `→` recorren la búsqueda; una tira de miniaturas marca en rojo las nuevas.
- **Archivo.** Todas las fotos por días y meses, con filtro por agencia. Calendario por búsqueda con los días que tienen fotos.
- **Histórico y retención.** Rellena hacia atrás hasta el límite de cada búsqueda, en meses o en MB, y borra lo que lo supera.
- **Retroceso ante bloqueos.** Un HTTP 429 o 403 deja la agencia en pausa de 30 min a 24 h; las búsquedas fallidas se repiten al acabar.
- **Avisos.** Por webhook, uno por avería: agencia caída o sesión de Reuters caducada.

| Ficha de foto | Búsquedas y calendario |
|---|---|
| ![Ficha de foto](docs/screenshots/02-ficha.png) | ![Búsquedas y calendario](docs/screenshots/03-busquedas.png) |
| **Fotos de un grupo** | **Archivo por meses** |
| ![Fotos de un grupo](docs/screenshots/04-grupo.png) | ![Archivo por meses](docs/screenshots/05-archivo.png) |

## Requisitos

- Windows, macOS o Linux. El paquete incluye Python y las dependencias.
- Reuters: cuenta propia de Reuters Connect y un navegador (Chrome, Edge, Brave o Chromium). Los paquetes de macOS y Linux incluyen Chromium. AP, AFP y Getty no piden cuenta.
- Permiso de escritura en la carpeta del programa: no descomprimir en `C:\Archivos de programa`.

## Uso

1. Descomprimir el paquete y abrir `entrelineas.bat` (Windows), `entrelineas.app` (macOS) o `./entrelineas` (Linux). El programa queda en un icono junto al reloj y el panel se abre en el navegador.
2. Entrar con `admin` / `admin` y cambiar la contraseña en Ajustes, «Cuenta de usuario».
3. En Búsquedas, añadir una con su agencia, tipo, consulta y grupo. Se llena sola la primera vez.
4. Para Reuters, iniciar la sesión una vez en Ajustes, «Iniciar sesión en Reuters».

Referencia completa: [manual](docs/manual.md). Servidor con Docker o systemd: [despliegue](app/deploy/README.md). Desde el código: [contribuciones](.github/CONTRIBUTING.md).

## Agencias

| Agencia | Cuenta | Método | Tamaño guardado |
|---|---|---|---|
| AP | no | API pública de búsqueda | 1024 px |
| Getty | no | páginas de gettyimages.es | 2048 px |
| AFP | no | a través de Getty | 2048 px |
| Reuters | necesaria | navegador con la sesión del usuario | 640 px |

Los tamaños son los de la mayor previsualización que cada servicio da sin licencia, con marca de agua. El programa no descarga originales. En Getty y AFP, el nombre del fotógrafo tiene que ser exacto y completo.

## Configuración

`config.local.yaml`, junto al programa. Se crea en el primer arranque; todas las claves están comentadas en [`config.example.yaml`](app/config.example.yaml).

| Clave | Por defecto | Efecto |
|---|---|---|
| `mode` | `live` | `live`: agencias reales; `mock`: fotos sintéticas, sin red. Desde el código, `mock` |
| `data_dir` | `./data` | base, fotos, sesión de Reuters y registro. Copiar esta carpeta es la copia de seguridad |
| `refresh_jitter_minutes` | `20` | adelanto aleatorio máximo del refresco |
| `getty_fichas_por_hora` | `20` | fotos de Getty y AFP a 2048 px por hora; pasado el tope, a 612 px |
| `reuters_keepalive_minutes` | `60` | intervalo con el que se mantiene viva la sesión de Reuters |
| `reuters_autologin` | `false` | un intento de entrada automática por caída de sesión, nunca con CAPTCHA |
| `alerts.webhook_url` | vacío | dirección que recibe los avisos |

## Privacidad

Las fotos, la base y las contraseñas quedan en el equipo. El programa se conecta a las agencias, a `googleapis.com` para saber la versión vigente de Chrome y, si se configura, al webhook de avisos. Sin telemetría.

## Licencia

[MIT](LICENSE) © 2026 Jaime Alekos. Las fotografías del logotipo (`app/app/static/logo-*.webp`, `app/app/static/negativos/` y `docs/assets/`) son de Jaime Alekos y quedan fuera de la licencia MIT. Las de las capturas pertenecen a sus autores y agencias. Programa no afiliado a AP, Reuters, AFP ni Getty Images.
