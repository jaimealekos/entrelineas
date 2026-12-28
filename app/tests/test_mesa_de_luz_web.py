"""Interfaz «Mesa de luz»: plantillas, macros, lateral y ficha de foto.

Se llama a las rutas con una base en memoria y sin servidor web. Lo que se
vigila aquí es el HTML que sale: recursos locales, lateral, novedades, meses,
escape de texto y la ficha.
"""

from __future__ import annotations

import re
from pathlib import Path
from datetime import datetime, timezone

import pytest
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.config import BUNDLE_DIR
from app.database import Base
from app.models import GRUPO_POR_DEFECTO, AppSettings, Asset, RunLog, Search, SearchGroup, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


@pytest.fixture()
def user(session):
    u = User(username="yo", password_hash="x")
    session.add(u)
    session.flush()
    return u


def _utc(day=1, month=12, year=2026, hour=12):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def _search(
    session,
    user,
    name="b",
    *,
    agency="ap",
    kind="text",
    seen_at=None,
    enabled=True,
    last_error=None,
    group_id=None,
    position=0,
):
    search = Search(
        name=name,
        agency=agency,
        kind=kind,
        query=name,
        user_id=user.id,
        seen_at=seen_at,
        enabled=enabled,
        last_error=last_error,
        group_id=group_id,
        position=position,
    )
    session.add(search)
    session.flush()
    return search


def _group(session, user, name="Grupo", position=0):
    group = SearchGroup(user_id=user.id, name=name, position=position)
    session.add(group)
    session.flush()
    return group


def _asset(
    session,
    search,
    external_id="foto",
    fecha=None,
    *,
    title="Titular",
    caption="Pie de foto",
    photographer="Ana",
    thumbnail_path="thumb.jpg",
    preview_path="preview.jpg",
    width=640,
    height=426,
    seen_at=None,
    downloaded_at=None,
    **kw,
):
    moment = fecha or _utc()
    asset = Asset(
        search_id=search.id,
        agency=search.agency,
        external_id=external_id,
        title=title,
        caption=caption,
        photographer=photographer,
        thumbnail_path=thumbnail_path,
        preview_path=preview_path,
        width=width,
        height=height,
        captured_at=moment,
        downloaded_at=downloaded_at or moment,
        seen_at=seen_at,
        file_bytes=2048,
        **kw,
    )
    session.add(asset)
    session.flush()
    return asset


def _request(path="/", method="GET"):
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": b"",
            "headers": [],
            "app": main.app,
        }
    )


def _html(response) -> str:
    return response.body.decode()


def _tags_with(text: str, needle: str) -> list[str]:
    return [tag for tag in re.findall(r"<[a-z]+\b[^>]*>", text, re.I) if needle in tag]


