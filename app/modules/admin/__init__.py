"""Admin context: operational statistics."""

from ...application.dto import AdminStats
from ...application.use_cases.admin_stats import GetAdminStats

__all__ = ["AdminStats", "GetAdminStats"]
