from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from datetime import datetime
from bson import ObjectId

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.movie_schema import (
    MovieCreate, MovieUpdate, MovieResponse
)
from ..schemas.user_schema import UserInDB

router = APIRouter()

def normalize_movie(movie: dict) -> dict:
    """Normalize MongoDB movie document to match Pydantic expectations.
    - Convert ObjectId _id to string
    """
    if not movie:
        return movie
    _id = movie.get("_id")
    if isinstance(_id, ObjectId):
        movie = {**movie, "_id": str(_id)}
    return movie

async def get_movie_details_with_relations(movie_id: str, db) -> Optional[dict]:
    """Helper to get movie details with genres/formats/categories (equivalent to Node.js getMovieDetailsWithRelations)"""
    try:
        movie = await db.movies.find_one({"_id": movie_id})
        if not movie:
            return None
        
        # Fetch related data from separate collections (following Node.js pattern)
        genres_cursor = db.movie_genres.find({"movie_id": movie_id}, {"genre": 1, "_id": 0})
        formats_cursor = db.movie_formats.find({"movie_id": movie_id}, {"format": 1, "_id": 0})
        categories_cursor = db.movie_categories.find({"movie_id": movie_id}, {"category": 1, "_id": 0})
        
        genres = await genres_cursor.to_list(length=None)
        formats = await formats_cursor.to_list(length=None)
        categories = await categories_cursor.to_list(length=None)
        
        # Convert to plain JavaScript object equivalent and attach related data
        movie_with_relations = {
            **movie,
            "genre": [g["genre"] for g in genres],  # Attach genres as array of strings
            "formats": [f["format"] for f in formats],  # Attach formats as array of strings
            "categories": [c["category"] for c in categories]  # Attach categories as array of strings
        }
        
        return normalize_movie(movie_with_relations)
        
    except Exception as e:
        print(f"Error in get_movie_details_with_relations: {str(e)}")
        return None

@router.get("/")
@router.get("")
async def get_all_movies(
    db = Depends(get_database)
):
    """Get all movies (with genres, formats, categories) - equivalent to Node.js getAllMovies"""
    try:
        # Fetch all movie documents
        movies = await db.movies.find({}).to_list(length=None)
        
        # For each movie, fetch its related genres, formats, and categories using the helper
        movies_with_details = []
        for movie in movies:
            movie_details = await get_movie_details_with_relations(movie["_id"], db)
            if movie_details:
                movies_with_details.append(movie_details)
        
        return movies_with_details
        
    except Exception as e:
        print(f"Error in get_all_movies: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.get("/{movie_id}")
async def get_movie_by_id(movie_id: str, db = Depends(get_database)):
    """Get single movie by ID (with genres, formats, categories) - equivalent to Node.js getMovieById"""
    try:
        movie_details = await get_movie_details_with_relations(movie_id, db)
        if not movie_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Movie not found"
            )
        
        return movie_details
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in get_movie_by_id: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.post("", response_model=MovieResponse)
@router.post("/", response_model=MovieResponse)
async def create_movie(
    movie: MovieCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new movie (Admin only)"""
    # Check if movie ID already exists
    existing_movie = await db.movies.find_one({"_id": movie.id})
    if existing_movie:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Movie ID already exists"
        )
    
    # Prepare core movie document (exclude relation arrays to mimic Node storage)
    movie_dict = movie.model_dump(by_alias=True)
    genres = movie_dict.pop("genres", []) or []
    formats = movie_dict.pop("formats", []) or []
    categories = movie_dict.pop("categories", []) or []

    movie_dict["createdAt"] = movie_dict["updatedAt"] = datetime.utcnow()

    # Insert core movie document
    await db.movies.insert_one(movie_dict)

    # Insert related collections similar to Node.js controller
    if genres:
        await db.movie_genres.insert_many([
            {"movie_id": movie_dict["_id"], "genre": g} for g in genres
        ])
    if formats:
        await db.movie_formats.insert_many([
            {"movie_id": movie_dict["_id"], "format": f} for f in formats
        ])
    if categories:
        await db.movie_categories.insert_many([
            {"movie_id": movie_dict["_id"], "category": c} for c in categories
        ])

    # Return movie with relations populated
    details = await get_movie_details_with_relations(movie_dict["_id"], db)
    if not details:
        # Fallback to core doc if relation fetch fails
        return MovieResponse(**normalize_movie(movie_dict))
    return MovieResponse(**details)

@router.put("/{movie_id}", response_model=MovieResponse)
async def update_movie(
    movie_id: str,
    movie_update: MovieUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update movie (Admin only)"""
    # Check if movie exists
    existing_movie = await db.movies.find_one({"_id": movie_id})
    if not existing_movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )
    
    # Prepare update data and relation arrays
    raw_update = movie_update.dict(exclude_unset=True)
    # Prefer plural fields; fallback to singular for backward compatibility
    genres = raw_update.pop("genres", None)
    if genres is None and "genre" in raw_update:
        genres = raw_update.pop("genre")
    formats = raw_update.pop("formats", None)
    if formats is None and "format" in raw_update:
        formats = raw_update.pop("format")
    categories = raw_update.pop("categories", None)
    if categories is None and "category" in raw_update:
        # category may arrive as a single string; normalize to list if needed
        cat_val = raw_update.pop("category")
        categories = cat_val if isinstance(cat_val, list) else ([cat_val] if cat_val is not None else None)

    # Update core movie fields
    if raw_update:
        raw_update["updatedAt"] = datetime.utcnow()
        await db.movies.update_one({"_id": movie_id}, {"$set": raw_update})

    # Update relations: delete existing then insert new if provided
    if genres is not None:
        await db.movie_genres.delete_many({"movie_id": movie_id})
        if isinstance(genres, list) and len(genres) > 0:
            await db.movie_genres.insert_many([
                {"movie_id": movie_id, "genre": g} for g in genres
            ])

    if formats is not None:
        await db.movie_formats.delete_many({"movie_id": movie_id})
        if isinstance(formats, list) and len(formats) > 0:
            await db.movie_formats.insert_many([
                {"movie_id": movie_id, "format": f} for f in formats
            ])

    if categories is not None:
        await db.movie_categories.delete_many({"movie_id": movie_id})
        if isinstance(categories, list) and len(categories) > 0:
            await db.movie_categories.insert_many([
                {"movie_id": movie_id, "category": c} for c in categories
            ])

    # Return updated movie with relations populated
    details = await get_movie_details_with_relations(movie_id, db)
    if not details:
        # Fallback to core movie doc if relation fetch fails
        updated_movie = await db.movies.find_one({"_id": movie_id})
        return MovieResponse(**normalize_movie(updated_movie))
    return MovieResponse(**details)