# --- criterio 1: nada se pide a otro servidor ------------------------------
def test_plantillas_y_css_no_piden_recursos_externos():
    templates = sorted((BUNDLE_DIR / "app" / "templates").glob("*.html"))
    assert templates
    for path in templates:
        text = path.read_text(encoding="utf-8")
        assert not re.search(
            r"<(?:link|script|img|source|iframe|video|audio)\b[^>]*\b(?:href|src)\s*=\s*[\"']https?://",
            text,
            re.I,
        ), path.name
        assert not re.search(r"url\(\s*[\"']?https?://", text, re.I), path.name
        assert "@import" not in text, path.name

    css = (BUNDLE_DIR / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    assert not re.search(r"(?:https?:)?//", css)
    assert "@import" not in css
    assert "fonts.googleapis" not in css
    assert "@font-face" in css
    assert re.search(r"font-display\s*:\s*swap", css)
    fuentes = re.findall(r"/static/(fuentes/[\w.-]+)", css)
    assert "fuentes/geist-latin.woff2" in fuentes
    for fuente in fuentes:
        assert (BUNDLE_DIR / "app" / "static" / fuente).is_file(), fuente
    compact = re.sub(r"\s+", "", css)
    for variable in (
        "--f:#202224",
        "--t:#eceae5",
        "--g:#9a9d9f",
        "--l:#383b3e",
        "--p:#191b1c",
        "--n:#ff3d33",
        "--a:#a3bac9",
    ):
        assert variable in compact

    base = (BUNDLE_DIR / "app" / "templates" / "base.html").read_text(encoding="utf-8")
    assert "icono_peq.svg" in base and 'image/svg+xml' in base
    assert "icono.png" in base


# --- criterio 2: lateral con usuario, no en login; aria-current ------------
def test_lateral_sale_en_todas_las_paginas_con_usuario_y_no_en_login(session, user):
    group = _group(session, user, "Deportes")
    search = _search(session, user, "Manu", group_id=group.id, seen_at=_utc(1))
    asset = _asset(session, search, "uno", _utc(10))
    session.commit()

    pages = [
        (main.novedades_page(_request("/"), db=session, user=user), '/'),
        (main.archivo(_request("/archivo"), db=session, user=user), "/archivo"),
        (main.dashboard(_request("/busquedas"), db=session, user=user), "/busquedas"),
        (main.search_view(search.id, _request(f"/searches/{search.id}"), db=session, user=user), f"/searches/{search.id}"),
        (main.group_view(group.id, _request(f"/groups/{group.id}"), db=session, user=user), f"/groups/{group.id}"),
        (main.asset_detail(asset.id, _request(f"/asset/{asset.id}"), db=session, user=user), f"/searches/{search.id}"),
        (main.settings_page(_request("/settings"), db=session, user=user), "/settings"),
        (main.about(_request("/acerca"), user=user), "/acerca"),
        (main.activity(_request("/activity"), db=session, user=user), None),
    ]
    for response, current in pages:
        html = _html(response)
        assert 'class="sb"' in html
        assert 'href="/busquedas?alta=1"' in html
        assert ('action="/logout"' in html) == (current == "/settings")
        assert 'aria-expanded="false"' in html
        if current is not None:
            tags = _tags_with(html, 'aria-current="page"')
            assert tags, "la página actual debe llevar aria-current=page"
            assert any(f'href="{current}"' in tag for tag in tags), (current, tags)
            if current != "/":  # en la portada la marca va en el título del programa, sin resaltar
                assert any("on" in re.search(r'class="([^"]*)"', tag).group(1).split() for tag in tags if re.search(r'class="([^"]*)"', tag))

    login = _html(main.login_form(_request("/login"), db=session))
    assert 'class="sb"' not in login
    assert 'aria-current="page"' not in login
    assert 'name="username"' in login and 'name="password"' in login


def test_lateral_pinta_grupos_contadores_estado_y_pausa(session, user):
    group = _group(session, user, "Deportes")
    activa = _search(session, user, "Activa", group_id=group.id, seen_at=_utc(1))
    _asset(session, activa, "nueva", _utc(5), downloaded_at=_utc(11))
    corriendo = _search(session, user, "Corriendo", group_id=group.id, position=1)
    session.add(
        RunLog(
            search_id=corriendo.id,
            started_at=datetime.now(timezone.utc),
            status="running",
            finished_at=None,
        )
    )
    con_error = _search(
        session, user, "Con error", group_id=group.id, position=2, last_error="fallo de red"
    )
    pausada = _search(
        session, user, "Pausada", group_id=group.id, position=3, enabled=False
    )
    vieja = _search(session, user, "Vieja", group_id=group.id, position=4, seen_at=_utc(20))
    _asset(session, vieja, "antigua", _utc(2), downloaded_at=_utc(2))
    session.commit()

    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))
    assert f'href="/groups/{group.id}"' in html
    assert "Deportes" in html
    assert f'href="/searches/{activa.id}"' in html
    assert 'class="q">1<' in html
    assert 'class="working"' in html
    assert 'title="fallo de red"' in html and 'class="err-ico"' in html
    pausada_tags = [
        tag
        for tag in re.findall(r"<a\b[^>]*>", html)
        if f'href="/searches/{pausada.id}"' in tag
    ]
    assert pausada_tags and "pausada" in pausada_tags[0]
    # Última foto: día corto; sin fotos: «–».
    assert f"<small>{main._dia_corto(_utc(2))}</small>" in html
    assert "<small>–</small>" in html


