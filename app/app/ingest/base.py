"""Interfaz de adaptador compartida por todos los raspadores de agencia.

Un adaptador sabe:
  * ``search(...)`` buscar en un servicio fotos que coincidan con una consulta,
    opcionalmente solo las más recientes que un cursor (la lógica de
    "novedades" / nuevas desde la última ejecución).
  * ``download(...)`` descargar la imagen de preview + miniatura de una foto.

Cada adaptador devuelve objetos ligeros :class:`RawAsset`; la persistencia, la
desduplicación y la retención las gestiona el runner, no el adaptador.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawAsset:
    """Un único resultado de búsqueda, antes de guardarse."""

    external_id: str
    agency: str
    title: str | None = None
    caption: str | None = None
    photographer: str | None = None
    credit: str | None = None
    captured_at: datetime | None = None
    keywords: list[str] = field(default_factory=list)
    detail_url: str | None = None
    thumbnail_url: str | None = None
    preview_url: str | None = None
    raw_metadata: dict = field(default_factory=dict)


@dataclass
class DownloadedFiles:
    preview_path: str | None
    thumbnail_path: str | None
    file_bytes: int


class BaseAdapter(ABC):
    """Superficie común para todos los adaptadores de agencia."""

    agency: str = "base"
    #: si este adaptador requiere login antes de buscar
    requires_login: bool = False

    def __init__(self, settings, credentials):
        self.settings = settings
        self.credentials = credentials

    # -- ciclo de vida -----------------------------------------------------
    def __enter__(self) -> "BaseAdapter":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def open(self) -> None:
        """Adquiere los recursos necesarios (navegador, sesión, login). Sobrescribe si hace falta."""

    def close(self) -> None:
        """Libera los recursos. Sobrescribe si hace falta."""

    # -- obligatorios ------------------------------------------------------
    @abstractmethod
    def search(
        self,
        *,
        kind: str,
        query: str,
        since: datetime | None,
        limit: int = 100,
    ) -> list[RawAsset]:
        """Devuelve fotos que coinciden con ``query``.

        ``kind`` es ``"photographer"`` o ``"text"``. Si se da ``since``, solo
        deben devolverse las fotos más recientes que esa marca de tiempo.
        """

    @abstractmethod
    def download(self, asset: RawAsset, dest_dir) -> DownloadedFiles:
        """Descarga la preview + miniatura de ``asset`` en ``dest_dir``."""
