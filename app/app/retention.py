"""Lógica de retención / purga.

Cada búsqueda declara una política de retención:

  * ``time``  — conserva solo las fotos capturadas en los últimos N meses; las
                más antiguas se purgan.
  * ``size``  — mantiene el total de medios de la búsqueda por debajo de N
                megabytes; mientras supere el límite, purga las fotos más
                antiguas hasta volver a estar por debajo.

La purga elimina tanto las filas de la BD como los ficheros en disco. Se llama
al final de cada ejecución para aplicar los límites de forma continua.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import storage
from .models import RETENTION_SIZE, RETENTION_TIME, Asset, Search


def _as_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _sort_key(a: Asset) -> datetime:
    ref = _as_aware(a.captured_at) or _as_aware(a.downloaded_at)
    return ref or datetime.min.replace(tzinfo=timezone.utc)


def purge_search(session: Session, search: Search) -> int:
    """Aplica la política de retención a una búsqueda. Devuelve cuántas se purgaron."""
    assets = list(session.scalars(select(Asset).where(Asset.search_id == search.id)))
    if not assets:
        return 0

    if search.retention_mode == RETENTION_TIME and search.retention_months:
        return _purge_by_time(session, assets, search.retention_months)
    if search.retention_mode == RETENTION_SIZE and search.retention_mb:
        return _purge_by_size(session, assets, search.retention_mb)
    return 0


def _purge_by_time(session: Session, assets: list[Asset], months: int) -> int:
    # Aproxima un mes como 30 días para la ventana de corte.
    cutoff = datetime.now(timezone.utc) - timedelta(days=30 * months)
    purged = 0
    for a in assets:
        if _sort_key(a) < cutoff:
            _delete_asset(session, a)
            purged += 1
    return purged


def _purge_by_size(session: Session, assets: list[Asset], limit_mb: int) -> int:
    limit_bytes = limit_mb * 1024 * 1024
    total = sum(a.file_bytes or 0 for a in assets)
    if total <= limit_bytes:
        return 0
    # De la más antigua a la más nueva, borra hasta quedar bajo el límite.
    oldest_first = sorted(assets, key=_sort_key)
    purged = 0
    for a in oldest_first:
        if total <= limit_bytes:
            break
        total -= a.file_bytes or 0
        _delete_asset(session, a)
        purged += 1
    return purged


def _delete_asset(session: Session, asset: Asset) -> None:
    storage.remove_asset_files(asset.preview_path, asset.thumbnail_path)
    session.delete(asset)
