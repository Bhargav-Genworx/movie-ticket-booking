# Re-export movie schemas from existing models
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class MovieBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    poster: Optional[str] = None
    rating: Optional[str] = None
    language: Optional[str] = None
    duration: Optional[str] = None
    genres: Optional[List[str]] = []
    formats: Optional[List[str]] = []
    categories: Optional[List[str]] = []
    genre: Optional[List[str]] = []
    format: Optional[List[str]] = []
    category: Optional[str] = None
    description: Optional[str] = None
    synopsis: Optional[str] = None
    cast: Optional[List[str]] = []
    director: Optional[str] = None
    releaseDate: Optional[datetime] = None
    isActive: bool = Field(default=True)


class MovieCreate(MovieBase):
    id: str = Field(..., alias="_id")
    
    class Config:
        # Allow clients to send either "id" or "_id"
        populate_by_name = True


class MovieUpdate(BaseModel):
    title: Optional[str] = None
    poster: Optional[str] = None
    rating: Optional[str] = None
    language: Optional[str] = None
    duration: Optional[str] = None
    genres: Optional[List[str]] = None
    formats: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    genre: Optional[List[str]] = None
    format: Optional[List[str]] = None
    category: Optional[str] = None
    description: Optional[str] = None
    synopsis: Optional[str] = None
    cast: Optional[List[str]] = None
    director: Optional[str] = None
    releaseDate: Optional[datetime] = None
    isActive: Optional[bool] = None


class MovieResponse(MovieBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }
