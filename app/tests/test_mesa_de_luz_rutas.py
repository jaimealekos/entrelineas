"""Rutas de la «Mesa de luz»: novedades, archivo, búsquedas y redirecciones."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import database, main, storage
from app.database import Base
from app.models import AppSettings, Asset, Search, SearchGroup, User


@pytest.fixture(autouse=True)
def media_temporal(tmp_path, monkeypatch):
    raiz = tmp_path / "media"
    raiz.mkdir()
    monkeypatch.setattr(storage, "get_settings", lambda: SimpleNamespace(media_dir=raiz))
    return raiz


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


def _search(session, user, name="b", *, agency="ap", kind="text", seen_at=None):
    search = Search(
        name=name,
        agency=agency,
        kind=kind,
        query=name,
        user_id=user.id,
        seen_at=seen_at,
    )
    session.add(search)
    session.flush()
    return search


def _asset(session, search, external_id, fecha, **kw):
    asset = Asset(
        search_id=search.id,
        agency=search.agency,
        external_id=external_id,
        captured_at=fecha,
        downloaded_at=fecha,
        file_bytes=1,
        **kw,
    )
    session.add(asset)
    session.flush()
    return asset


def _utc(day=1, hour=12, month=12, year=2026):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _request(path="/", query="", cookie=None):
    headers = [(b"cookie", cookie.encode())] if cookie else []
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": query.encode(),
            "headers": headers,
            "app": main.app,
        }
    )


# --- criterio 6 ------------------------------------------------------------
def test_get_no_cambia_seen_at_y_vistas_apaga_sin_tocar_fotos(session, user):
    visto = _utc(5)
    search = _search(session, user, seen_at=visto)
    foto = _asset(session, search, "f", _utc(10))
    session.commit()

    respuesta = main.novedades_page(_request("/"), db=session, user=user)
    assert respuesta.status_code == 200
    session.refresh(search)
    session.refresh(foto)
    assert _aware(search.seen_at) == visto
    assert foto.seen_at is None
    assert respuesta.context["n_nuevas"] == 1

    hasta = _utc(20)
    otra = _search(session, user, "otra", seen_at=_utc(25))
    session.commit()
    post = main.novedades_vistas(db=session, user=user, hasta=hasta.isoformat())
    assert post.status_code == 303
    assert post.headers["location"] == "/"
    assert "novedades=" in post.headers["set-cookie"].lower()

    session.refresh(search)
    session.refresh(otra)
    assert _aware(search.seen_at) == hasta
    # Un seen_at posterior a hasta no retrocede.
    assert _aware(otra.seen_at) == _utc(25)

    # La foto llegada después de hasta sigue siendo nueva.
    _asset(session, search, "despues", _utc(21))
    session.commit()
    respuesta = main.novedades_page(_request("/"), db=session, user=user)
    assert respuesta.context["n_nuevas"] == 1


def test_vistas_rechaza_hasta_ilegible_o_futuro(session, user):
    for valor in ("no es fecha", (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()):
        with pytest.raises(HTTPException) as exc:
            main.novedades_vistas(db=session, user=user, hasta=valor)
        assert exc.value.status_code == 400


# --- criterio 7 ------------------------------------------------------------
def test_sin_nuevas_pinta_dias_y_con_nuevas_pinta_reportajes(session, user):
    search = _search(session, user, seen_at=_utc(10))
    _asset(session, search, "vieja", _utc(5))
    session.commit()

    sin = main.novedades_page(_request("/"), db=session, user=user)
    assert sin.context["n_nuevas"] == 0
    assert sin.context["reportajes"] == []
    assert len(sin.context["dias"]) == 1

    _asset(session, search, "nueva", _utc(15))
    session.commit()
    con = main.novedades_page(_request("/"), db=session, user=user)
    assert con.context["n_nuevas"] == 1
    assert len(con.context["reportajes"]) == 1
    assert con.context["dias"] == []


def test_agencia_desconocida_se_trata_como_si_no_viniera(session, user):
    ap = _search(session, user, "ap", agency="ap", seen_at=_utc(1))
    reuters = _search(session, user, "reuters", agency="reuters", seen_at=_utc(1))
    _asset(session, ap, "a", _utc(5))
    _asset(session, reuters, "r", _utc(5))
    session.commit()

    rara = main.novedades_page(_request("/"), db=session, user=user, agencia="inventada")
    reuters_resp = main.novedades_page(_request("/"), db=session, user=user, agencia="reuters")

    assert rara.context["agencia"] == ""
    assert rara.context["n_nuevas"] == 2
    assert reuters_resp.context["agencia"] == "reuters"
    assert reuters_resp.context["n_nuevas"] == 1
    assert reuters_resp.context["agencias"] == ["ap", "reuters"]


# --- criterio 8 ------------------------------------------------------------
def test_archivo_abre_el_ultimo_mes_filtra_y_rechaza_mes_malo(session, user):
    ap = _search(session, user, "ap", agency="ap", seen_at=_utc(1))
    reuters = _search(session, user, "reuters", agency="reuters", seen_at=_utc(1))
    _asset(session, ap, "nov", _utc(5, month=11))
    _asset(session, ap, "dic", _utc(5, month=12))
    _asset(session, reuters, "oct", _utc(5, month=10))
    session.commit()

    respuesta = main.archivo(_request("/archivo"), db=session, user=user, mes="", agencia="")
    assert respuesta.context["mes"] == "2026-12"
    assert respuesta.context["meses"][0] == ("2026-12", 1)
    dias = respuesta.context["dias"]
    assert len(dias) == 1
    assert [f.external_id for f in dias[0].fotos] == ["dic"]

    filtrado = main.archivo(
        _request("/archivo"), db=session, user=user, mes="", agencia="reuters"
    )
    assert filtrado.context["agencia"] == "reuters"
    assert filtrado.context["mes"] == "2026-10"
    assert [f.external_id for f in filtrado.context["dias"][0].fotos] == ["oct"]

    desconocida = main.archivo(
        _request("/archivo"), db=session, user=user, mes="", agencia="inventada"
    )
    assert desconocida.context["agencia"] == ""
    assert desconocida.context["mes"] == "2026-12"

    for malo in ("2026-13", "2026-1²", "abc", "2026-1", "0000-01"):
        with pytest.raises(HTTPException) as exc:
            main.archivo(_request("/archivo"), db=session, user=user, mes=malo)
        assert exc.value.status_code == 400


# --- criterio 12 -----------------------------------------------------------
def test_search_view_calcula_meses_con_su_pagina_y_dias(session, user):
    session.add(AppSettings(id=1, photos_per_page=2))
    search = _search(session, user, seen_at=_utc(1, month=1))
    _asset(session, search, "dic20", _utc(20, month=12))
    _asset(session, search, "dic19", _utc(19, month=12))
    _asset(session, search, "nov10", _utc(10, month=11))
    _asset(session, search, "nov05", _utc(5, month=11))
    _asset(session, search, "oct01", _utc(1, month=10))
    session.commit()

    respuesta = main.search_view(
        search.id, _request(f"/searches/{search.id}"), page=1, db=session, user=user
    )

    assert respuesta.status_code == 200
    assert respuesta.context["meses"] == [
        ("2026-12", 2, 1),
        ("2026-11", 2, 2),
        ("2026-10", 1, 3),
    ]
    dias = respuesta.context["dias"]
    assert [(d.dia, [f.external_id for f in d.fotos]) for d in dias] == [
        (date(2026, 12, 20), ["dic20"]),
        (date(2026, 12, 19), ["dic19"]),
    ]


def test_group_view_anade_dias(session, user):
    grupo = SearchGroup(user_id=user.id, name="G", position=0)
    session.add(grupo)
    session.flush()
    search = _search(session, user, seen_at=_utc(1))
    search.group_id = grupo.id
    _asset(session, search, "uno", _utc(10))
    _asset(session, search, "dos", _utc(9))
    session.commit()

    respuesta = main.group_view(
        grupo.id, _request(f"/groups/{grupo.id}"), page=1, db=session, user=user
    )

    assert respuesta.status_code == 200
    dias = respuesta.context["dias"]
    assert [d.dia for d in dias] == [date(2026, 12, 10), date(2026, 12, 9)]
    assert "lateral" in respuesta.context


# --- rutas y redirecciones --------------------------------------------------
def test_raiz_redirige_order_y_edit_a_busquedas(session, user):
    r_order = main.novedades_page(_request("/", "order=1"), db=session, user=user, order="1")
    assert r_order.status_code == 303
    assert r_order.headers["location"] == "/busquedas?order=1"

    r_edit = main.novedades_page(_request("/", "edit=7"), db=session, user=user, edit="7")
    assert r_edit.status_code == 303
    assert r_edit.headers["location"] == "/busquedas?edit=7"


def test_busquedas_pinta_el_panel_y_dashboard_apunta_ahi(session, user):
    search = _search(session, user)
    session.commit()

    respuesta = main.dashboard(_request("/busquedas"), db=session, user=user)
    html = respuesta.body.decode()

    assert respuesta.status_code == 200
    assert search.name in html
    assert 'id="panel"' in html
    assert f'href="/busquedas?edit={search.id}#b-{search.id}"' in html
    assert "/busquedas?order=1" not in html
    assert "href=\"/?order" not in html


def test_acciones_de_busqueda_y_grupo_redirigen_a_busquedas(
    session, user, monkeypatch
):
    monkeypatch.setattr(main.scheduler, "run_now", lambda *a, **k: None)
    monkeypatch.setattr(main.scheduler, "backfill_now", lambda *a, **k: None)

    creada = main.create_search(
        db=session,
        user=user,
        name="nueva",
        agency="ap",
        kind="text",
        query="q",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="",
        retention_mb="",
        enabled="on",
    )
    assert creada.status_code == 303
    search = session.query(Search).filter_by(name="nueva").one()
    assert creada.headers["location"] == f"/busquedas?nueva={search.id}"

    guardada = main.update_search(
        search.id,
        db=session,
        user=user,
        name="editada",
        agency="ap",
        kind="text",
        query="q",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="",
        retention_mb="",
        enabled="on",
        group_id="",
    )
    assert guardada.headers["location"] == "/busquedas"

    pausada = main.toggle_search(search.id, db=session, user=user)
    assert pausada.headers["location"] == "/busquedas"

    borrada = main.delete_search(search.id, db=session, user=user)
    assert borrada.headers["location"] == "/busquedas"

    grupo = main.add_group(db=session, user=user, name="G")
    g = session.query(SearchGroup).filter_by(name="G").one()
    assert grupo.headers["location"] == f"/busquedas?grupo={g.id}"
    renombrado = main.rename_group(g.id, db=session, user=user, name="H")
    assert renombrado.headers["location"] == "/busquedas"
    borrado_grupo = main.remove_group(g.id, db=session, user=user)
    assert borrado_grupo.headers["location"] == "/busquedas"


def test_no_existe_o_no_es_tuya_sigue_yendo_a_raiz(session, user):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    ajeno = _search(session, otro, "ajena")
    session.commit()

    assert main.toggle_search(ajeno.id, db=session, user=user).headers["location"] == "/"
    assert main.delete_search(ajeno.id, db=session, user=user).headers["location"] == "/"


def test_run_con_volver_busqueda_vuelve_a_la_busqueda(session, user, monkeypatch):
    llamadas = []
    monkeypatch.setattr(main.scheduler, "run_now", lambda sid: llamadas.append(sid))
    search = _search(session, user)
    session.commit()

    con = main.run_search_now(search.id, db=session, user=user, volver="busqueda")
    assert con.headers["location"] == f"/searches/{search.id}"
    sin = main.run_search_now(search.id, db=session, user=user)
    assert sin.headers["location"] == "/busquedas"
    assert llamadas == [search.id, search.id]


def test_filtros_de_fecha():
    filtros = main.templates.env.filters
    assert filtros["mes_largo"]("2026-12") == "diciembre de 2026"
    assert filtros["mes_corto"]("2026-12") == "dic"
    actual = datetime.now(timezone.utc).year
    assert filtros["dia_corto"](date(actual, 12, 21)) == "21 dic"
    assert filtros["dia_corto"](date(actual - 1, 1, 3)) == f"3 ene {actual - 1}"
    assert filtros["fecha_larga"](date(2026, 12, 21)) == "lunes 21 de diciembre de 2026"


# --- criterio 13 -----------------------------------------------------------
def test_migracion_anade_width_y_height_sin_perder_filas():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE assets ("
                "id INTEGER PRIMARY KEY, agency TEXT, detail_url TEXT)"
            )
        )
        conn.execute(
            text("INSERT INTO assets (id, agency, detail_url) VALUES (1, 'ap', NULL)")
        )
    Session = sessionmaker(bind=engine)
    s = Session()
    try:
        database._migrate_assets(s)
        s.commit()
        cols = {row[1] for row in s.execute(text("PRAGMA table_info(assets)"))}
        assert {"seen_at", "width", "height", "detail_url"} <= cols
        fila = s.execute(text("SELECT id, width, height FROM assets")).one()
        assert tuple(fila) == (1, None, None)
    finally:
        s.close()
