"""Payment and admin schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from models.common import PaymentStatus, UserRole


class CreateOrderRequest(BaseModel):
    tournament_id: str
    team_id: str
    idempotency_key: str = Field(min_length=4, max_length=128)


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class PaymentPublic(BaseModel):
    id: str
    user_id: str
    team_id: str
    tournament_id: str
    razorpay_order_id: str
    razorpay_payment_id: str | None = None
    amount: int
    status: PaymentStatus
    idempotency_key: str
    created_at: datetime


class AdminUserPatchRequest(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


class RefundRequest(BaseModel):
    payment_id: str
    reason: str = Field(default="Tournament cancelled", max_length=500)


class AuditLogPublic(BaseModel):
    id: str
    actor_id: str
    action: str
    entity: str
    entity_id: str
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    created_at: datetime
