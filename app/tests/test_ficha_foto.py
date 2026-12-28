"""Ficha de foto: los enlaces que siguen las teclas ← y →, y la marca de sin ver.

app.js localiza las vecinas por ``rel="prev"`` y ``rel="next"``; aquí se vigila
que la ficha los lleve, en el orden de la galería y sin salir de la búsqueda.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html import unescape
from types import SimpleNamespace

import pytest
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main, services
from app.database import Base
from app.models import Asset, Search, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


def _search(session, user, name):
    search = Search(name=name, agency="ap", kind="text", query=name, user_id=user.id)
    session.add(search)
    session.flush()
    return search


def _asset(session, search, day):
    moment = datetime(2026, 12, day, 12, tzinfo=timezone.utc)
    asset = Asset(
        search_id=search.id,
        agency="ap",
        external_id=f"{search.name}-{day}",
        captured_at=moment,
        downloaded_at=moment,
        file_bytes=1,
    )
    session.add(asset)
    session.flush()
    return asset


def _request(path, cookie=None):
    headers = [(b"cookie", cookie.encode())] if cookie else []
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": b"",
            "headers": headers,
            "app": main.app,
        }
    )


def _open(session, user, asset, cookie=None):
    request = _request(f"/asset/{asset.id}", cookie)
    return main.asset_detail(asset.id, request, db=session, user=user)


def _neighbours(session, user, asset):
    html = _open(session, user, asset).body.decode()
    found = {}
    for tag in re.findall(r"<a [^>]*>", html):
        rel = re.search(r'rel="(prev|next)"', tag)
        if rel:
            found[rel.group(1)] = int(re.search(r'href="/asset/(\d+)"', tag).group(1))
    return found


def _tira(html):
    found = re.search(r'<nav class="tira"[^>]*>.*?</nav>', html, re.S)
    assert found, "la ficha no tiene la tira de miniaturas"
    return found.group(0)


def _tira_tags(html):
    tags = {}
    for tag in re.findall(r"<a [^>]*>", _tira(html)):
        match = re.search(r'href="/asset/(\d+)"', tag)
        if match:
            tags[int(match.group(1))] = tag
    return tags


def _tira_order(html):
    return [int(n) for n in re.findall(r'<a [^>]*href="/asset/(\d+)"', _tira(html))]


def _classes(tag):
    match = re.search(r'class="([^"]*)"', tag)
    return match.group(1).split() if match else []


def _tira_cabecera(html):
    found = re.search(r'<div class="tira-cabecera">(.*?)</div>', _tira(html), re.S)
    assert found, "la tira no tiene cabecera"
    return re.sub(r"<[^>]+>", " ", found.group(1)).strip()


def test_la_tira_lleva_las_fotos_de_la_busqueda_en_su_orden(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    mine, other = _search(session, user, "una"), _search(session, user, "otra")
    for day in (1, 3, 5):
        _asset(session, mine, day)
    for day in (2, 4):
        _asset(session, other, day)
    session.flush()

    expected = [a.id for a in services.search_assets(session, mine.id, per_page=100)[0]]
    strip = services.search_strip(session, mine.id)
    assert [row.id for row in strip] == expected
    assert all(not isinstance(row, Asset) for row in strip)

    html = _open(session, user, services.search_assets(session, mine.id)[0][0]).body.decode()
    assert _tira_order(html) == expected
    other_ids = {a.id for a in services.search_assets(session, other.id, per_page=100)[0]}
    assert set(_tira_order(html)).isdisjoint(other_ids)


def test_la_tira_no_se_corta_en_una_pagina_de_galeria(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    moment = datetime(2026, 12, 1, tzinfo=timezone.utc)
    session.add_all(
        Asset(
            search_id=search.id,
            agency="ap",
            external_id=f"foto-{n}",
            downloaded_at=moment,
            file_bytes=1,
        )
        for n in range(150)
    )
    session.flush()

    assert len(services.search_strip(session, search.id)) == 150


def test_en_la_tira_solo_las_nuevas_llevan_clase_nueva(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    old, new = _asset(session, search, 1), _asset(session, search, 5)
    old.title, new.title = "Vieja", "Nueva"
    session.flush()

    tags = _tira_tags(_open(session, user, old).body.decode())
    assert "nueva" in _classes(tags[new.id])
    assert "nueva" not in _classes(tags[old.id])


def test_abrir_una_nueva_la_desmarca_en_la_tira_y_baja_la_cuenta(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    old = _asset(session, search, 1)
    new_a, new_b = _asset(session, search, 5), _asset(session, search, 6)
    for asset, title in ((old, "Vieja"), (new_a, "Nueva A"), (new_b, "Nueva B")):
        asset.title = title
    session.flush()

    html = _open(session, user, old).body.decode()
    tags = _tira_tags(html)
    assert "nueva" in _classes(tags[new_a.id])
    assert "nueva" in _classes(tags[new_b.id])
    assert "2 nuevas" in _tira_cabecera(html)

    html = _open(session, user, new_b).body.decode()
    tags = _tira_tags(html)
    assert "nueva" not in _classes(tags[new_b.id])
    assert "nueva" in _classes(tags[new_a.id])
    assert "1 nueva" in _tira_cabecera(html)
    assert " · nueva" not in tags[new_b.id]
    assert " · nueva" in tags[new_a.id]

    html = _open(session, user, new_a).body.decode()
    tags = _tira_tags(html)
    assert "nueva" not in _classes(tags[new_a.id])
    assert "nueva" not in _classes(tags[new_b.id])
    assert "tira-nuevas" not in _tira(html)


def test_solo_la_abierta_lleva_actual_y_la_posicion_es_la_suya(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    assets = [_asset(session, search, day) for day in (1, 3, 5)]
    session.flush()
    expected = [a.id for a in services.search_assets(session, search.id, per_page=100)[0]]

    for position, asset_id in enumerate(expected, start=1):
        html = _open(session, user, session.get(Asset, asset_id)).body.decode()
        tags = _tira_tags(html)
        actuales = [asset for asset, tag in tags.items() if "actual" in _classes(tag)]
        assert actuales == [asset_id]
        assert 'aria-current="true"' in tags[asset_id]
        assert f"{position} / {len(expected)}" in _tira_cabecera(html)
        for other_id, tag in tags.items():
            if other_id == asset_id:
                assert 'tabindex="-1"' not in tag
            else:
                assert 'aria-current' not in tag
                assert 'tabindex="-1"' in tag


def test_las_vecinas_siguen_la_galeria_sin_salir_de_la_busqueda(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    mine, other = _search(session, user, "una"), _search(session, user, "otra")
    for day in (1, 3, 5):
        _asset(session, mine, day)
    for day in (2, 4):
        _asset(session, other, day)
    first, middle, last = services.search_assets(session, mine.id)[0]

    assert _neighbours(session, user, first) == {"next": middle.id}
    assert _neighbours(session, user, middle) == {"prev": first.id, "next": last.id}
    assert _neighbours(session, user, last) == {"prev": middle.id}


def test_la_foto_nueva_sale_marcada_solo_la_primera_vez(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    old, new = _asset(session, search, 1), _asset(session, search, 5)
    for asset in (old, new):
        asset.preview_path = "x.jpg"
    session.flush()

    first = _open(session, user, new)
    assert 'class="sin-ver"' in first.body.decode()
    assert first.headers["cache-control"] == "no-store"
    assert "sin-ver" not in _open(session, user, new).body.decode()
    assert "sin-ver" not in _open(session, user, old).body.decode()


def test_entrando_por_la_galeria_la_marca_sigue_la_frontera_de_la_sesion(session):
    """La galería adelanta ``seen_at``: la ficha tiene que mirar la cookie."""
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    new = _asset(session, search, 5)
    new.preview_path = "x.jpg"
    session.flush()

    gallery = main.search_view(
        search.id, _request(f"/searches/{search.id}"), page=1, db=session, user=user
    )
    cookie = gallery.headers["set-cookie"].split(";")[0]

    assert 'class="sin-ver"' in _open(session, user, new, cookie).body.decode()
    assert "sin-ver" not in _open(session, user, new, cookie).body.decode()


def test_la_tira_se_corta_por_dias(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    first = _asset(session, search, 21)
    second = _asset(session, search, 20)
    # Sin fecha de captura cuenta la de descarga, como en el orden de la galería.
    third = Asset(
        search_id=search.id,
        agency="ap",
        external_id="sin-captura",
        downloaded_at=datetime(2026, 12, 20, 9, tzinfo=timezone.utc),
        file_bytes=1,
    )
    session.add(third)
    session.flush()

    html = _tira(_open(session, user, first).body.decode())
    pieces = re.findall(r'class="tira-dia">([^<]+)<|href="/asset/(\d+)"', html)

    assert [day or int(number) for day, number in pieces] == [
        "lunes 21 de diciembre de 2026",
        first.id,
        "domingo 20 de diciembre de 2026",
        second.id,
        third.id,
    ]


def test_foto_menor_que_el_visor_queda_centrada_a_tamano_real():
    """Las de Reuters (640 px) y las comps de Getty (612 px) caben de sobra: si el
    visor deja de ser rejilla al pulsarlas, se pegan arriba con un hueco debajo."""
    css = (main.BUNDLE_DIR / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    visor = re.search(r"^\.vi-foto \{(.*?)\}", css, re.S | re.M).group(1)
    ampliado = re.search(r"^\.ft:has\(img\.full\) \.vi-foto \{(.*?)\}", css, re.S | re.M).group(1)
    assert "display: grid" in visor and "place-items: center" in visor
    assert "display" not in ampliado and "place-items" not in ampliado


def _fm(html):
    found = re.search(r'<nav class="fm"[^>]*>.*?</nav>', html, re.S)
    assert found, "la ficha no tiene la barra de acciones"
    return found.group(0)


def _data_pie(html):
    found = re.search(r'<button [^>]*id="copiar-pie"[^>]*>', _fm(html))
    assert found, "la ficha no tiene el botón de copiar pie"
    attr = re.search(r'data-pie="([^"]*)"', found.group(0))
    assert attr, "el botón de copiar pie no lleva data-pie"
    return unescape(attr.group(1))


def test_next_new_id_sigue_la_tira_da_la_vuelta_y_nunca_devuelve_la_propia():
    strip = [SimpleNamespace(id=n) for n in (1, 2, 3, 4)]
    assert services.next_new_id(strip, 2, {3, 4}) == 3
    assert services.next_new_id(strip, 2, {4, 1}) == 4
    assert services.next_new_id(strip, 4, {2, 1}) == 1
    assert services.next_new_id(strip, 3, {3}) is None
    assert services.next_new_id(strip, 3, {3, 1}) == 1
    assert services.next_new_id(strip, 1, set()) is None


def test_con_nuevas_la_barra_lleva_la_siguiente_nueva_sin_rel(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 3, tzinfo=timezone.utc)
    old, new_a, new_b = (_asset(session, search, day) for day in (1, 5, 6))
    session.flush()

    html = _open(session, user, old).body.decode()
    found = re.search(
        r'<a [^>]*id="siguiente-nueva"[^>]*>.*?</a>', _fm(html), re.S
    )
    assert found, "la ficha no ofrece la siguiente nueva"
    tag = found.group(0)
    assert f'href="/asset/{new_b.id}"' in tag
    assert "Siguiente nueva · 2" in tag
    assert "rel=" not in tag


def test_sin_nuevas_no_hay_siguiente_nueva(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    search.seen_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
    old = _asset(session, search, 1)
    session.flush()

    html = _open(session, user, old).body.decode()
    assert 'id="siguiente-nueva"' not in html


def test_volver_apunta_a_la_busqueda_y_no_tiene_data_volver(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    asset = _asset(session, search, 1)
    session.flush()

    html = _open(session, user, asset).body.decode()
    assert re.search(r'<section class="vi">\s*<nav class="fm"', html)
    tag = re.search(r'<a [^>]*id="volver"[^>]*>.*?</a>', _fm(html), re.S).group(0)
    assert f'href="/searches/{search.id}"' in tag
    assert 'title="Volver a la página anterior"' in tag
    assert "</svg> Volver</a>" in tag
    assert "data-volver" not in tag
    assert html.count("data-volver") == 1


def test_data_pie_con_pie_fotografo_y_agencia(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    asset = _asset(session, search, 1)
    asset.title = "Un título"
    asset.caption = "Pie de la foto"
    asset.photographer = "Fulano"
    asset.agency = "ap"
    session.flush()

    assert _data_pie(_open(session, user, asset).body.decode()) == (
        "Pie de la foto\nFulano / AP"
    )


def test_data_pie_sin_pie_usa_titulo_y_sin_fotografo_solo_agencia(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    asset = _asset(session, search, 1)
    asset.title = "Solo título"
    asset.caption = None
    asset.photographer = None
    asset.agency = "getty"
    session.flush()

    assert _data_pie(_open(session, user, asset).body.decode()) == "Solo título\nGETTY"


def test_data_pie_sin_pie_ni_titulo_deja_la_linea_vacia(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    asset = _asset(session, search, 1)
    asset.title = None
    asset.caption = None
    asset.photographer = "Ana"
    asset.agency = "afp"
    session.flush()

    assert _data_pie(_open(session, user, asset).body.decode()) == "\nAna / AFP"


def test_data_pie_escapa_comillas_y_menor_que(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    asset = _asset(session, search, 1)
    asset.title = None
    asset.caption = 'Dijo "hola" <b>'
    asset.photographer = None
    asset.agency = "ap"
    session.flush()

    html = _open(session, user, asset).body.decode()
    raw = re.search(r'data-pie="([^"]*)"', html).group(1)
    assert "<b>" not in raw and "&#34;" in raw and "&lt;b&gt;" in raw
    assert unescape(raw) == 'Dijo "hola" <b>\nAP'


def test_descargar_solo_con_preview_y_con_su_nombre(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    with_preview, without_preview = _asset(session, search, 1), _asset(session, search, 2)
    with_preview.preview_path = "fotos/x.jpg"
    with_preview.agency = "reuters"
    with_preview.external_id = "R123"
    session.flush()

    html = _open(session, user, with_preview).body.decode()
    tag = re.search(r'<a [^>]*id="descargar"[^>]*>.*?</a>', _fm(html), re.S).group(0)
    assert 'href="/media/fotos/x.jpg"' in tag
    assert 'download="reuters-R123.jpg"' in tag
    assert "Descargar" in tag

    html = _open(session, user, without_preview).body.decode()
    assert 'id="descargar"' not in html


def test_ver_en_la_agencia_solo_con_detail_url_una_vez_y_en_la_barra(session):
    user = User(username="yo", password_hash="x")
    session.add(user)
    session.flush()
    search = _search(session, user, "una")
    with_link, without_link = _asset(session, search, 1), _asset(session, search, 2)
    with_link.detail_url = "https://example.com/foto"
    session.flush()

    html = _open(session, user, with_link).body.decode()
    assert html.count("Ver en la agencia <svg") == 1
    assert "Ver en la agencia <svg" in _fm(html)
    no_acciones = re.search(r'<div class="no-acciones">.*?</div>', html, re.S).group(0)
    assert "Ver en la agencia" not in no_acciones

    html = _open(session, user, without_link).body.decode()
    assert "Ver en la agencia" not in html


def test_css_rejilla_de_la_foto_vertical_y_ampliada():
    css = (main.BUNDLE_DIR / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    visor = re.search(r"^\.vi-foto \{(.*?)\}", css, re.S | re.M).group(1)
    ampliado = re.search(
        r"^\.ft:has\(img\.full\) \.vi-foto \{(.*?)\}", css, re.S | re.M
    ).group(1)
    assert "grid-template: minmax(0, 1fr) / minmax(0, 1fr)" in visor
    assert "grid-template: none" in ampliado
