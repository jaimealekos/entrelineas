# Módulo `logo`

Responsabilidad: pintar el nombre del programa, «entrelíneas», y su apertura animada.

## Ficheros
- `app/templates/_logo.html`: macros `logo(id)` (animado) y `logo_fijo()` (barra móvil).
- `app/static/logo.css`: colores, reposo y animación.
- `app/static/logo-negativos.webp` (tira) y `logo-destacada.webp` (la foto en positivo).
- `scripts/letrero.py`: genera de los anteriores el letrero animado del README
  (`docs/assets/wordmark.svg` y `wordmark-dark.svg`). Se relanza si cambia cualquiera de ellos.
- `tests/test_logo.py`.

## Reglas
- El nombre va siempre en minúscula y en trazos de Helvetica Neue Bold, con la geometría de
  disegno (`docs/manual/04-caja-de-titulo.md`: interletraje -0,045 em, ajuste de pares de la
  fuente). Ni el programa ni el repositorio llevan la fuente. Sin icono delante: así el
  nombre llena el ancho. El icono sigue de favicon y es lo que aparece al abrirse.
- `id` distinto por cada copia en la misma página. El elemento padre lleva `lg-zona`.
- `--lg-fondo`: color que se ve por las perforaciones (por defecto, `--f`).
- En «Acerca de» se abre además una vez al entrar (`data-abre-logo` → clase `lg-abierto`).
- La apertura sube y baja 300 unidades (0,3 del cuerpo): el padre deja ese aire libre.

## Fotografías
Tira de 11 fotogramas de 270×180 px cada 295 (en el SVG, 540×360 cada 590). Parada, se ven los
puestos 4 a 11; la destacada es el 8. Los puestos 1 a 3 solo pasan corriendo y repiten el 9, 10 y
11: así nunca coinciden en pantalla dos iguales.

| Puesto | Foto | Fichero en `app/static/negativos/` |
|---|---|---|
| 4 | militar de espaldas | `militar.webp` |
| 5 | garaje inundado | `garaje.webp` |
| 6 | escudos policiales desde arriba | `escudos.webp` |
| 7 | paraguas en la nieve | `nieve.webp` |
| 8 | furgón y rosario (destacada) | `furgon.webp` |
| 9 | limpieza del barro | `barro.webp` |
| 10 | niño con la cabeza rapada | `nino.webp` |
| 11 | duelo ante un cuerpo cubierto | `duelo.webp` |

Todas de Jaime Alekos (26-12-2026); no van bajo la licencia MIT. El crédito sale en
el README. «Acerca de» las enseña como película, sin ampliarlas: la lista `negativos` de
`acerca.html` sigue el orden de los puestos 4 a 11, porque el negativo se recorta de la tira.
`garaje` y `barro` venían con bandas negras: están recortadas a 3:2; las demás se guardan enteras.
Negativo: cada canal se invierte a un tramo que imita la máscara naranja de la película en color
(rojo 250→60, verde 190→32, azul 120→14); separación entre fotogramas, `#4a3a18`.

## Secuencia (2,7 s; cierre en 0,32 s)
Raya de luz por el corte → letras que se separan desde la tilde hacia los lados → película en
negativo que corre y frena → la tilde baja, rodea una foto como lápiz graso y vuelve → la foto
pasa a positivo y las demás se apagan. Con foco de teclado, igual. Con movimiento reducido, nada.

## Al cambiar tiempos
`@keyframes lg-lapiz` lleva la punta por el mismo eje que `.lg-eje` (`stroke-dashoffset`):
puntos cada 1/20 del tramo de trazado (1,3 a 2,1 s de 2,5), con el avance de
`cubic-bezier(.45,.05,.35,1)`. Si cambia la duración o la curva, se recalculan los dos.
