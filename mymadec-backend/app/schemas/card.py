from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class CardCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    last4: str = Field(..., pattern=r"^\d{4}$")
    brand: Literal["visa", "mastercard", "amex", "other"] = "other"
    expiry_month: Optional[int] = Field(None, ge=1, le=12)
    expiry_year: Optional[int] = Field(None, ge=2000, le=2100)
    is_default: bool = True


class CardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    last4: str
    brand: str
    expiry_month: Optional[int] = None
    expiry_year: Optional[int] = None
    is_default: bool
    created_at: datetime