# --- criterio 3: novedades con y sin nuevas; el botón manda hasta -----------
def test_novedades_con_nuevas_pinta_reportajes_chips_y_boton(session, user):
    ap = _search(session, user, "APTOPIX", agency="ap", seen_at=_utc(1))
    reuters = _search(session, user, "Reuters", agency="reuters", seen_at=_utc(1))
    for n in range(7):
        _asset(
            session,
            ap,
            f"mismo-{n}",
            _utc(10),
            title="Mismo titular para el reportaje",
            downloaded_at=_utc(11),
        )
    _asset(
        session,
        reuters,
        "solo",
        _utc(12),
        title="Titular distinto",
        thumbnail_path=None,
        width=None,
        height=None,
        downloaded_at=_utc(13),
    )
    session.commit()

    response = main.novedades_page(_request("/"), db=session, user=user)
    html = _html(response)
    assert response.context["n_nuevas"] == 8
    assert "<h1>Novedades</h1>" in html
    assert "<b>8 fotos</b> desde la última visita" in html

    # Chips de agencia, solo con más de una.
    assert "Todas" in html
    assert 'href="/?agencia=ap"' in html
    assert 'href="/?agencia=reuters"' in html

    # Cabecera de reportaje: nombre enlazado, titular, agencia, fecha y número.
    assert f'<a href="/searches/{ap.id}">APTOPIX</a>' in html
    assert "Mismo titular para el reportaje" in html
    assert f"AP {main._dia_corto(_utc(10))} / 7" in html
    assert f"REUTERS {main._dia_corto(_utc(12))} / 1" in html
    # Alto 230 con más de 6 fotos y 260 si no.
    assert "--alto:230" in html
    assert "--alto:260" in html
    # Sin marco rojo en novedades.
    assert "v-hoy" in html

    # Macro filas: imagen redimensionada, carga diferida, pie y relleno final.
    assert re.search(r'src="/mini/\d+/640"', html)
    assert 'loading="lazy"' in html and 'decoding="async"' in html
    assert "flex:99 1 0" in html
    assert "<i><b>APTOPIX</b> Mismo titular para el reportaje</i>" in html
    assert "sin imagen" in html
    assert "aspect-ratio:1.5" in html

    # Formulario que manda el hasta exacto de la consulta.
    form = re.search(
        r'<form[^>]*action="/novedades/vistas"[^>]*>.*?</form>', html, re.S
    )
    assert form, "falta el botón de marcar todo como visto"
    assert 'method="post"' in form.group(0)
    assert 'name="hasta"' in form.group(0)
    assert f'value="{response.context["hasta"]}"' in form.group(0)
    assert "Marcar todo como visto" in form.group(0)


def test_novedades_sin_nuevas_ensenia_lo_ultimo_por_dias(session, user):
    search = _search(session, user, "AP", agency="ap", seen_at=_utc(20))
    _asset(session, search, "vieja", _utc(10), title="Vieja", downloaded_at=_utc(10))
    session.commit()

    response = main.novedades_page(_request("/"), db=session, user=user)
    html = _html(response)
    assert response.context["n_nuevas"] == 0
    assert "Marcar todo como visto" not in html
    assert "Sin novedades desde la última visita" in html
    assert "Lo último" in html
    assert "jueves 10 de diciembre de 2026" in html
    assert "--alto:220" in html
    assert ">Todas<" not in html  # con una sola agencia no hay chips
    assert 'class="im nv"' not in html


