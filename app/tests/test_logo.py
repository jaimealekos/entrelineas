"""Logo del programa: el nombre en trazos, «entrelíneas», y su apertura animada."""

from __future__ import annotations

import re

import pytest
from PIL import Image

from app import main
from app.config import BUNDLE_DIR

LOGO = main.templates.env.get_template("_logo.html").module
ESTILO = (BUNDLE_DIR / "app" / "static" / "logo.css").read_text(encoding="utf-8")


def test_el_nombre_va_en_trazos_y_en_minuscula():
    for svg in (LOGO.logo("x"), LOGO.logo_fijo()):
        assert 'aria-label="entrelíneas"' in svg
        assert "<text" not in svg
    assert "Helvetica" not in ESTILO


def test_cada_copia_tiene_identificadores_propios_y_completos():
    uno, otro = LOGO.logo("uno"), LOGO.logo("otro")
    ids = re.findall(r'\bid="([^"]+)"', uno)
    assert len(ids) == len(set(ids))
    assert not set(ids) & set(re.findall(r'\bid="([^"]+)"', otro))
    referencias = re.findall(r'href="#([^"]+)"|url\(#([^)]+)\)', uno)
    assert {a or b for a, b in referencias} <= set(ids)


def test_las_fotos_de_la_tira_existen_y_encajan_en_su_hueco():
    imagenes = re.findall(r'<image [^>]*href="/static/([^?"]+)\?v=(\d+)"[^>]*width="(\d+)" height="(\d+)"', LOGO.logo("x"))
    assert len(imagenes) == 2
    for nombre, sello, ancho, alto in imagenes:
        assert sello != "0"
        with Image.open(BUNDLE_DIR / "app" / "static" / nombre) as foto:
            assert foto.width * int(alto) == foto.height * int(ancho)


def test_la_apertura_respeta_el_movimiento_reducido():
    reposo, _, apertura = ESTILO.partition("@media (prefers-reduced-motion: no-preference)")
    assert ":hover" not in reposo
    assert ":focus-visible" in apertura


@pytest.mark.parametrize("plantilla", sorted((BUNDLE_DIR / "app" / "templates").glob("*.html")), ids=lambda p: p.name)
def test_ninguna_pagina_ensena_el_nombre_con_mayuscula(plantilla):
    assert "Entrelíneas" not in plantilla.read_text(encoding="utf-8")


def test_acerca_de_ensena_las_ocho_fotos_del_logotipo():
    import re
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent / "app"
    html = (raiz / "templates" / "acerca.html").read_text(encoding="utf-8")
    lista = html.split("{% set negativos = [")[1].split("] %}")[0]
    nombres = re.findall(r"^  \('(\w+)',", lista, re.M)
    ficheros = {f.stem for f in (raiz / "static" / "negativos").glob("*.webp")}
    assert len(nombres) == 8 and set(nombres) == ficheros


@pytest.mark.parametrize("nombre", ["SINOPSIS_PROGRAMA", "DESARROLLO_PROGRAMA"])
def test_la_presentacion_es_la_misma_en_el_codigo_y_en_el_readme(nombre):
    import app

    readme = (BUNDLE_DIR.parent / "README.md").read_text(encoding="utf-8")
    texto = re.search(f"<!-- {nombre} -->(.*?)<!-- /{nombre} -->", readme, re.S).group(1)
    if nombre == "DESARROLLO_PROGRAMA":  # en el README, un bloque por frase y sin punto final
        texto = texto.replace("<br><br>", ". ") + "."
    texto = " ".join(re.sub(r"&nbsp;|<br>", " ", texto).split())
    assert texto == getattr(app, nombre)


@pytest.mark.parametrize("nombre", ["wordmark.svg", "wordmark-dark.svg"])
def test_el_letrero_del_readme_es_el_del_logotipo_y_cumple_el_formato(nombre):
    from xml.etree import ElementTree

    from scripts.letrero import DESTINO, genera

    svg = (DESTINO / nombre).read_text(encoding="utf-8")
    assert svg == genera()[nombre], "relanzar python -m scripts.letrero"
    raiz = ElementTree.fromstring(svg)
    ancho = raiz.get("width")
    assert raiz.get("viewBox") == f"0 -1000 {ancho} 1300" and raiz.get("height") == "1300"
    assert "prefers-reduced-motion: reduce" in svg
    assert "--wordmark-start, 1000ms" in svg and "--wordmark-repeat, infinite" in svg
    nombres = re.findall(r'\b(?:id|class)="([^"]+)"|@keyframes ([\w-]+)', svg)
    assert all((a or b).startswith("entrelineas-") for a, b in nombres)
    assert not re.search(r'href="(?!#|data:)', svg)
