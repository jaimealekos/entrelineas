"""Novedades vistas: marcar fotos enteras, bajar cuentas y apagar búsquedas.

Base en memoria y sin red, como el resto de pruebas web de la mesa de luz.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import main, novedades, services
from app.database import Base
from app.models import Asset, Search, SearchGroup, User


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


def _aware(value):
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _group(session, user, name="Grupo"):
    grupo = SearchGroup(user_id=user.id, name=name)
    session.add(grupo)
    session.flush()
    return grupo


def _search(session, user, name="b", *, agency="ap", seen_at=None, group_id=None):
    search = Search(
        name=name,
        agency=agency,
        kind="text",
        query=name,
        user_id=user.id,
        seen_at=seen_at,
        group_id=group_id,
    )
    session.add(search)
    session.flush()
    return search


def _asset(
    session,
    search,
    external_id="foto",
    fecha=None,
    *,
    seen_at=None,
    downloaded_at=None,
):
    moment = fecha or _utc()
    asset = Asset(
        search_id=search.id,
        agency=search.agency,
        external_id=external_id,
        captured_at=moment,
        downloaded_at=downloaded_at or moment,
        seen_at=seen_at,
        file_bytes=1,
    )
    session.add(asset)
    session.flush()
    return asset


def _request(path="/", method="GET", cookie=None):
    headers = [(b"cookie", cookie.encode())] if cookie else []
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": b"",
            "headers": headers,
            "app": main.app,
        }
    )


# --- criterio 1: marca ids y copias, respeta ajenas y seen_at previo --------
def test_marca_ids_y_copias_sin_tocar_ajenas_ni_vistas(session, user):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()

    busca = _search(session, user, "uno")
    copia_busca = _search(session, user, "dos")
    otra_foto_busca = _search(session, user, "tres")
    busca_ajena = _search(session, otro, "ajena")

    foto = _asset(session, busca, "compartida")
    copia = _asset(session, copia_busca, "compartida")
    otra = _asset(session, otra_foto_busca, "distinta")
    ajena = _asset(session, busca_ajena, "compartida")
    previa = _asset(session, busca, "ya-vista", seen_at=_utc(2))
    session.commit()

    novedades.marcar_fotos_vistas(
        session,
        user.id,
        [foto.id, previa.id, ajena.id, 999999],
        {busca.id: _utc(1), copia_busca.id: _utc(1)},
    )
    session.expire_all()

    assert session.get(Asset, foto.id).seen_at is not None
    assert session.get(Asset, copia.id).seen_at is not None
    assert session.get(Asset, otra.id).seen_at is None
    assert session.get(Asset, ajena.id).seen_at is None
    assert _aware(session.get(Asset, previa.id).seen_at) == _utc(2)


def test_lista_vacia_no_hace_nada(session, user):
    search = _search(session, user, "b", seen_at=_utc(1))
    foto = _asset(session, search, "f", _utc(5))
    session.commit()

    novedades.marcar_fotos_vistas(session, user.id, [], {search.id: _utc(1)})
    session.expire_all()

    assert session.get(Asset, foto.id).seen_at is None
    assert _aware(session.get(Search, search.id).seen_at) == _utc(1)


# --- criterio 2: fotos_nuevas y lateral bajan en lo justo -------------------
def test_fotos_nuevas_y_lateral_bajan_en_lo_justo_en_las_dos_busquedas(session, user):
    frontera = _utc(1)
    grupo = _group(session, user)
    busca = _search(session, user, "una", seen_at=frontera, group_id=grupo.id)
    copia_busca = _search(session, user, "dos", seen_at=frontera, group_id=grupo.id)
    foto = _asset(session, busca, "x", downloaded_at=_utc(5))
    _asset(session, busca, "y", downloaded_at=_utc(6))
    _asset(session, copia_busca, "x", downloaded_at=_utc(5))
    session.commit()
    fronteras = {busca.id: frontera, copia_busca.id: frontera}

    assert len(novedades.fotos_nuevas(session, user.id, fronteras)) == 2
    antes = novedades.lateral(session, user.id, fronteras)
    filas_antes = {f.id: f.nuevas for g in antes.grupos for f in g.filas}
    assert filas_antes == {busca.id: 2, copia_busca.id: 1}
    assert antes.nuevas == 2

    novedades.marcar_fotos_vistas(session, user.id, [foto.id], fronteras)
    session.expire_all()

    assert len(novedades.fotos_nuevas(session, user.id, fronteras)) == 1
    despues = novedades.lateral(session, user.id, fronteras)
    filas_despues = {f.id: f.nuevas for g in despues.grupos for f in g.filas}
    assert filas_despues == {busca.id: 1, copia_busca.id: 0}
    assert despues.nuevas == 1


# --- criterio 3: Search.seen_at avanza solo si toca y nunca atrás -----------
def test_search_seen_at_avanza_con_todo_visto_y_no_con_pendientes(session, user):
    completa = _search(session, user, "completa", seen_at=_utc(1))
    p1 = _asset(session, completa, "a", _utc(2), downloaded_at=_utc(2))
    p2 = _asset(session, completa, "b", _utc(3), downloaded_at=_utc(7))
    session.commit()

    novedades.marcar_fotos_vistas(
        session, user.id, [p1.id, p2.id], {completa.id: _utc(1)}
    )
    session.expire_all()
    assert _aware(session.get(Search, completa.id).seen_at) == _utc(7)
    assert services.search_stats(session, session.get(Search, completa.id)).has_new is False

    con_pendiente = _search(session, user, "pendiente", seen_at=_utc(1))
    vista = _asset(session, con_pendiente, "vista", _utc(2), downloaded_at=_utc(2))
    _asset(session, con_pendiente, "pendiente", _utc(3), downloaded_at=_utc(5))
    session.commit()
    novedades.marcar_fotos_vistas(
        session, user.id, [vista.id], {con_pendiente.id: _utc(1)}
    )
    session.expire_all()
    assert _aware(session.get(Search, con_pendiente.id).seen_at) == _utc(1)

    nunca_atras = _search(session, user, "nunca atras", seen_at=_utc(20))
    foto = _asset(session, nunca_atras, "c", _utc(5), downloaded_at=_utc(5))
    session.commit()
    novedades.marcar_fotos_vistas(
        session, user.id, [foto.id], {nunca_atras.id: _utc(1)}
    )
    session.expire_all()
    assert _aware(session.get(Search, nunca_atras.id).seen_at) == _utc(20)

    sin_frontera = _search(session, user, "sin frontera", seen_at=_utc(7))
    suelta = _asset(session, sin_frontera, "d", _utc(9), downloaded_at=_utc(9))
    session.commit()
    novedades.marcar_fotos_vistas(
        session, user.id, [suelta.id], {sin_frontera.id: None}
    )
    session.expire_all()
    assert _aware(session.get(Search, sin_frontera.id).seen_at) == _utc(7)


# --- criterio 4: ruta JSON con cookie e ids vacío ---------------------------
def test_ruta_devuelve_cuentas_con_cookie_y_vacio_no_cambia_nada(session, user):
    grupo = _group(session, user)
    busca = _search(session, user, "principal", seen_at=_utc(20), group_id=grupo.id)
    _asset(session, busca, "uno", _utc(11), downloaded_at=_utc(11))
    _asset(session, busca, "dos", _utc(12), downloaded_at=_utc(12))
    vacia = _search(session, user, "otra", seen_at=_utc(1), group_id=grupo.id)
    ajena = _search(session, user, "sin fotos", seen_at=_utc(1), group_id=grupo.id)
    session.commit()
    cookie = "novedades=" + json.dumps(
        {str(busca.id): _utc(10).isoformat(), str(vacia.id): _utc(10).isoformat()}
    )
    request = _request("/novedades/fotos-vistas", "POST", cookie)

    foto_uno = session.query(Asset).filter_by(search_id=busca.id, external_id="uno").one()
    respuesta = main.novedades_fotos_vistas(
        request, db=session, user=user, ids=[foto_uno.id]
    )
    datos = json.loads(respuesta.body)

    assert datos["nuevas"] == 1
    assert datos["busquedas"][str(busca.id)] == {
        "nuevas": 1,
        "ultima": main._dia_corto(_utc(12)),
    }
    assert datos["busquedas"][str(vacia.id)] == {"nuevas": 0, "ultima": "–"}
    assert datos["busquedas"][str(ajena.id)] == {"nuevas": 0, "ultima": "–"}

    session.expire_all()
    antes_fotos = {
        a.id: _aware(a.seen_at) for a in session.query(Asset).all()
    }
    antes_busquedas = {
        s.id: _aware(s.seen_at) for s in session.query(Search).all()
    }
    respuesta_vacia = main.novedades_fotos_vistas(
        _request("/novedades/fotos-vistas", "POST", cookie),
        db=session,
        user=user,
        ids=[],
    )
    assert json.loads(respuesta_vacia.body) == datos
    session.expire_all()
    assert {a.id: _aware(a.seen_at) for a in session.query(Asset).all()} == antes_fotos
    assert {s.id: _aware(s.seen_at) for s in session.query(Search).all()} == antes_busquedas


# --- criterio 5: GET / no marca y trae los atributos ------------------------
def test_get_no_marca_y_trae_atributos(session, user):
    grupo = _group(session, user)
    search = _search(session, user, "AP", agency="ap", seen_at=_utc(1), group_id=grupo.id)
    foto = _asset(session, search, "nueva", _utc(5), downloaded_at=_utc(5))
    session.commit()

    html = main.novedades_page(
        _request("/"), db=session, user=user
    ).body.decode()

    assert f'data-foto="{foto.id}"' in html
    assert f'data-busqueda="{search.id}"' in html
    # El menú no repite Novedades: se entra por el título del programa.
    assert '<span class="p">Novedades</span>' not in html
    assert html.index('href="/busquedas"') < html.index('href="/archivo"')
    assert 'data-nuevas="1"' in html

    session.expire_all()
    assert session.get(Asset, foto.id).seen_at is None
    assert _aware(session.get(Search, search.id).seen_at) == _utc(1)


# --- criterio 6: consultas fijas con cualquier número de ids ----------------
def _consultas_al_marcar(cuantos: int) -> int:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    u = User(username=f"u{cuantos}", password_hash="x")
    s.add(u)
    s.flush()
    busca = _search(s, u, "una", seen_at=_utc(1))
    copia_busca = _search(s, u, "dos", seen_at=_utc(1))
    ids = []
    for n in range(cuantos):
        ids.append(_asset(s, busca, f"f{n}", downloaded_at=_utc(5)).id)
        _asset(s, copia_busca, f"f{n}", downloaded_at=_utc(5))
    s.commit()

    contador = {"n": 0}

    def contar(conn, cursor, statement, parameters, context, executemany):
        contador["n"] += 1

    event.listen(engine, "before_cursor_execute", contar)
    try:
        novedades.marcar_fotos_vistas(
            s, u.id, ids, {busca.id: _utc(1), copia_busca.id: _utc(1)}
        )
    finally:
        event.remove(engine, "before_cursor_execute", contar)
        s.close()
    return contador["n"]


def test_consultas_no_crecen_con_el_numero_de_ids():
    assert _consultas_al_marcar(1) == _consultas_al_marcar(12)
