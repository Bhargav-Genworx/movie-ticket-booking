from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

class MovieBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    poster: Optional[str] = None
    rating: Optional[str] = None  # e.g., 'U', 'UA', 'A'
    language: Optional[str] = None
    duration: Optional[str] = None  # e.g., '2h 46min'
    # Plural keys used by frontend/backend Node helpers
    genres: Optional[List[str]] = []
    formats: Optional[List[str]] = []  # e.g., ['2D', '3D', 'IMAX']
    categories: Optional[List[str]] = []
    # Singular keys kept for backward compatibility
    genre: Optional[List[str]] = []
    format: Optional[List[str]] = []
    category: Optional[str] = None  # e.g., 'Now Playing', 'Coming Soon'
    description: Optional[str] = None  # kept for backward compatibility
    synopsis: Optional[str] = None  # matches Node/Angular naming
    cast: Optional[List[str]] = []
    director: Optional[str] = None
    releaseDate: Optional[datetime] = None
    isActive: bool = Field(default=True)

class MovieCreate(MovieBase):
    id: str = Field(..., alias="_id")  # Custom ID like 'M001'
    # Arrays as sent by Angular during creation
    genres: Optional[List[str]] = []
    formats: Optional[List[str]] = []
    categories: Optional[List[str]] = []
    
    class Config:
        # Allow using field name 'id' in requests (Angular sends 'id')
        populate_by_name = True
        extra = 'ignore'  # ignore unexpected fields to prevent 422

class MovieUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    poster: Optional[str] = None
    rating: Optional[str] = None
    language: Optional[str] = None
    duration: Optional[str] = None
    # Accept both plural and singular keys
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

    class Config:
        extra = 'ignore'

class MovieResponse(MovieBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class MovieInDB(MovieBase):
    id: str = Field(alias="_id")
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    class Config:
        populate_by_name = True
