from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

class SeatInfo(BaseModel):
    seatId: str
    seatNumber: str
    price: float

class BookingBase(BaseModel):
    userId: str
    showId: str
    seats: List[SeatInfo]
    totalAmount: float = Field(..., gt=0)
    bookingDate: datetime = Field(default_factory=datetime.utcnow)
    status: str = Field(default="confirmed", pattern="^(confirmed|cancelled|pending)$")
    paymentStatus: str = Field(default="pending", pattern="^(pending|completed|failed|refunded)$")
    couponCode: Optional[str] = None
    discount: float = Field(default=0.0, ge=0)
    addOns: Optional[Dict[str, Any]] = {}  # snacks, parking, etc.
