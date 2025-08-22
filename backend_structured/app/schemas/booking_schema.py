# Re-export booking schemas from existing models
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class SeatInfo(BaseModel):
    seatId: str
    seatNumber: str
    price: float


class BookingCreate(BaseModel):
    userId: str
    showId: str
    seats: List[SeatInfo]
    totalAmount: float = Field(..., gt=0)
    bookingDate: datetime = Field(default_factory=datetime.utcnow)
    status: str = Field(default="confirmed", pattern="^(confirmed|cancelled|pending)$")
    paymentStatus: str = Field(default="pending", pattern="^(pending|completed|failed|refunded)$")
    couponCode: Optional[str] = None
    discount: float = Field(default=0.0, ge=0)
    addOns: Optional[Dict[str, Any]] = {}
    id: str = Field(..., alias="_id")


class BookingUpdate(BaseModel):
    status: Optional[str] = Field(None, pattern="^(confirmed|cancelled|pending)$")
    paymentStatus: Optional[str] = Field(None, pattern="^(pending|completed|failed|refunded)$")
    totalAmount: Optional[float] = Field(None, gt=0)
    discount: Optional[float] = Field(None, ge=0)
    addOns: Optional[Dict[str, Any]] = None


class BookingResponse(BaseModel):
    id: str = Field(alias="_id")
    userId: str
    showId: str
    seats: List[SeatInfo]
    totalAmount: float
    bookingDate: datetime
    status: str
    paymentStatus: str
    couponCode: Optional[str] = None
    discount: float = 0.0
    addOns: Optional[Dict[str, Any]] = {}
    qrCode: Optional[str] = None
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}


class BookingInDB(BaseModel):
    id: str = Field(alias="_id")
    userId: str
    showId: str
    seats: List[SeatInfo]
    totalAmount: float
    bookingDate: datetime
    status: str
    paymentStatus: str
    couponCode: Optional[str] = None
    discount: float = 0.0
    addOns: Optional[Dict[str, Any]] = {}
    qrCode: Optional[str] = None
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}
