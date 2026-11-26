import uuid
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.models.payment_transaction import PaymentTransaction
from app.models.user import User
from app.services.subscriptions import has_active_paid_access


def _create_account(client):
    email = f"payment-{uuid.uuid4().hex[:8]}@example.com"
    password = "Secret123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code in (200, 201), registered.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_paid_access_expires_with_monthly_subscription():
    now = datetime(2026, 11, 26, tzinfo=timezone.utc)
    user = User(
        email="subscriber@example.com",
        hashed_password="unused",
        is_paid=True,
        paid_until=now + timedelta(days=1),
    )
    assert has_active_paid_access(user, now) is True
    user.paid_until = now - timedelta(seconds=1)
    assert has_active_paid_access(user, now) is False


def test_flutterwave_callback_verifies_payment_and_activates_subscription(
    client, db, monkeypatch
):
    from app.api.v1.endpoints import payments

    monkeypatch.setattr(settings, "FLUTTERWAVE_SECRET_KEY", "secret")
    monkeypatch.setattr(settings, "FLUTTERWAVE_SECRET_HASH", "webhook-secret")
    monkeypatch.setattr(settings, "FLUTTERWAVE_PLAN_ID", "123")
    email, headers = _create_account(client)
    tx_refs = []

    async def fake_create_checkout(user, tx_ref):
        tx_refs.append(tx_ref)
        assert user.email == email
        return "https://checkout.flutterwave.com/v3/hosted/pay/example"

    async def fake_verify_transaction(transaction_id):
        assert transaction_id == "9001"
        return {
            "id": 9001,
            "tx_ref": tx_refs[0],
            "status": "successful",
            "currency": "USD",
            "amount": "12.00",
            "payment_plan": 123,
            "customer": {"email": email},
        }

    monkeypatch.setattr(payments, "create_checkout", fake_create_checkout)
    monkeypatch.setattr(payments, "verify_transaction", fake_verify_transaction)

    checkout = client.post(
        "/api/v1/payments/flutterwave/checkout",
        headers=headers,
    )
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()["checkout_url"].startswith(
        "https://checkout.flutterwave.com/"
    )
    retry = client.post(
        "/api/v1/payments/flutterwave/checkout",
        headers=headers,
    )
    assert retry.json() == checkout.json()
    assert len(tx_refs) == 1

    callback = client.get(
        "/api/v1/payments/flutterwave/callback",
        params={
            "status": "successful",
            "tx_ref": tx_refs[0],
            "transaction_id": "9001",
        },
    )
    assert callback.status_code == 200
    assert "Payment confirmed" in callback.text

    account = db.query(User).filter(User.email == email).one()
    assert account.is_paid is True
    assert account.paid_until is not None
    payment = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.tx_ref == tx_refs[0])
        .one()
    )
    assert payment.status == "completed"
    assert payment.provider_transaction_id == "9001"

    status_response = client.get("/api/v1/payments/status", headers=headers)
    assert status_response.status_code == 200
    assert status_response.json()["is_paid"] is True


def test_flutterwave_webhook_rejects_invalid_signature(client, monkeypatch):
    monkeypatch.setattr(settings, "FLUTTERWAVE_SECRET_HASH", "correct-secret")
    response = client.post(
        "/api/v1/payments/flutterwave/webhook",
        headers={"verif-hash": "incorrect-secret"},
        json={"event": "charge.completed", "data": {"id": 123}},
    )
    assert response.status_code == 401


def test_flutterwave_recurring_webhook_renews_subscription_once(
    client, db, monkeypatch
):
    from app.api.v1.endpoints import payments

    monkeypatch.setattr(settings, "FLUTTERWAVE_SECRET_KEY", "secret")
    monkeypatch.setattr(settings, "FLUTTERWAVE_SECRET_HASH", "webhook-secret")
    monkeypatch.setattr(settings, "FLUTTERWAVE_PLAN_ID", "123")
    email, _ = _create_account(client)

    async def fake_verify_transaction(transaction_id):
        assert transaction_id == "9002"
        return {
            "id": 9002,
            "tx_ref": "recurring-payment-ref",
            "status": "successful",
            "currency": "USD",
            "amount": "12.00",
            "payment_plan": 123,
            "customer": {"email": email},
        }

    monkeypatch.setattr(payments, "verify_transaction", fake_verify_transaction)
    event = {
        "event": "charge.completed",
        "data": {
            "id": 9002,
            "status": "successful",
            "payment_plan": 123,
        },
    }

    first = client.post(
        "/api/v1/payments/flutterwave/webhook",
        headers={"verif-hash": "webhook-secret"},
        json=event,
    )
    assert first.status_code == 200, first.text
    paid_until = db.query(User).filter(User.email == email).one().paid_until

    duplicate = client.post(
        "/api/v1/payments/flutterwave/webhook",
        headers={"verif-hash": "webhook-secret"},
        json=event,
    )
    assert duplicate.status_code == 200, duplicate.text
    assert db.query(User).filter(User.email == email).one().paid_until == paid_until
