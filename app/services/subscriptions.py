from datetime import datetime, timezone

from app.models.user import User


def has_active_paid_access(user: User, now: datetime | None = None) -> bool:
    if not user.is_paid:
        return False
    if user.paid_until is None:
        return True

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    else:
        current_time = current_time.astimezone(timezone.utc)
    paid_until = user.paid_until
    if paid_until.tzinfo is None:
        paid_until = paid_until.replace(tzinfo=timezone.utc)
    return paid_until > current_time
