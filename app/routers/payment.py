from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, select

from ..database import get_session
from ..dependencies import get_current_user
from ..rate_limit import limiter
from ..schemas.db_models import PaymentOrder, User
from ..services import audit_service, payment_service
from ..services.logging_service import logger
from ..settings import get_settings

router = APIRouter(prefix="/payment", tags=["Payment"])
settings = get_settings()


class OrderRequest(BaseModel):
    plan: str


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


def _raise_payment_error(exc: payment_service.PaymentError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/plans")
def list_plans():
    return payment_service.public_plans()


@router.post("/create-order")
@limiter.limit("10/minute")
async def create_order(
    request: Request,
    req: OrderRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Create a Razorpay order from the server-side plan catalog."""
    try:
        plan = payment_service.get_plan(req.plan)
        order = payment_service.create_payment_order(session, current_user, plan.id)
    except payment_service.PaymentError as exc:
        _raise_payment_error(exc)

    return {
        "order_id": order.provider_order_id,
        "amount": order.amount,
        "currency": order.currency,
        "key": settings.razorpay_key_id,
        "plan": order.plan,
        "credits": order.credits,
        "name": plan.name,
    }


@router.post("/verify")
@limiter.limit("20/minute")
async def verify_payment(
    request: Request,
    req: VerifyPaymentRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Verify a checkout callback against Razorpay and grant credits once."""
    try:
        result = payment_service.verify_checkout_payment(
            session,
            current_user,
            req.razorpay_order_id,
            req.razorpay_payment_id,
            req.razorpay_signature,
        )
    except payment_service.PaymentError as exc:
        _raise_payment_error(exc)

    if not result.already_processed:
        audit_service.record(
            session,
            actor_id=current_user.id,
            action="payment.credits_granted",
            target_type="payment_order",
            target_id=req.razorpay_order_id,
            metadata={
                "payment_id": req.razorpay_payment_id,
                "credits": result.transaction.credits_added,
            },
        )
        session.commit()

    return {
        "status": "success",
        "message": "Payment verified and credits added.",
        "order_id": req.razorpay_order_id,
        "payment_id": req.razorpay_payment_id,
        "credits_added": result.transaction.credits_added,
        "already_processed": result.already_processed,
    }


@router.post("/webhook")
async def razorpay_webhook(request: Request, session: Session = Depends(get_session)):
    """Razorpay webhook endpoint. Signature verification happens server-side."""
    signature = request.headers.get("X-Razorpay-Signature")
    if not signature:
        raise HTTPException(status_code=400, detail="Missing webhook signature.")

    raw = await request.body()
    try:
        body = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook body.") from exc

    event_id = request.headers.get("X-Razorpay-Event-Id")
    try:
        event, already_processed = payment_service.handle_webhook(
            session,
            body,
            signature,
            event_id,
        )
    except payment_service.PaymentError as exc:
        _raise_payment_error(exc)
    except Exception as exc:
        logger.error("Unhandled webhook error: %s", exc)
        raise HTTPException(status_code=500, detail="Webhook processing failed.") from exc

    if not already_processed:
        audit_service.record(
            session,
            actor_id=None,
            action="payment.webhook_processed",
            target_type="payment_event",
            target_id=event.provider_event_id,
            metadata={"event_type": event.event_type},
        )
        session.commit()

    return {
        "status": "ok",
        "event_id": event.provider_event_id,
        "event_type": event.event_type,
        "already_processed": already_processed,
    }


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    order = session.exec(
        select(PaymentOrder).where(PaymentOrder.provider_order_id == order_id)
    ).first()
    if not order or order.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    return {
        "order_id": order.provider_order_id,
        "plan": order.plan,
        "amount": order.amount,
        "currency": order.currency,
        "credits": order.credits,
        "status": order.status,
        "created_at": order.created_at,
        "expires_at": order.expires_at,
    }
