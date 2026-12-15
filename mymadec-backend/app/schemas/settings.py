from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class CashFeeRateResponse(BaseModel):
    """The espèces (cash) fee rate, as a fraction (0.25 == 25 %)."""

    rate: float


class CashFeeRateUpdate(BaseModel):
    # 0 disables the fee; upper bound guards against a fat-fingered 25 (= 2500 %).
    rate: float = Field(..., ge=0, le=1)


class DefaultPlafondResponse(BaseModel):
    """Default monthly plafond applied to new acheteurs. None = unlimited."""

    plafond_mensuel: Optional[float] = None


class DefaultPlafondUpdate(BaseModel):
    plafond_mensuel: Optional[float] = Field(None, ge=0)


class AppUpdateResponse(BaseModel):
    """What the mobile app checks at startup. 0.0.0 = no update requested."""

    min_version: str = "0.0.0"
    latest_version: str = "0.0.0"
    force_update: bool = False
    message_fr: str = ""
    message_ar: str = ""
    play_store_url: str = ""
    app_store_url: str = ""


class AppUpdateUpdate(BaseModel):
    min_version: Optional[str] = Field(None, pattern=r"^\d+(\.\d+){0,2}$")
    latest_version: Optional[str] = Field(None, pattern=r"^\d+(\.\d+){0,2}$")
    force_update: Optional[bool] = None
    message_fr: Optional[str] = Field(None, max_length=250)
    message_ar: Optional[str] = Field(None, max_length=250)
    play_store_url: Optional[str] = Field(None, max_length=250, pattern=r"^(https?://\S+)?$")
    app_store_url: Optional[str] = Field(None, max_length=250, pattern=r"^(https?://\S+)?$")
