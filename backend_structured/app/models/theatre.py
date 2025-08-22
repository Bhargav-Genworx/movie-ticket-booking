from pydantic import BaseModel, Field
from typing import Optional, List

class ScreenBase(BaseModel):
    screenNumber: str = Field(..., min_length=1)
    capacity: int = Field(..., gt=0)
    screenType: str = Field(default="standard", pattern="^(standard|imax|dolby|4dx)$")
    isActive: bool = Field(default=True)

class TheatreBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    address: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1)
    state: str = Field(..., min_length=1)
    pincode: str = Field(..., min_length=5, max_length=10)
    phone: Optional[str] = None
    email: Optional[str] = None
    screens: List[ScreenBase] = []
    amenities: List[str] = []  # parking, food court, etc.
    isActive: bool = Field(default=True)
