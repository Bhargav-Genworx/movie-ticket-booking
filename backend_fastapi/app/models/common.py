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

class BannerCreate(BannerBase):
    id: str = Field(..., alias="_id")

class BannerUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    imageUrl: Optional[str] = Field(None, min_length=1)
    linkUrl: Optional[str] = None
    description: Optional[str] = None
    isActive: Optional[bool] = None
    displayOrder: Optional[int] = None

class BannerResponse(BannerBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

# Category models
class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    isActive: bool = Field(default=True)

class CategoryCreate(CategoryBase):
    id: str = Field(..., alias="_id")

class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    isActive: Optional[bool] = None

class CategoryResponse(CategoryBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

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

class OfferCreate(OfferBase):
    id: str = Field(..., alias="_id")

class OfferUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    code: Optional[str] = Field(None, min_length=1, max_length=50)
    discountType: Optional[str] = Field(None, pattern="^(percentage|fixed)$")
    discountValue: Optional[float] = Field(None, gt=0)
    minOrderAmount: Optional[float] = Field(None, ge=0)
    maxDiscountAmount: Optional[float] = Field(None, gt=0)
    validFrom: Optional[datetime] = None
    validTo: Optional[datetime] = None
    usageLimit: Optional[int] = Field(None, gt=0)
    usedCount: Optional[int] = Field(None, ge=0)
    isActive: Optional[bool] = None
    applicableMovies: Optional[List[str]] = None
    applicableTheatres: Optional[List[str]] = None

class OfferResponse(OfferBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

# Payment models
class PaymentBase(BaseModel):
    bookingId: str
    userId: str
    amount: float = Field(..., gt=0)
    paymentMethod: str = Field(..., pattern="^(card|upi|netbanking|wallet)$")
    status: str = Field(default="pending", pattern="^(pending|completed|failed|refunded)$")
    transactionId: Optional[str] = None
    gatewayResponse: Optional[Dict[str, Any]] = {}

class PaymentCreate(PaymentBase):
    id: str = Field(..., alias="_id")

class PaymentUpdate(BaseModel):
    status: Optional[str] = Field(None, pattern="^(pending|completed|failed|refunded)$")
    transactionId: Optional[str] = None
    gatewayResponse: Optional[Dict[str, Any]] = None

class PaymentResponse(PaymentBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }
