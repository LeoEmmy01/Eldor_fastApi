from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.session import get_db
from app.models.payment_transaction import PaymentTransaction
from app.models.user import User
from app.services.flutterwave_payments import (
    FlutterwaveError,
    SUBSCRIPTION_AMOUNT,
    SUBSCRIPTION_CURRENCY,
    activate_verified_transaction,
    checkout_is_configured,
    create_checkout,
    new_transaction_reference,
    verify_transaction,
    verify_webhook_signature,
)
from app.services.subscriptions import has_active_paid_access

router = APIRouter()


@router.post("/flutterwave/checkout")
async def start_flutterwave_checkout(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not checkout_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Flutterwave subscription checkout is not configured.",
        )

    pending = (
        db.query(PaymentTransaction)
        .filter(
            PaymentTransaction.user_id == current_user.id,
            PaymentTransaction.status == "pending",
            PaymentTransaction.checkout_url.is_not(None),
        )
        .order_by(PaymentTransaction.created_at.desc())
        .first()
    )
    if pending and pending.checkout_url:
        return {"checkout_url": pending.checkout_url}

    tx_ref = new_transaction_reference()
    payment = PaymentTransaction(
        user_id=current_user.id,
        tx_ref=tx_ref,
        amount=SUBSCRIPTION_AMOUNT,
        currency=SUBSCRIPTION_CURRENCY,
        status="pending",
    )
    db.add(payment)
    db.commit()

    try:
        checkout_url = await create_checkout(current_user, tx_ref)
    except FlutterwaveError as exc:
        payment.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    payment.checkout_url = checkout_url
    db.commit()
    return {"checkout_url": checkout_url}


@router.get("/status")
def get_subscription_status(
    current_user: User = Depends(get_current_user),
):
    return {
        "is_paid": has_active_paid_access(current_user),
        "paid_until": current_user.paid_until,
        "amount": str(SUBSCRIPTION_AMOUNT),
        "currency": SUBSCRIPTION_CURRENCY,
    }


@router.get("/flutterwave/callback", response_class=HTMLResponse)
async def flutterwave_callback(
    payment_status: str = Query(alias="status"),
    tx_ref: str = Query(),
    transaction_id: str = Query(),
    db: Session = Depends(get_db),
):
    if payment_status != "successful":
        payment = (
            db.query(PaymentTransaction)
            .filter(PaymentTransaction.tx_ref == tx_ref)
            .first()
        )
        if payment and payment.status == "pending":
            payment.status = "failed"
            db.commit()
        return HTMLResponse(
            "Payment was not completed. You can return to EldorSketch.",
            status_code=200,
        )
    if not transaction_id.isdigit():
        return HTMLResponse("Invalid Flutterwave transaction.", status_code=400)
    payment = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.tx_ref == tx_ref)
        .first()
    )
    if not payment:
        return HTMLResponse("Payment reference was not found.", status_code=404)
    try:
        transaction = await verify_transaction(transaction_id)
        activate_verified_transaction(db, transaction, expected_tx_ref=tx_ref)
    except FlutterwaveError:
        return HTMLResponse(
            "Payment could not be verified. Return to EldorSketch to check status.",
            status_code=400,
        )
    return HTMLResponse(
        "Payment confirmed. Return to EldorSketch to continue creating designs."
    )


@router.post("/flutterwave/webhook")
async def flutterwave_webhook(
    request: Request,
    db: Session = Depends(get_db),
    signature: str | None = Header(default=None, alias="verif-hash"),
):
    if not verify_webhook_signature(signature):
        raise HTTPException(status_code=401, detail="Invalid Flutterwave signature.")

    payload = await request.json()
    if not isinstance(payload, dict) or payload.get("event") != "charge.completed":
        return {"received": True, "processed": False}
    event_data = payload.get("data")
    if not isinstance(event_data, dict) or event_data.get("status") != "successful":
        return {"received": True, "processed": False}

    transaction_id = event_data.get("id")
    if not isinstance(transaction_id, (str, int)):
        raise HTTPException(status_code=400, detail="Missing transaction ID.")
    transaction_id = str(transaction_id)
    if not transaction_id.isdigit():
        raise HTTPException(status_code=400, detail="Invalid transaction ID.")
    try:
        transaction = await verify_transaction(transaction_id)
        plan_id = event_data.get("payment_plan", event_data.get("plan"))
        activate_verified_transaction(
            db,
            transaction,
            expected_plan_id=str(plan_id) if plan_id is not None else None,
        )
    except FlutterwaveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"received": True, "processed": True}
