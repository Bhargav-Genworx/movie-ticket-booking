from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime

class UserBase(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: str = Field(..., min_length=10, max_length=15)
    dob: Optional[datetime] = None  # Changed from dateOfBirth to match original
    role: str = Field(default="user", pattern="^(user|admin)$")
    is_verified: bool = Field(default=False)

class UserCreate(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    dob: Optional[datetime] = None
    role: str = Field(default="user", pattern="^(user|admin)$")

class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, min_length=10, max_length=15)
    dob: Optional[datetime] = None

class UserResponse(UserBase):
    _id: str  # Use _id directly to match Angular expectations
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class UserInDB(UserBase):
    id: str = Field(alias="_id")
    otp: Optional[str] = None
    otp_expiry: Optional[datetime] = None
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True

class OTPRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)

class OTPVerify(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    otp: str = Field(..., min_length=6, max_length=6)

class UserLogin(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    otp: str = Field(..., min_length=6, max_length=6)

class Token(BaseModel):
    token: str  # Changed from access_token to match Angular expectations
    user: UserResponse
