import asyncio
import calendar
import hmac
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.payment_transaction import PaymentTransaction
from app.models.user import User


SUBSCRIPTION_AMOUNT = Decimal("12.00")
SUBSCRIPTION_CURRENCY = "USD"


class FlutterwaveError(Exception):
    pass


def checkout_is_configured() -> bool:
    return bool(
        settings.FLUTTERWAVE_SECRET_KEY
        and settings.FLUTTERWAVE_SECRET_HASH
        and settings.FLUTTERWAVE_PLAN_ID
    )


def verify_webhook_signature(signature: str | None) -> bool:
    expected = settings.FLUTTERWAVE_SECRET_HASH
    return bool(expected and signature and hmac.compare_digest(signature, expected))


async def create_checkout(user: User, tx_ref: str) -> str:
    if not checkout_is_configured():
        raise FlutterwaveError("Flutterwave checkout is not configured.")
    try:
        plan_id = int(settings.FLUTTERWAVE_PLAN_ID)
    except ValueError as exc:
        raise FlutterwaveError("Flutterwave plan ID must be numeric.") from exc

    response = await _request(
        "POST",
        "/payments",
        {
            "tx_ref": tx_ref,
            "amount": str(SUBSCRIPTION_AMOUNT),
            "currency": SUBSCRIPTION_CURRENCY,
            "redirect_url": settings.FLUTTERWAVE_REDIRECT_URL,
            "customer": {"email": user.email},
            "payment_plan": plan_id,
            "meta": {"user_id": user.id, "plan": "eldorsketch_pro_monthly"},
            "customizations": {
                "title": "EldorSketch Pro",
                "description": "Monthly AI design generation subscription",
            },
        },
    )
    try:
        checkout_url = response["data"]["link"]
    except (KeyError, TypeError) as exc:
        raise FlutterwaveError("Flutterwave returned no checkout link.") from exc
    if not isinstance(checkout_url, str) or not checkout_url.startswith(
        "https://checkout.flutterwave.com/"
    ):
        raise FlutterwaveError("Flutterwave returned an invalid checkout link.")
    return checkout_url


async def verify_transaction(transaction_id: str) -> dict:
    if not settings.FLUTTERWAVE_SECRET_KEY:
        raise FlutterwaveError("Flutterwave checkout is not configured.")
    response = await _request("GET", f"/transactions/{transaction_id}/verify")
    data = response.get("data")
    if response.get("status") != "success" or not isinstance(data, dict):
        raise FlutterwaveError("Flutterwave could not verify the transaction.")
    return data


def activate_verified_transaction(
    db: Session,
    transaction: dict,
    expected_tx_ref: str | None = None,
    expected_plan_id: str | None = None,
) -> User:
    if transaction.get("status") != "successful":
        raise FlutterwaveError("The Flutterwave payment was not successful.")
    if transaction.get("currency") != SUBSCRIPTION_CURRENCY:
        raise FlutterwaveError("The Flutterwave payment currency did not match.")
    try:
        amount = Decimal(str(transaction.get("amount", "0")))
    except InvalidOperation as exc:
        raise FlutterwaveError("Flutterwave returned an invalid payment amount.") from exc
    if amount != SUBSCRIPTION_AMOUNT:
        raise FlutterwaveError("The Flutterwave payment amount did not match.")

    tx_ref = transaction.get("tx_ref")
    transaction_id = transaction.get("id")
    customer = transaction.get("customer")
    email = customer.get("email") if isinstance(customer, dict) else None
    if (
        not isinstance(tx_ref, str)
        or not isinstance(transaction_id, (str, int))
        or not isinstance(email, str)
    ):
        raise FlutterwaveError("Flutterwave returned incomplete transaction details.")
    if expected_tx_ref is not None and tx_ref != expected_tx_ref:
        raise FlutterwaveError("The Flutterwave transaction reference did not match.")

    payment = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.tx_ref == tx_ref)
        .first()
    )
    payment_plan = transaction.get("payment_plan") or expected_plan_id
    if (
        payment_plan is not None
        and str(payment_plan) != settings.FLUTTERWAVE_PLAN_ID
    ):
        raise FlutterwaveError("The Flutterwave subscription plan did not match.")

    existing = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.provider_transaction_id == str(transaction_id))
        .first()
    )
    if existing:
        if existing.tx_ref != tx_ref:
            raise FlutterwaveError(
                "The Flutterwave transaction reference was already used."
            )
        return db.query(User).filter(User.id == existing.user_id).one()

    if payment:
        user = db.query(User).filter(User.id == payment.user_id).one()
        if user.email.casefold() != email.casefold():
            raise FlutterwaveError("The Flutterwave customer did not match the account.")
    else:
        user = (
            db.query(User)
            .filter(func.lower(User.email) == email.casefold())
            .first()
        )
        if not user:
            raise FlutterwaveError("No EldorSketch account matches this payment.")
        if payment_plan is None and (
            not user.is_paid or user.paid_until is None
        ):
            raise FlutterwaveError("The Flutterwave subscription plan did not match.")
        payment = PaymentTransaction(
            user_id=user.id,
            tx_ref=tx_ref,
            amount=SUBSCRIPTION_AMOUNT,
            currency=SUBSCRIPTION_CURRENCY,
            status="pending",
        )
        db.add(payment)

    payment.provider_transaction_id = str(transaction_id)
    payment.status = "completed"
    user.is_paid = True
    user.paid_until = _add_month(
        max(_as_utc(user.paid_until), datetime.now(timezone.utc))
    )
    db.commit()
    return user


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _add_month(value: datetime) -> datetime:
    month = value.month + 1
    year = value.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


async def _request(method: str, path: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None

    def send() -> dict:
        headers = {
            "Authorization": f"Bearer {settings.FLUTTERWAVE_SECRET_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "EldorSketch/1.0",
        }
        request = Request(
            f"https://api.flutterwave.com/v3{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=20) as response:
                data = json.loads(response.read())
        except HTTPError as exc:
            raise FlutterwaveError(
                f"Flutterwave API returned HTTP {exc.code}."
            ) from exc
        except URLError as exc:
            raise FlutterwaveError(
                f"Flutterwave request failed: {exc.reason}"
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FlutterwaveError("Flutterwave returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise FlutterwaveError("Flutterwave response must be a JSON object.")
        return data

    return await asyncio.to_thread(send)


def new_transaction_reference() -> str:
    return f"eldorsketch-{uuid.uuid4().hex}"
