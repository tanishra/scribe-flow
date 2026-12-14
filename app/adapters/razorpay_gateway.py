"""Razorpay adapter for the payment gateway port."""

from __future__ import annotations

from typing import Any

from ..domain.payments import (
    PaymentConfigurationError,
    PaymentError,
    PaymentGatewayError,
    PaymentSignatureError,
)
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class RazorpayGateway:
    """Small adapter around the Razorpay SDK, easy to fake in tests."""

    def __init__(self, settings: Settings | None = None) -> None:
        import razorpay

        resolved = settings or get_settings()
        self._razorpay = razorpay
        self.webhook_secret = resolved.razorpay_webhook_secret
        self.client = (
            razorpay.Client(
                auth=(
                    resolved.razorpay_key_id,
                    resolved.razorpay_key_secret,
                )
            )
            if resolved.razorpay_key_id and resolved.razorpay_key_secret
            else None
        )

    def _client(self):
        if not self.client:
            raise PaymentConfigurationError("Razorpay is not configured.")
        return self.client

    def create_order(
        self,
        *,
        amount: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]:
        try:
            return self._client().order.create(
                {
                    "amount": amount,
                    "currency": currency,
                    "receipt": receipt,
                    "notes": notes,
                    "payment_capture": 1,
                }
            )
        except PaymentError:
            raise
        except Exception as exc:
            logger.error("Razorpay order creation failed: %s", exc)
            raise PaymentGatewayError(
                "Could not create a payment order."
            ) from exc

    def fetch_order(self, order_id: str) -> dict[str, Any]:
        try:
            return self._client().order.fetch(order_id)
        except PaymentError:
            raise
        except Exception as exc:
            logger.error("Razorpay order fetch failed: %s", exc)
            raise PaymentGatewayError(
                "Could not load the payment order."
            ) from exc

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        try:
            return self._client().payment.fetch(payment_id)
        except PaymentError:
            raise
        except Exception as exc:
            logger.error("Razorpay payment fetch failed: %s", exc)
            raise PaymentGatewayError("Could not load the payment.") from exc

    def verify_payment_signature(self, params: dict[str, str]) -> None:
        try:
            self._client().utility.verify_payment_signature(params)
        except self._razorpay.errors.SignatureVerificationError as exc:
            raise PaymentSignatureError(
                "Payment signature verification failed."
            ) from exc
        except PaymentError:
            raise
        except Exception as exc:
            logger.error("Razorpay signature verification failed: %s", exc)
            raise PaymentSignatureError(
                "Payment signature verification failed."
            ) from exc

    def verify_webhook_signature(self, body: str, signature: str) -> None:
        if not self.webhook_secret:
            raise PaymentConfigurationError(
                "RAZORPAY_WEBHOOK_SECRET is not configured."
            )
        try:
            self._client().utility.verify_webhook_signature(
                body,
                signature,
                self.webhook_secret,
            )
        except self._razorpay.errors.SignatureVerificationError as exc:
            raise PaymentSignatureError(
                "Webhook signature verification failed."
            ) from exc
        except PaymentError:
            raise
        except Exception as exc:
            logger.error("Razorpay webhook verification failed: %s", exc)
            raise PaymentSignatureError(
                "Webhook signature verification failed."
            ) from exc
