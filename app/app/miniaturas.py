"""Miniaturas reducidas y medidas de las fotos para la «Mesa de luz».

Las miniaturas se escriben junto a la foto original, con nombre ``mini_<lado>.jpg``
y de forma atómica: un temporal en la misma carpeta y ``os.replace``. Nunca se
amplía una imagen más pequeña que el lado pedido.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import storage
from .models import Asset
from .novedades import Foto

log = logging.getLogger("miniaturas")

#: Lado mayor de las miniaturas que se sirven, en píxeles.
TAMANOS = (240, 640)

_ORIENTACIONES_QUE_GIRAN = {5, 6, 7, 8}


def _origen(asset: Asset) -> Path | None:
    """El fichero de origen: ``thumbnail_path`` o, si falta, ``preview_path``."""
    for rel in (asset.thumbnail_path, asset.preview_path):
        ruta = storage.to_absolute(rel)
        if ruta is not None and ruta.is_file():
            return ruta
    return None


def ruta(asset: Asset, lado: int) -> Path | None:
    """Ruta de la miniatura de ``lado`` px, generándola si aún no existe."""
    origen = _origen(asset)
    if origen is None:
        return None
    destino = origen.parent / f"mini_{lado}.jpg"
    if destino.is_file():
        return destino

    try:
        with Image.open(origen) as imagen:
            imagen = ImageOps.exif_transpose(imagen)
            if imagen.mode != "RGB":
                imagen = imagen.convert("RGB")
            # thumbnail solo reduce: nunca amplía una imagen pequeña.
            imagen.thumbnail((lado, lado), Image.Resampling.LANCZOS)
    except Exception as exc:  # noqa: BLE001 - una foto rota no tumba la página
        log.warning("No se puede leer %s como imagen: %s", origen, exc)
        return None

    # Un fallo al escribir (disco lleno, permisos) no es una foto rota: se
    # registra como error, y la página sigue sin esa miniatura.
    temporal: str | None = None
    try:
        fd, temporal = tempfile.mkstemp(prefix=f"mini_{lado}_", suffix=".jpg", dir=origen.parent)
        os.close(fd)
        imagen.save(temporal, "JPEG", quality=80)
        os.chmod(temporal, 0o644)  # mkstemp la deja en 0600 y nginx no podría leerla
        os.replace(temporal, destino)
        temporal = None
    except OSError as exc:
        log.error("No se pudo guardar la miniatura %s: %s", destino, exc)
        return None
    finally:
        if temporal is not None:
            Path(temporal).unlink(missing_ok=True)
    return destino


def _medidas_de_fichero(ruta: Path) -> tuple[int, int] | None:
    """Lee solo la cabecera y devuelve (ancho, alto) ya orientados por EXIF."""
    try:
        with Image.open(ruta) as imagen:
            ancho, alto = imagen.size
            orientacion = imagen.getexif().get(0x0112, 1)
    except Exception as exc:  # noqa: BLE001 - fichero ausente o ilegible
        log.warning("No se pudieron leer las medidas de %s: %s", ruta, exc)
        return None
    if orientacion in _ORIENTACIONES_QUE_GIRAN:
        ancho, alto = alto, ancho
    return int(ancho), int(alto)


def asegura_medidas(session: Session, fotos: list[Foto]) -> None:
    """Completa ``width``/``height`` de las fotos que no los tienen.

    Lee solo la cabecera de cada fichero; al final guarda todas las medidas en
    una sola transacción. Si no hay nada que medir, no escribe en la base.
    """
    medidas: dict[int, tuple[int, int]] = {}
    for foto in fotos:
        if foto.width and foto.height:
            continue
        origen = storage.to_absolute(foto.thumbnail_path)
        if origen is None or not origen.is_file():
            continue
        par = _medidas_de_fichero(origen)
        if par is None:
            continue
        medidas[foto.id] = par
        foto.width, foto.height = par

    if not medidas:
        return

    assets = {
        asset.id: asset
        for asset in session.scalars(select(Asset).where(Asset.id.in_(medidas)))
    }
    cambiados = False
    for asset_id, (ancho, alto) in medidas.items():
        asset = assets.get(asset_id)
        if asset is None:
            continue
        asset.width = ancho
        asset.height = alto
        cambiados = True
    if cambiados:
        session.commit()
