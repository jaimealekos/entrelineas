"""Página única de gestión de búsquedas y grupos (`/busquedas`)."""

from __future__ import annotations

import re
from datetime import datetime, timezone

import pytest
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main, services
from app.database import Base
from app.models import GRUPO_POR_DEFECTO, Search, SearchGroup, User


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


@pytest.fixture()
def sin_busqueda(monkeypatch):
    lanzadas = []
    monkeypatch.setattr(main.scheduler, "run_now", lanzadas.append)
    return lanzadas


def _request(path="/busquedas", query=""):
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": query.encode(),
            "headers": [],
            "app": main.app,
        }
    )


def _html(response) -> str:
    return response.body.decode()


def _search(session, user, name="b", *, group_id=None, position=0, kind="text", agency="ap"):
    search = Search(
        name=name,
        agency=agency,
        kind=kind,
        query=name,
        user_id=user.id,
        group_id=group_id,
        position=position,
        seen_at=datetime.now(timezone.utc),
    )
    session.add(search)
    session.flush()
    return search


def _form(**kw):
    datos = dict(
        name="",
        agency="ap",
        kind="text",
        query="q",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="3",
        retention_mb="",
        enabled="on",
    )
    datos.update(kw)
    return datos


def _alta(db, user, **kw):
    opciones = dict(
        name="",
        agency="ap",
        kind="text",
        query="q",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="3",
        retention_mb="",
        enabled="on",
        group_id="",
    )
    opciones.update(kw)
    return main.create_search(db=db, user=user, **opciones)


# --- criterio 1 ------------------------------------------------------------
def test_alta_con_grupo_nace_al_final_y_redirige_a_nueva(session, user, sin_busqueda):
    grupo = services.create_group(session, user.id, "MADRID")
    _search(session, user, "previa", group_id=grupo.id, position=0)
    session.commit()

    respuesta = _alta(session, user, query="nueva", group_id=str(grupo.id))
    creada = session.query(Search).filter_by(query="nueva").one()

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == f"/busquedas?nueva={creada.id}"
    assert creada.group_id == grupo.id
    assert creada.position == 1


def test_alta_con_grupo_ajeno_inexistente_o_no_numerico_cae_en_sin_grupo(
    session, user, sin_busqueda
):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    ajeno = SearchGroup(user_id=otro.id, name="Ajeno", position=0)
    session.add(ajeno)
    session.commit()
    defecto = services.grupo_por_defecto(session, user.id).id

    for i, valor in enumerate((str(ajeno.id), "999999", "no-numero")):
        respuesta = _alta(session, user, name=f"mala-{i}", query=f"mala-{i}", group_id=valor)
        creada = session.query(Search).filter_by(name=f"mala-{i}").one()
        assert respuesta.headers["location"] == f"/busquedas?nueva={creada.id}"
        assert creada.group_id == defecto


# --- criterio 2 ------------------------------------------------------------
def test_dos_y_tres_altas_seguidas_en_grupo_vacio_ocupan_puestos_correlativos(session, user):
    grupo = services.create_group(session, user.id, "Vacío")

    primera = services.create_search(session, _form(group_id=str(grupo.id)), user.id)
    segunda = services.create_search(session, _form(group_id=int(grupo.id)), user.id)
    assert [primera.position, segunda.position] == [0, 1]

    tercera = services.create_search(session, _form(group_id=grupo.id), user.id)
    assert tercera.position == 2
    assert [
        s.position
        for s in session.query(Search)
        .filter_by(group_id=grupo.id)
        .order_by(Search.position, Search.id)
    ] == [0, 1, 2]


def test_grupos_nuevos_tambien_ocupan_puestos_correlativos(session, user):
    primero = services.create_group(session, user.id, "Uno")
    segundo = services.create_group(session, user.id, "Dos")
    assert [primero.position, segundo.position] == [0, 1]


def test_borrar_grupo_muda_al_final_aunque_sin_grupo_tenga_maximo_cero(session, user):
    defecto = services.grupo_por_defecto(session, user.id)
    _search(session, user, "ya-está", group_id=defecto.id, position=0)
    grupo = services.create_group(session, user.id, "Efímero")
    viajera = _search(session, user, "viajera", group_id=grupo.id, position=0)
    session.commit()

    services.delete_group(session, grupo)

    assert viajera.group_id == defecto.id
    assert viajera.position == 1