# --- criterio 4: enlaces de meses ------------------------------------------
def test_archivo_conserva_agencia_en_los_meses_y_marca_el_actual(session, user):
    ap = _search(session, user, "AP", agency="ap", seen_at=_utc(1))
    reuters = _search(session, user, "Reuters", agency="reuters", seen_at=_utc(1))
    _asset(session, ap, "dic", _utc(5, 12))
    _asset(session, ap, "nov", _utc(5, 11))
    _asset(session, reuters, "oct", _utc(5, 10))
    session.commit()

    html = _html(
        main.archivo(_request("/archivo"), db=session, user=user, mes="2026-12", agencia="ap")
    )
    assert 'href="/archivo?mes=2026-11&amp;agencia=ap"' in html or 'href="/archivo?mes=2026-11&agencia=ap"' in html
    assert 'href="/archivo?mes=2026-12&agencia=ap"' in html or 'href="/archivo?mes=2026-12&amp;agencia=ap"' in html
    tags = _tags_with(html, 'href="/archivo?mes=2026-12&agencia=ap"') or _tags_with(
        html, 'href="/archivo?mes=2026-12&amp;agencia=ap"'
    )
    assert any('class="on"' in tag for tag in tags)
    assert 'id="m-2026-12"' not in html  # el ancla es de la búsqueda
    # Barra proporcional: el mes con más fotos al 100 %.
    assert "--h:100.0%" in html or "--h:100%" in html
    # Año como rótulo al cambiar.
    assert ">2026<" in html


def test_meses_de_una_busqueda_apuntan_a_su_pagina_y_ancla(session, user):
    session.add(AppSettings(id=1, photos_per_page=2))
    search = _search(session, user, "Manu", seen_at=_utc(1, 1))
    _asset(session, search, "dic20", _utc(20, 12))
    _asset(session, search, "dic19", _utc(19, 12))
    _asset(session, search, "nov10", _utc(10, 11))
    _asset(session, search, "nov05", _utc(5, 11))
    session.commit()

    page1 = _html(
        main.search_view(search.id, _request(f"/searches/{search.id}"), page=1, db=session, user=user)
    )
    page2 = _html(
        main.search_view(search.id, _request(f"/searches/{search.id}"), page=2, db=session, user=user)
    )
    assert f'href="/searches/{search.id}?page=2#m-2026-11"' in page1
    assert f'href="/searches/{search.id}?page=1#m-2026-12"' in page1
    assert 'id="m-2026-12"' in page1
    assert 'id="m-2026-11"' not in page1
    assert 'id="m-2026-11"' in page2
    assert "--alto:220" in page1


# --- criterio 7: el texto del usuario sale escapado ------------------------
def test_titular_con_script_sale_escapado(session, user):
    search = _search(
        session,
        user,
        "<script>alert(1)</script>",
        seen_at=_utc(1),
    )
    asset = _asset(
        session,
        search,
        "xss",
        _utc(10),
        title="<script>alert(2)</script> titular",
        caption="<script>alert(3)</script> pie",
        downloaded_at=_utc(11),
    )
    session.commit()

    novedades = _html(main.novedades_page(_request("/"), db=session, user=user))
    ficha = _html(
        main.asset_detail(asset.id, _request(f"/asset/{asset.id}"), db=session, user=user)
    )
    for html in (novedades, ficha):
        assert "<script>alert(1)</script>" not in html
        assert "<script>alert(2)</script>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
        assert "&lt;script&gt;alert(2)&lt;/script&gt;" in html
    assert "&lt;script&gt;alert(3)&lt;/script&gt;" in ficha


