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