# --- criterio 3 ------------------------------------------------------------
def test_editar_cambiando_de_grupo_la_mueve_al_final_y_sin_cambiarlo_conserva_puesto(
    session, user
):
    viejo = services.create_group(session, user.id, "Viejo")
    nuevo = services.create_group(session, user.id, "Nuevo")
    a = _search(session, user, "a", group_id=viejo.id, position=0)
    b = _search(session, user, "b", group_id=viejo.id, position=1)
    _search(session, user, "c", group_id=nuevo.id, position=0)
    session.commit()

    respuesta = main.update_search(
        a.id,
        db=session,
        user=user,
        name="a",
        agency="ap",
        kind="text",
        query="a",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="3",
        retention_mb="",
        enabled="on",
        group_id=str(nuevo.id),
    )
    session.refresh(a)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/busquedas"
    assert a.group_id == nuevo.id
    assert a.position == 1

    main.update_search(
        b.id,
        db=session,
        user=user,
        name="b-editada",
        agency="ap",
        kind="text",
        query="b",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="3",
        retention_mb="",
        enabled="on",
        group_id=str(viejo.id),
    )
    session.refresh(b)
    assert b.group_id == viejo.id
    assert b.position == 1
    assert b.name == "b-editada"


# --- criterio 4 ------------------------------------------------------------
def test_searches_new_redirige_a_la_pagina_de_alta(session, user):
    respuesta = main.new_search_form(_request("/searches/new"), user=user)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/busquedas?alta=1"


def test_busquedas_ignora_ids_ajenos_o_mal_formados_y_order(session, user):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    grupo_ajeno = SearchGroup(user_id=otro.id, name="Ajeno", position=0)
    session.add(grupo_ajeno)
    session.flush()
    ajena = Search(
        name="ajena",
        agency="ap",
        kind="text",
        query="ajena",
        user_id=otro.id,
        group_id=grupo_ajeno.id,
        position=0,
    )
    session.add(ajena)
    grupo_propio = SearchGroup(user_id=user.id, name="Propio", position=0)
    session.add(grupo_propio)
    session.flush()
    propia = Search(
        name="propia",
        agency="ap",
        kind="text",
        query="propia",
        user_id=user.id,
        group_id=grupo_propio.id,
        position=0,
    )
    session.add(propia)
    session.commit()

    respuesta = main.dashboard(
        _request("/busquedas"),
        db=session,
        user=user,
        edit=str(ajena.id),
        nueva=str(ajena.id),
        grupo=str(grupo_ajeno.id),
        order="1",
    )
    html = _html(respuesta)

    assert respuesta.status_code == 200
    assert respuesta.context["edit_id"] is None
    assert respuesta.context["nueva"] is None
    assert respuesta.context["grupo_nuevo"] is None
    assert "bq-nueva" not in html
    assert " autofocus" not in html
    assert re.search(rf'<div class="bq-editar" id="editar-{propia.id}"[^>]*\bhidden\b', html)

    for mala in ("x", "no-numero", ""):
        otra = main.dashboard(
            _request("/busquedas"),
            db=session,
            user=user,
            edit=mala,
            nueva=mala,
            grupo=mala,
        )
        assert otra.status_code == 200


# --- criterio 5 ------------------------------------------------------------
def test_pagina_trae_alta_asas_papeleras_edicion_oculta_y_grupo_nuevo(session, user):
    grupo = services.create_group(session, user.id, "MADRID")
    search = _search(session, user, "Ana", group_id=grupo.id, position=0)
    session.commit()

    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))

    assert '<form method="post" action="/searches" class="bq-alta">' in html
    assert "Fotógrafo o texto" in html
    assert ">Añadir</button>" in html
    assert 'name="retention_mode" value="time"' in html
    assert 'name="retention_months" value="3"' in html
    assert 'name="enabled" value="on"' in html
    assert html.count('class="bq-asa"') == 2
    assert html.count('<button type="button" class="bq-asa"') == 2
    assert f'action="/groups/{grupo.id}/delete"' in html
    assert f'action="/searches/{search.id}/delete"' in html
    assert re.search(rf'<div class="bq-editar" id="editar-{search.id}"[^>]*\bhidden\b', html)
    assert 'id="gestion-estado"' in html and 'role="status"' in html
    assert '<form method="post" action="/groups" class="bq-grupo-nuevo">' in html
    assert "Crear grupo" in html


def test_con_nueva_anuncia_preselecciona_y_enfoca_el_alta(session, user):
    grupo = services.create_group(session, user.id, "MADRID")
    search = _search(
        session, user, "Ana", group_id=grupo.id, position=0, kind="photographer", agency="reuters"
    )
    session.commit()

    respuesta = main.dashboard(
        _request("/busquedas"), db=session, user=user, nueva=str(search.id)
    )
    html = _html(respuesta)

    assert respuesta.context["nueva"] is search
    assert respuesta.context["foco_alta"] is True
    assert respuesta.context["grupo_alta"] == grupo.id
    assert "Añadida «Ana» a MADRID" in html
    assert re.search(r'<input type="text" name="query"[^>]*\bautofocus\b', html)
    assert '<option value="photographer" selected>' in html
    assert '<option value="reuters" selected>' in html
    assert f'<option value="{grupo.id}" selected>{grupo.titulo}</option>' in html


