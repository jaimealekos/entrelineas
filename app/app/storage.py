"""Almacenamiento en disco de los medios descargados.

Disposición::

    data/media/<agency>/<search_id>/<safe_external_id>/preview.jpg
                                                       /thumb.jpg
                                                       /metadata.json

Las rutas guardadas en la BD son relativas a ``settings.media_dir`` para que la
galería pueda servirlas desde una única ruta estática montada.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .config import get_settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_id(external_id: str) -> str:
    return _SAFE.sub("_", external_id)[:120]


def asset_dir(agency: str, search_id: int, external_id: str) -> Path:
    settings = get_settings()
    d = settings.media_dir / agency / str(search_id) / safe_id(external_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def to_relative(path: str | None) -> str | None:
    """Guarda rutas relativas a media_dir para servirlas de forma estable."""
    if not path:
        return None
    settings = get_settings()
    try:
        return Path(path).resolve().relative_to(settings.media_dir.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def to_absolute(rel_path: str | None) -> Path | None:
    if not rel_path:
        return None
    # Las bases antiguas guardaron rutas con la barra invertida de Windows.
    return get_settings().media_dir / rel_path.replace("\\", "/")


def write_metadata(directory: Path, metadata: dict) -> None:
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str))


def remove_asset_files(*rel_paths: str | None) -> None:
    """Borra los ficheros de una foto, sus miniaturas (y su directorio ahora vacío)."""
    dirs = set()
    for rel in rel_paths:
        abs_path = to_absolute(rel)
        if abs_path is None:
            continue
        dirs.add(abs_path.parent)
        if abs_path.exists():
            abs_path.unlink(missing_ok=True)
    for d in dirs:
        if not d.is_dir():
            continue
        for mini in d.glob("mini_*"):
            if mini.is_file():
                mini.unlink(missing_ok=True)
        meta = d / "metadata.json"
        meta.unlink(missing_ok=True)
        try:
            d.rmdir()
        except OSError:
            pass  # no está vacío; se deja
