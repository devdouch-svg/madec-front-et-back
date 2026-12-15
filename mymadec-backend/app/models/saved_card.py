from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.types import UtcDateTime
from app.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SavedCard(Base):
    """A payment card the buyer saved for display only.

    Only a label, the brand and the LAST FOUR digits are stored. The full card
    number, CVV and anything else never reach the server: a real card payment
    needs a payment gateway.
    """

    __tablename__ = "saved_cards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    last4: Mapped[str] = mapped_column(String(4), nullable=False)
    brand: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    expiry_month: Mapped[Optional[int]] = mapped_column(Integer)
    expiry_year: Mapped[Optional[int]] = mapped_column(Integer)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_now)
