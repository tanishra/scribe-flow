"""Compatibility shim for the split publishing routes."""

from .publishing import router
from .publishing.common import absolute_asset_urls as _absolute_asset_urls

__all__ = ["_absolute_asset_urls", "router"]
