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
