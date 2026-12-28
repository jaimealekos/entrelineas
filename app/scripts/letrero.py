"""Genera el letrero animado del README a partir del logotipo del programa.

    python -m scripts.letrero

Escribe ``docs/assets/wordmark.svg`` (día) y ``wordmark-dark.svg`` (noche). Las letras
y las fotografías salen de ``app/templates/_logo.html`` y ``app/static/``. La escena es
la de ``app/static/logo.css`` con dos diferencias, porque GitHub muestra el SVG como
imagen: se repite sola en vez de esperar al puntero y las letras se separan 250
unidades en vez de 300, para que quepan en el lienzo común.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path

PROGRAMA = Path(__file__).resolve().parent.parent / "app"
DESTINO = PROGRAMA.parent.parent / "docs" / "assets"

#: Borde izquierdo y ancho del nombre en reposo, en unidades de 1000 por em.
X0, ANCHO = 29, 4750
#: Segundos: ciclo completo, inicio del cierre y su duración.
CICLO, CIERRE, DURA_CIERRE = 12.5, 3.5, 0.32
#: Lo que se separan las dos mitades de las letras, y lo que se separan en el programa.
APERTURA, APERTURA_PROGRAMA = 250, 300
#: Retardo entre una letra y la siguiente (segundos).
ESCALON = 0.035

COLORES = {
    "wordmark.svg": {"letra": "#12151d", "tilde": "#e0281e", "luz": "#4f6b7d"},
    "wordmark-dark.svg": {"letra": "#eceae5", "tilde": "#ff3d33", "luz": "#a3bac9"},
}


def _keyframes(nombre: str, *pasos: tuple[float, str]) -> str:
    """Pasos en segundos -> ``@keyframes`` en porcentaje del ciclo."""
    cuerpo = " ".join(f"{100 * s / CICLO:.3f}% {{ {css} }}" for s, css in pasos)
    return f"    @keyframes entrelineas-{nombre} {{ {cuerpo} }}"


def _abre_y_cierra(
    nombre: str, reposo: str, abierto: str, inicio: float, dura: float, curva: str,
    curva_cierre: str = "cubic-bezier(.5,0,.2,1)", dura_cierre: float = DURA_CIERRE,
) -> str:
    return _keyframes(
        nombre,
        (0, reposo),
        (inicio, f"{reposo} animation-timing-function: {curva};"),
        (inicio + dura, abierto),
        (CIERRE, f"{abierto} animation-timing-function: {curva_cierre};"),
        (CIERRE + dura_cierre, reposo),
        (CICLO, reposo),
    )


def _lapiz(estilo: str) -> str:
    """Recorrido de la punta: el de ``lg-lapiz``, con la apertura del letrero."""
    bloque = estilo.split("@keyframes lg-lapiz {")[1].split("\n}")[0]
    dura = 2.5
    pasos = [(0.0, "transform: none;")]
    for pct, x, y, giro in re.findall(
        r"([\d.]+)% \{ transform: translate\((-?\d+)px, (-?\d+)px\) rotate\((\d+)deg\)", bloque
    ):
        if 0 < float(pct) < 100:
            # El trazo está fijo y la punta sube con las letras: baja lo que han subido.
            bajada = int(y) - (APERTURA_PROGRAMA - APERTURA if int(giro) else 0)
            pasos.append((
                float(pct) * dura / 100,
                f"transform: translate({x}px, {bajada}px) rotate({giro}deg);",
            ))
    return _keyframes("lapiz", *pasos, (dura, "transform: none;"), (CICLO, "transform: none;"))


def _estilo(logo_css: str, color: dict[str, str]) -> str:
    partes = {
        # clase: (reposo, animación)
        "sup": "", "inf": "",
        "col": "transform: scaleY(0); transform-box: fill-box; transform-origin: center;",
        "tira": "transform: translateX(1770px); visibility: hidden;",
        "neg": "", "pos": "opacity: 0;", "trazo": f"opacity: 0; fill: {color['tilde']};",
        "eje": "fill: none; stroke: #fff; stroke-width: 130; stroke-dasharray: 2136; "
               "stroke-dashoffset: 2136;",
        "luz": f"fill: {color['luz']}; opacity: 0; transform: scaleX(0); "
               "transform-box: fill-box; transform-origin: 55% center;",
        "lapiz": f"fill: {color['tilde']}; transform-origin: 2556px -581px; "
                 "transform-box: view-box;",
    }
    clases = [
        f"    .entrelineas-{n} {{ {css + ' ' if css else ''}animation: entrelineas-{n} {CICLO}s linear "
        "calc(var(--wordmark-start, 1000ms) + var(--entrelineas-i, 0) * "
        f"{ESCALON}s) var(--wordmark-repeat, infinite) both; }}"
        for n, css in partes.items()
    ]
    muelle, freno = "cubic-bezier(.3,1.25,.4,1)", "cubic-bezier(.2,.7,.2,1)"
    fundido = "ease-in-out"
    fotogramas = [
        _keyframes(
            "luz",
            (0, f"transform: scaleX(0); opacity: 1; animation-timing-function: {freno};"),
            (.34, f"transform: scaleX(1); opacity: 1; animation-timing-function: {freno};"),
            (.62, "transform: scaleX(1); opacity: 0;"),
            (CICLO, "transform: scaleX(1); opacity: 0;"),
        ),
        _abre_y_cierra("sup", "transform: none;", f"transform: translateY(-{APERTURA}px);", .16, .62, muelle),
        _abre_y_cierra("inf", "transform: none;", f"transform: translateY({APERTURA}px);", .16, .62, muelle),
        _abre_y_cierra("col", "transform: scaleY(0);", "transform: scaleY(1);", .16, .62, freno),
        _abre_y_cierra("tira", "transform: translateX(1770px); visibility: hidden;",
                       "transform: none; visibility: visible;", .1, 1.25,
                       "cubic-bezier(.12,.62,.14,1)", "ease-in"),
        _abre_y_cierra("trazo", "opacity: 0;", "opacity: 1;", 1.3, .01, "linear", "linear", .12),
        _abre_y_cierra("eje", "stroke-dashoffset: 2136;", "stroke-dashoffset: 0;", 1.3, .8,
                       "cubic-bezier(.45,.05,.35,1)", "step-end"),
        _abre_y_cierra("pos", "opacity: 0;", "opacity: 1;", 2, .7, fundido, "linear", .2),
        _abre_y_cierra("neg", "opacity: 1;", "opacity: .38;", 2, .7, fundido, "linear", .2),
        _lapiz(logo_css),
    ]
    quieto = ", ".join(f".entrelineas-{n}" for n in partes)
    return "\n".join([
        *clases, *fotogramas,
        f"    @media (prefers-reduced-motion: reduce) {{ {quieto} {{ animation: none; }} }}",
    ])


def _imagen(nombre: str) -> str:
    datos = (PROGRAMA / "static" / nombre).read_bytes()
    return "data:image/webp;base64," + base64.b64encode(datos).decode("ascii")


def _dibujo(plantilla: str) -> str:
    """El SVG de la macro ``logo``, con los nombres del letrero y las fotos dentro."""
    macro = plantilla.split("{% macro logo(id) %}")[1].split("{% endmacro %}")[0]
    dentro = re.search(r"<svg [^>]*>\n(.*)</svg>", macro, re.S).group(1)
    dentro = dentro.replace("{{ id }}-", "entrelineas-")
    dentro = re.sub(r'href="/static/([\w.-]+)\?v=[^"]*"', lambda m: f'href="{_imagen(m[1])}"', dentro)
    # Las perforaciones del programa se pintan con el fondo de la página. Aquí el fondo es
    # transparente: se pinta la película que queda entre ellas.
    pelicula, sustituciones = re.subn(
        r'<rect class="lg-base"[^>]*/>\s*<path class="lg-perf"[^>]*/>',
        '<path fill="#4a3a18" d="M-1793 -545H4757V-515H-1793ZM-1793 -479H4757V-51H-1793ZM-1793 -15H4757V15H-1793Z"/>\n'
        '      <path fill="none" stroke="#4a3a18" stroke-width="38" stroke-dasharray="37.75 36" '
        'stroke-dashoffset="37.75" d="M-1773 -497H4757M-1773 -33H4757"/>',
        dentro,
    )
    if sustituciones != 1:
        raise SystemExit("la tira de _logo.html ha cambiado: revisar scripts/letrero.py")
    for mitad in ("sup", "inf"):
        trozo = pelicula.split(f'<g class="lg-{mitad}">')
        pelicula = trozo[0] + "<g>" + trozo[1].replace('class="lg-m"', f'class="entrelineas-{mitad}"', 11)
    cambios = {
        'class="lg-m lg-sube"': 'class="entrelineas-sup"',
        'class="lg-tilde lg-punta"': 'class="entrelineas-lapiz"',
        "--i:": "--entrelineas-i:",
        "lg-": "entrelineas-",
    }
    for viejo, nuevo in cambios.items():
        pelicula = pelicula.replace(viejo, nuevo)
    return pelicula


def genera() -> dict[str, str]:
    plantilla = (PROGRAMA / "templates" / "_logo.html").read_text(encoding="utf-8")
    logo_css = (PROGRAMA / "static" / "logo.css").read_text(encoding="utf-8")
    dibujo = _dibujo(plantilla)
    return {
        nombre: (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -1000 {ANCHO} 1300" width="{ANCHO}" '
            'height="1300" role="img" aria-label="entrelíneas">\n'
            "  <!-- Generado por app/scripts/letrero.py. Fotografías © Jaime Alekos, fuera de la licencia MIT. -->\n"
            f"  <style>\n{_estilo(logo_css, color)}\n  </style>\n"
            f'  <g transform="translate(-{X0} 0)" fill="{color["letra"]}">\n{dibujo}  </g>\n</svg>\n'
        )
        for nombre, color in COLORES.items()
    }


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre, svg in genera().items():
        (DESTINO / nombre).write_text(svg, encoding="utf-8")
        print(f"{DESTINO / nombre}: {len(svg) // 1024} KB")


if __name__ == "__main__":
    main()
