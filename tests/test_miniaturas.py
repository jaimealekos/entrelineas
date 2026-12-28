"""Miniaturas y medidas: reducción, orientación EXIF, rutas y limpieza."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import main, miniaturas, novedades, services, storage
from app.database import Base
from app.models import Asset, Search, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


@pytest.fixture()
def media(tmp_path, monkeypatch):
    raiz = tmp_path / "media"
    (raiz / "ap" / "1" / "foto").mkdir(parents=True)
    monkeypatch.setattr(storage, "get_settings", lambda: SimpleNamespace(media_dir=raiz))
    return raiz


@pytest.fixture()
def user(session):
    u = User(username="yo", password_hash="x")
    session.add(u)
    session.flush()
    return u


def _search(session, user, name="b"):
    s = Search(name=name, agency="ap", kind="text", query=name, user_id=user.id)
    session.add(s)
    session.flush()
    return s


def _asset(session, search, external_id="foto", **kw):
    asset = Asset(
        search_id=search.id,
        agency=search.agency,
        external_id=external_id,
        downloaded_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        file_bytes=1,
        **kw,
    )
    session.add(asset)
    session.flush()
    return asset


def _imagen(path: Path, ancho: int, alto: int, *, orientacion: int | None = None):
    img = Image.new("RGB", (ancho, alto), (120, 40, 200))
    opciones = {}
    if orientacion is not None:
        exif = Image.Exif()
        exif[274] = orientacion
        opciones["exif"] = exif
    img.save(path, "JPEG", **opciones)


def test_ruta_reduce_a_240_y_640_y_no_amplia(session, user, media):
    search = _search(session, user)
    _imagen(media / "ap" / "1" / "foto" / "thumb.jpg", 1000, 500)
    asset = _asset(session, search, thumbnail_path="ap/1/foto/thumb.jpg")

    r240 = miniaturas.ruta(asset, 240)
    r640 = miniaturas.ruta(asset, 640)

    assert r240 and r640
    assert r240.name == "mini_240.jpg" and r640.name == "mini_640.jpg"
    assert Image.open(r240).size == (240, 120)
    assert Image.open(r640).size == (640, 320)
    assert Image.open(r240).mode == "RGB"

    (media / "ap" / "1" / "pequena").mkdir(parents=True)
    _imagen(media / "ap" / "1" / "pequena" / "thumb.jpg", 100, 50)
    pequeña = _asset(
        session, search, "pequena", thumbnail_path="ap/1/pequena/thumb.jpg"
    )
    r = miniaturas.ruta(pequeña, 240)
    assert Image.open(r).size == (100, 50)


def test_ruta_usa_preview_si_falta_thumbnail_y_admite_ruta_con_barra_invertida(
    session, user, media
):
    search = _search(session, user)
    _imagen(media / "ap" / "1" / "foto" / "preview.jpg", 800, 400)
    asset = _asset(
        session,
        search,
        thumbnail_path=None,
        preview_path="ap\\1\\foto\\preview.jpg",
    )

    ruta = miniaturas.ruta(asset, 240)

    assert ruta is not None
    assert ruta.parent == (media / "ap" / "1" / "foto")
    assert Image.open(ruta).size == (240, 120)


def test_ruta_aplica_orientacion_exif_y_no_deja_temporales(session, user, media):
    search = _search(session, user)
    _imagen(media / "ap" / "1" / "foto" / "thumb.jpg", 300, 100, orientacion=6)
    asset = _asset(session, search, thumbnail_path="ap/1/foto/thumb.jpg")

    ruta = miniaturas.ruta(asset, 240)

    # Orientación 6: 90 grados, la imagen de 300x100 se ve como 100x300.
    assert Image.open(ruta).size == (80, 240)
    nombres = sorted(p.name for p in ruta.parent.iterdir())
    assert nombres == ["mini_240.jpg", "thumb.jpg"]


def test_ruta_devuelve_none_si_falta_fichero_o_no_es_imagen(session, user, media, caplog):
    search = _search(session, user)
    sin_fichero = _asset(session, search, "sin", thumbnail_path="ap/1/foto/no.jpg")
    assert miniaturas.ruta(sin_fichero, 240) is None

    roto = media / "ap" / "1" / "foto" / "roto.jpg"
    roto.write_text("esto no es una imagen")
    asset_roto = _asset(session, search, "roto", thumbnail_path="ap/1/foto/roto.jpg")
    caplog.set_level("WARNING")
    assert miniaturas.ruta(asset_roto, 240) is None
    assert any("roto.jpg" in r.message or "no es una imagen" in r.message for r in caplog.records)


def test_asegura_medidas_guarda_y_respeta_exif(session, user, media):
    search = _search(session, user)
    _imagen(media / "ap" / "1" / "foto" / "thumb.jpg", 300, 200, orientacion=6)
    asset = _asset(session, search, thumbnail_path="ap/1/foto/thumb.jpg")
    foto = novedades.Foto(
        id=asset.id,
        search_id=search.id,
        search_name=search.name,
        agency="ap",
        external_id="foto",
        title=None,
        caption=None,
        photographer=None,
        thumbnail_path="ap/1/foto/thumb.jpg",
        width=None,
        height=None,
        seen_at=None,
        downloaded_at=asset.downloaded_at,
        fecha=asset.downloaded_at,
    )
    otra = _asset(session, search, "ausente", thumbnail_path="ap/1/foto/no.jpg")
    foto_ausente = novedades.Foto(
        id=otra.id,
        search_id=search.id,
        search_name=search.name,
        agency="ap",
        external_id="ausente",
        title=None,
        caption=None,
        photographer=None,
        thumbnail_path="ap/1/foto/no.jpg",
        width=None,
        height=None,
        seen_at=None,
        downloaded_at=otra.downloaded_at,
        fecha=otra.downloaded_at,
    )

    miniaturas.asegura_medidas(session, [foto, foto_ausente])

    session.expire_all()
    assert (session.get(Asset, asset.id).width, session.get(Asset, asset.id).height) == (200, 300)
    assert (foto.width, foto.height) == (200, 300)
    assert session.get(Asset, otra.id).width is None
    assert foto_ausente.width is None


def test_asegura_medidas_no_escribe_si_no_hay_nada_que_medir(session, user, media):
    search = _search(session, user)
    asset = _asset(session, search, thumbnail_path="ap/1/foto/no.jpg", width=10, height=20)
    foto = novedades.Foto(
        id=asset.id,
        search_id=search.id,
        search_name=search.name,
        agency="ap",
        external_id="foto",
        title=None,
        caption=None,
        photographer=None,
        thumbnail_path="ap/1/foto/no.jpg",
        width=10,
        height=20,
        seen_at=None,
        downloaded_at=asset.downloaded_at,
        fecha=asset.downloaded_at,
    )
    escrituras = []

    def antes(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE ASSETS"):
            escrituras.append(statement)

    event.listen(session.bind, "before_cursor_execute", antes)
    try:
        miniaturas.asegura_medidas(session, [foto])
    finally:
        event.remove(session.bind, "before_cursor_execute", antes)
    assert escrituras == []


def test_mini_ruta_sirve_jpeg_con_cache_y_404_en_los_cuatro_casos(session, user, media):
    search = _search(session, user)
    _imagen(media / "ap" / "1" / "foto" / "thumb.jpg", 600, 400)
    asset = _asset(session, search, thumbnail_path="ap/1/foto/thumb.jpg")
    otro = User(username="otro", password_hash="x")
    session.add(otro)
    session.flush()
    ajena = _search(session, otro, "ajena")
    de_otro = _asset(session, ajena, "suya", thumbnail_path="ap/1/foto/thumb.jpg")
    sin_fichero = _asset(session, search, "sin", thumbnail_path="ap/1/foto/no.jpg")
    session.commit()

    respuesta = main.miniatura(asset.id, 240, db=session, user=user)
    assert respuesta.status_code == 200
    assert respuesta.media_type == "image/jpeg"
    assert respuesta.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert Image.open(io.BytesIO(respuesta.body)).size == (240, 160)

    for asset_id, lado in (
        (asset.id, 999),
        (de_otro.id, 240),
        (999999, 240),
        (sin_fichero.id, 240),
    ):
        with pytest.raises(HTTPException) as exc:
            main.miniatura(asset_id, lado, db=session, user=user)
        assert exc.value.status_code == 404


def test_borrar_foto_se_lleva_miniaturas_y_carpeta(session, user, media):
    search = _search(session, user)
    carpeta = media / "ap" / "1" / "foto"
    for nombre in ("preview.jpg", "thumb.jpg", "mini_240.jpg", "mini_640.jpg", "mini_tmp.jpg"):
        (carpeta / nombre).write_bytes(b"x")
    (carpeta / "metadata.json").write_text("{}")
    asset = _asset(
        session,
        search,
        preview_path="ap/1/foto/preview.jpg",
        thumbnail_path="ap/1/foto/thumb.jpg",
    )
    session.commit()

    services.delete_search(session, search)

    assert not carpeta.exists()
    assert not any(media.rglob("mini_*"))