@router.delete("/{movie_id}")
async def delete_movie(
    movie_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete movie and all associated data (Admin only)"""
    # Check if movie exists
    existing_movie = await db.movies.find_one({"_id": movie_id})
    if not existing_movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )
    
    try:
        # Delete associated genres, formats, and categories
        await db.movie_genres.delete_many({"movie_id": movie_id})
        await db.movie_formats.delete_many({"movie_id": movie_id})
        await db.movie_categories.delete_many({"movie_id": movie_id})
        
        # Get all shows associated with this movie
        associated_shows = await db.shows.find({"movieId": movie_id}).to_list(length=None)
        
        # Delete associated show seats and shows
        if associated_shows:
            show_ids = [show["_id"] for show in associated_shows]
            await db.show_seats.delete_many({"showId": {"$in": show_ids}})
            await db.shows.delete_many({"movieId": movie_id})
        
        # Delete the movie itself
        await db.movies.delete_one({"_id": movie_id})
        
        return {
            "message": "Movie removed successfully and associated data cleaned up",
            "deletedShows": len(associated_shows) if associated_shows else 0
        }
    except Exception as e:
        # Fallback to soft delete if cascade delete fails
        await db.movies.update_one(
            {"_id": movie_id},
            {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}}
        )
        return {"message": "Movie marked as inactive"}

@router.get("/search/{query}", response_model=List[MovieResponse])
async def search_movies(
    query: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    db = Depends(get_database)
):
    """Search movies by title"""
    filter_query = {
        "isActive": True,
        "$or": [
            {"title": {"$regex": query, "$options": "i"}},
            {"cast": {"$regex": query, "$options": "i"}},
            {"director": {"$regex": query, "$options": "i"}}
        ]
    }
    
    cursor = db.movies.find(filter_query).skip(skip).limit(limit)
    movies = await cursor.to_list(length=limit)
    
    return [MovieResponse(**normalize_movie(movie)) for movie in movies]