def test_con_grupo_preselecciona_ese_grupo_y_enfoca_su_titulo(session, user):
    primero = services.create_group(session, user.id, "Uno")
    segundo = services.create_group(session, user.id, "Dos")
    session.commit()

    respuesta = main.dashboard(
        _request("/busquedas"), db=session, user=user, grupo=str(segundo.id)
    )
    html = _html(respuesta)

    assert respuesta.context["grupo_nuevo"] == segundo.id
    assert respuesta.context["grupo_alta"] == segundo.id
    assert respuesta.context["foco_alta"] is False
    assert f'<option value="{segundo.id}" selected>' in html
    assert f'<option value="{primero.id}"' in html and "selected" not in html.split(
        f'<option value="{primero.id}"'
    )[1].split(">")[0]
    assert re.search(
        rf'<input[^>]*class="bq-titulo"[^>]*value="Dos"[^>]*autofocus', html
    ) or re.search(
        rf'<input[^>]*class="bq-titulo"[^>]*autofocus[^>]*value="Dos"', html
    )


def test_sin_grupos_el_desplegable_lleva_sin_grupo(session, user):
    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))
    assert '<option value="">Sin grupo</option>' in html


# --- criterio 6 ------------------------------------------------------------
def test_nombre_con_comillas_y_angulo_sale_escapado_tambien_en_data_confirma(session, user):
    nombre = "A'b\"c<d"
    grupo = SearchGroup(user_id=user.id, name="G'\"<x", position=0)
    session.add(grupo)
    session.flush()
    _search(session, user, nombre, group_id=grupo.id, position=0)
    session.commit()

    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))

    escapado = "A&#39;b&#34;c&lt;d"
    assert nombre not in html
    assert escapado in html
    assert f'data-confirma="¿Borrar la búsqueda «{escapado}»? No se puede deshacer."' in html

    grupo_escapado = "G&#39;&#34;&lt;x"
    assert f'data-confirma="¿Quitar el grupo «{grupo_escapado}»? Sus búsquedas pasan a «Sin grupo»."' in html


# --- criterio 7 ------------------------------------------------------------
def test_sin_grupo_vacio_no_se_pinta_y_con_busquedas_si_y_sin_papelera(session, user):
    defecto = services.grupo_por_defecto(session, user.id)
    otro = services.create_group(session, user.id, "Otro")
    session.commit()

    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))
    assert f'<section class="bq-grupo" data-id="{defecto.id}"' not in html
    assert f'<section class="bq-grupo" data-id="{otro.id}"' in html
    assert "Grupo vacío. Arrastrar aquí una búsqueda." in html

    _search(session, user, "Dentro", group_id=defecto.id, position=0)
    session.commit()
    html = _html(main.dashboard(_request("/busquedas"), db=session, user=user))
    assert f'<section class="bq-grupo" data-id="{defecto.id}"' in html
    inicio = html.index(f'<section class="bq-grupo" data-id="{defecto.id}"')
    seccion = html[inicio:html.index("</section>", inicio) + len("</section>")]
    assert GRUPO_POR_DEFECTO in seccion
    assert f'action="/groups/{defecto.id}/delete"' not in seccion


@pytest.mark.parametrize("grupo", ["ajeno", "999", "abc", "", str(10**30)])
def test_editar_con_grupo_ajeno_o_imposible_no_mueve_la_busqueda(session, user, grupo):
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    ajeno = services.create_group(session, otro.id, "Ajeno")
    propio = services.create_group(session, user.id, "Propio")
    a = _search(session, user, "a", group_id=propio.id, position=0)
    session.commit()

    respuesta = main.update_search(
        a.id,
        db=session,
        user=user,
        name="a",
        agency="ap",
        kind="text",
        query="a",
        cadence_minutes=360,
        retention_mode="time",
        retention_months="3",
        retention_mb="",
        enabled="on",
        group_id=str(ajeno.id) if grupo == "ajeno" else grupo,
    )
    session.refresh(a)
    assert respuesta.status_code == 303
    assert (a.group_id, a.position) == (propio.id, 0)


def test_busquedas_ignora_ids_que_no_caben_en_la_base(session, user):
    enorme = str(10**30)
    respuesta = main.dashboard(
        _request(), db=session, user=user, edit=enorme, nueva=enorme, grupo=enorme
    )
    assert respuesta.status_code == 200


@pytest.mark.parametrize(
    "fotos, pregunta",
    [
        (0, "¿Borrar la búsqueda «a»? No se puede deshacer."),
        (1, "¿Borrar la búsqueda «a» y su foto? No se puede deshacer."),
        (2, "¿Borrar la búsqueda «a» y sus 2 fotos? No se puede deshacer."),
    ],
)
def test_borrar_dice_cuantas_fotos_se_pierden(session, user, fotos, pregunta):
    grupo = services.create_group(session, user.id, "G")
    a = _search(session, user, "a", group_id=grupo.id, position=0)
    session.flush()
    for i in range(fotos):
        session.add(main.Asset(search_id=a.id, agency="ap", external_id=str(i)))
    session.commit()

    html = main.dashboard(_request(), db=session, user=user).body.decode()
    assert f'data-confirma="{pregunta}"' in html
