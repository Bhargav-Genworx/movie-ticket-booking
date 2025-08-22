from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

class SeatBase(BaseModel):
    seatNumber: str = Field(..., min_length=1)
    row: str = Field(..., min_length=1)
    column: int = Field(..., gt=0)
    seatType: str = Field(default="regular", pattern="^(regular|premium|vip)$")
    price: float = Field(..., gt=0)
    isAvailable: bool = Field(default=True)
    isBlocked: bool = Field(default=False)

class ShowSeatBase(BaseModel):
    showId: str
    seatId: str
    seatNumber: str
    row: Optional[str] = None
    column: Optional[int] = None
    isBooked: bool = Field(default=False)
    isBlocked: bool = Field(default=False)
    bookedBy: Optional[str] = None  # userId
    bookingId: Optional[str] = None
    price: float = Field(..., gt=0)

class SeatTemplateBase(BaseModel):
    screenId: str
    totalSeats: int = Field(..., gt=0)
    rows: int = Field(..., gt=0)
    seatsPerRow: int = Field(..., gt=0)
    seatLayout: List[List[dict]]  # 2D array representing seat layout

class SeatOperationBase(BaseModel):
    showId: str
    seatIds: List[str]
    operation: str = Field(..., pattern="^(block|unblock|book|cancel)$")
    performedBy: str  # userId
    reason: Optional[str] = None

# Response models
class SeatResponse(SeatBase):
    id: str = Field(alias="_id")
    screenId: str
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class ShowSeatResponse(ShowSeatBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class SeatTemplateResponse(SeatTemplateBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

# Create models
class SeatCreate(SeatBase):
    id: str = Field(..., alias="_id")
    screenId: str

class ShowSeatCreate(ShowSeatBase):
    id: str = Field(..., alias="_id")

class SeatTemplateCreate(SeatTemplateBase):
    id: str = Field(..., alias="_id")

class SeatOperationCreate(SeatOperationBase):
    id: str = Field(..., alias="_id")

# Update models
class SeatUpdate(BaseModel):
    seatNumber: Optional[str] = Field(None, min_length=1)
    row: Optional[str] = Field(None, min_length=1)
    column: Optional[int] = Field(None, gt=0)
    seatType: Optional[str] = Field(None, pattern="^(regular|premium|vip)$")
    price: Optional[float] = Field(None, gt=0)
    isAvailable: Optional[bool] = None
    isBlocked: Optional[bool] = None

class ShowSeatUpdate(BaseModel):
    isBooked: Optional[bool] = None
    isBlocked: Optional[bool] = None
    bookedBy: Optional[str] = None
    bookingId: Optional[str] = None
    price: Optional[float] = Field(None, gt=0)
