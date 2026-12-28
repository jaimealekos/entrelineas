"""Fábrica de adaptadores: elige el adaptador adecuado para una agencia + modo."""

from __future__ import annotations

from .base import BaseAdapter
from .mock import MockAdapter


def get_adapter(agency: str, settings) -> BaseAdapter:
    """Devuelve una instancia de adaptador para ``agency``.

    En modo ``mock`` toda agencia usa :class:`MockAdapter`. En modo ``live``
    cada agencia usa su raspador real; AFP y Getty usan ambos el adaptador de
    distribución de Getty (pasándole la agencia concreta).
    """
    creds = settings.credentials_for(agency)

    if not settings.is_live:
        return MockAdapter(settings, creds, agency=agency)

    if agency == "ap":
        from .ap import APAdapter

        return APAdapter(settings, creds)
    if agency == "reuters":
        from .reuters import ReutersAdapter

        return ReutersAdapter(settings, creds)
    if agency in ("getty", "afp"):
        from .getty import GettyAdapter

        return GettyAdapter(settings, creds, agency=agency)

    raise ValueError(f"Unknown agency: {agency}")
