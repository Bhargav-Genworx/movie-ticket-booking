from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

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

class TheatreCreate(TheatreBase):
    id: str = Field(..., alias="_id")  # Custom ID like 'T001'

class TheatreUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    address: Optional[str] = Field(None, min_length=1)
    city: Optional[str] = Field(None, min_length=1)
    state: Optional[str] = Field(None, min_length=1)
    pincode: Optional[str] = Field(None, min_length=5, max_length=10)
    phone: Optional[str] = None
    email: Optional[str] = None
    screens: Optional[List[ScreenBase]] = None
    amenities: Optional[List[str]] = None
    isActive: Optional[bool] = None

class TheatreResponse(TheatreBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class TheatreInDB(TheatreBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True

class ScreenCreate(ScreenBase):
    id: str = Field(..., alias="_id")
    theatreId: str

class ScreenResponse(ScreenBase):
    id: str = Field(alias="_id")
    theatreId: str
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }
