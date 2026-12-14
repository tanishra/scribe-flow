"""Safe application errors translated to HTTP by the router layer."""

from __future__ import annotations


class ApplicationError(Exception):
    status_code = 400


class NotFoundError(ApplicationError):
    status_code = 404


class PermissionDenied(ApplicationError):
    status_code = 403


class ConflictError(ApplicationError):
    status_code = 409


class ServiceUnavailable(ApplicationError):
    status_code = 503
