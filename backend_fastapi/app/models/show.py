from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, time

class ShowBase(BaseModel):
    movieId: str
    theatreId: str
    screenId: str
    showDate: datetime
    showTime: time
    price: float = Field(..., gt=0)
    isActive: bool = Field(default=True)

class ShowCreate(ShowBase):
    id: str = Field(..., alias="_id")  # Custom ID like 'S001'

class ShowUpdate(BaseModel):
    movieId: Optional[str] = None
    theatreId: Optional[str] = None
    screenId: Optional[str] = None
    showDate: Optional[datetime] = None
    showTime: Optional[time] = None
    price: Optional[float] = Field(None, gt=0)
    isActive: Optional[bool] = None

class ShowResponse(ShowBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
            time: lambda v: v.isoformat() if v else None
        }

class ShowInDB(ShowBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
