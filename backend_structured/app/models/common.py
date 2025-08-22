from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

# Banner models
class BannerBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    imageUrl: str = Field(..., min_length=1)
    linkUrl: Optional[str] = None
    description: Optional[str] = None
    isActive: bool = Field(default=True)
    displayOrder: int = Field(default=0)

# Category models
class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    isActive: bool = Field(default=True)

# Offer models
class OfferBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    code: str = Field(..., min_length=1, max_length=50)
    discountType: str = Field(..., pattern="^(percentage|fixed)$")
    discountValue: float = Field(..., gt=0)
    minOrderAmount: float = Field(default=0.0, ge=0)
    maxDiscountAmount: Optional[float] = Field(None, gt=0)
    validFrom: datetime
    validTo: datetime
    usageLimit: Optional[int] = Field(None, gt=0)
    usedCount: int = Field(default=0, ge=0)
    isActive: bool = Field(default=True)
    applicableMovies: List[str] = []  # movie IDs
    applicableTheatres: List[str] = []  # theatre IDs

# Payment models
class PaymentBase(BaseModel):
    bookingId: str
    userId: str
    amount: float = Field(..., gt=0)
    paymentMethod: str = Field(..., pattern="^(card|upi|netbanking|wallet)$")
    status: str = Field(default="pending", pattern="^(pending|completed|failed|refunded)$")
    transactionId: Optional[str] = None
    gatewayResponse: Optional[Dict[str, Any]] = {}