# --- piezas de la ficha y comportamiento -----------------------------------
def test_ficha_conserva_rel_sin_ver_tira_y_escapado(session, user):
    search = _search(session, user, "Manu", seen_at=_utc(3))
    old = _asset(session, search, "vieja", _utc(1), title="Vieja")
    new = _asset(session, search, "nueva", _utc(5), title="Nueva", thumbnail_path=None)
    session.commit()

    html = _html(main.asset_detail(new.id, _request(f"/asset/{new.id}"), db=session, user=user))
    assert 'class="sin-ver"' in html
    assert 'rel="next"' in html and f'href="/asset/{old.id}"' in html
    assert '<nav class="tira"' in html
    assert 'class="nueva"' in html or 'class="actual"' in html
    assert 'id="tira"' in html and f'data-search="{search.id}"' in html
    assert "/mini/" in html and "/240" in html
    details = re.search(r'<details class="raw">.*?</details>', html, re.S)
    assert details and "Más datos" in details.group(0)
    assert "Crédito" in details.group(0) and "ID de la agencia" in details.group(0)


def test_lateral_banda_del_grupo_suma_nuevas_y_oculta_sin_grupo_vacio(session, user):
    group = _group(session, user, "Deportes")
    _group(session, user, "Vacío")
    sin_grupo = _group(session, user, GRUPO_POR_DEFECTO)
    for n in range(2):
        search = _search(session, user, f"S{n}", group_id=group.id, seen_at=_utc(1))
        _asset(session, search, f"nueva{n}", _utc(5), downloaded_at=_utc(11))
    session.commit()

    def bandas():
        html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))
        return re.findall(r"<summary.*?</summary>", html, re.S)

    deportes, vacio = bandas()
    assert f'href="/groups/{group.id}"' in deportes
    assert 'class="q">2<' in deportes and ">2</small>" in deportes
    assert "Vacío" in vacio and 'class="q"' not in vacio and ">0</small>" in vacio

    _search(session, user, "Suelta", group_id=sin_grupo.id)
    session.commit()
    assert any(GRUPO_POR_DEFECTO in banda for banda in bandas())


def test_app_js_usa_busquedas_teclado_y_lateral():
    js = (BUNDLE_DIR / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'window.location.pathname === "/busquedas"' in js
    assert 'window.location.pathname === "/"' not in js
    assert 'a[rel="' in js
    assert "Escape" in js
    assert "input, select, textarea" in js
    assert 'sessionStorage' in js and '"lateral"' in js


def test_el_total_de_la_busqueda_es_el_suyo_y_no_el_del_lateral(session, user):
    """La base pintaba el lateral con una variable `total` que pisaba la de la página."""
    grupo = _group(session, user)
    una = _search(session, user, "una", group_id=grupo.id)
    otra = _search(session, user, "otra", group_id=grupo.id)
    for i in range(2):
        _asset(session, una, f"u{i}", _utc(5))
    session.add(AppSettings(id=1, photos_per_page=2))
    for i in range(5):
        _asset(session, otra, f"o{i}", _utc(5))
    session.commit()

    texto = _html(main.search_view(una.id, _request(f"/searches/{una.id}"), db=session, user=user))

    assert "2 fotos" in texto
    assert "Página 1 de" not in texto  # caben en una página
    assert "Rellenar histórico" in texto


def test_acerca_de_muestra_la_version_del_programa(session, user):
    from app import SINOPSIS_PROGRAMA, __version__

    html = _html(main.about(_request("/acerca"), user=user))
    assert f"entrelíneas {__version__}" in html
    assert SINOPSIS_PROGRAMA not in html  # solo en el README
    assert "Jaime Alekos Miralles" in html and "Idea, diseño y dirección" in html
    assert html.index('href="/settings"') < html.index('href="/acerca"')


def test_un_titular_largo_no_parte_la_fecha_ni_corta_el_recuento():
    css = (Path(__file__).parent.parent / "app/static/styles.css").read_text(encoding="utf-8")
    assert ".rp b, .rp span:last-child { flex: none; max-width: 100%; }" in css
