"""Payment-domain errors shared by the application and adapters."""

from __future__ import annotations


class PaymentError(Exception):
    status_code = 400


class UnknownPlan(PaymentError):
    status_code = 400


class PaymentConfigurationError(PaymentError):
    status_code = 503


class PaymentGatewayError(PaymentError):
    status_code = 502


class PaymentSignatureError(PaymentError):
    status_code = 400


class PaymentNotFound(PaymentError):
    status_code = 404


class PaymentConflict(PaymentError):
    status_code = 409


class PaymentNotCaptured(PaymentError):
    status_code = 409


class PaymentMismatch(PaymentError):
    status_code = 400
