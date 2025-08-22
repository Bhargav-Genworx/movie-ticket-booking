from typing import List, Optional
from datetime import datetime
from fastapi import HTTPException, status

# Reuse helper functions from existing implementation to avoid duplication
from app.routers.movies import normalize_movie, get_movie_details_with_relations  # type: ignore
from app.schemas.movie_schema import MovieCreate, MovieUpdate, MovieResponse


class MoviesController:
    async def get_all_movies(self, db) -> List[dict]:
        try:
            movies = await db.movies.find({}).to_list(length=None)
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
                detail="Server Error",
            )

    async def get_movie_by_id(self, movie_id: str, db) -> dict:
        try:
            movie_details = await get_movie_details_with_relations(movie_id, db)
            if not movie_details:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Movie not found",
                )
            return movie_details
        except HTTPException:
            raise
        except Exception as e:
            print(f"Error in get_movie_by_id: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Server Error",
            )

    async def create_movie(self, movie: MovieCreate, db) -> MovieResponse:
        existing_movie = await db.movies.find_one({"_id": movie.id})
        if existing_movie:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Movie ID already exists",
            )

        movie_dict = movie.model_dump(by_alias=True)
        genres = movie_dict.pop("genres", []) or []
        formats = movie_dict.pop("formats", []) or []
        categories = movie_dict.pop("categories", []) or []

        movie_dict["createdAt"] = movie_dict["updatedAt"] = datetime.utcnow()
        await db.movies.insert_one(movie_dict)

        if genres:
            await db.movie_genres.insert_many(
                [{"movie_id": movie_dict["_id"], "genre": g} for g in genres]
            )
        if formats:
            await db.movie_formats.insert_many(
                [{"movie_id": movie_dict["_id"], "format": f} for f in formats]
            )
        if categories:
            await db.movie_categories.insert_many(
                [{"movie_id": movie_dict["_id"], "category": c} for c in categories]
            )

        details = await get_movie_details_with_relations(movie_dict["_id"], db)
        if not details:
            return MovieResponse(**normalize_movie(movie_dict))
        return MovieResponse(**details)

    async def update_movie(self, movie_id: str, movie_update: MovieUpdate, db) -> MovieResponse:
        existing_movie = await db.movies.find_one({"_id": movie_id})
        if not existing_movie:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Movie not found",
            )

        raw_update = movie_update.dict(exclude_unset=True)
        genres = raw_update.pop("genres", None)
        if genres is None and "genre" in raw_update:
            genres = raw_update.pop("genre")
        formats = raw_update.pop("formats", None)
        if formats is None and "format" in raw_update:
            formats = raw_update.pop("format")
        categories = raw_update.pop("categories", None)
        if categories is None and "category" in raw_update:
            cat_val = raw_update.pop("category")
            categories = (
                cat_val if isinstance(cat_val, list) else ([cat_val] if cat_val is not None else None)
            )

        if raw_update:
            raw_update["updatedAt"] = datetime.utcnow()
            await db.movies.update_one({"_id": movie_id}, {"$set": raw_update})

        if genres is not None:
            await db.movie_genres.delete_many({"movie_id": movie_id})
            if isinstance(genres, list) and len(genres) > 0:
                await db.movie_genres.insert_many(
                    [{"movie_id": movie_id, "genre": g} for g in genres]
                )

        if formats is not None:
            await db.movie_formats.delete_many({"movie_id": movie_id})
            if isinstance(formats, list) and len(formats) > 0:
                await db.movie_formats.insert_many(
                    [{"movie_id": movie_id, "format": f} for f in formats]
                )

        if categories is not None:
            await db.movie_categories.delete_many({"movie_id": movie_id})
            if isinstance(categories, list) and len(categories) > 0:
                await db.movie_categories.insert_many(
                    [{"movie_id": movie_id, "category": c} for c in categories]
                )

        details = await get_movie_details_with_relations(movie_id, db)
        if not details:
            updated_movie = await db.movies.find_one({"_id": movie_id})
            return MovieResponse(**normalize_movie(updated_movie))
        return MovieResponse(**details)

    async def delete_movie(self, movie_id: str, db) -> dict:
        existing_movie = await db.movies.find_one({"_id": movie_id})
        if not existing_movie:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Movie not found",
            )
        try:
            await db.movie_genres.delete_many({"movie_id": movie_id})
            await db.movie_formats.delete_many({"movie_id": movie_id})
            await db.movie_categories.delete_many({"movie_id": movie_id})

            associated_shows = await db.shows.find({"movieId": movie_id}).to_list(length=None)
            if associated_shows:
                show_ids = [show["_id"] for show in associated_shows]
                await db.show_seats.delete_many({"showId": {"$in": show_ids}})
                await db.shows.delete_many({"movieId": movie_id})

            await db.movies.delete_one({"_id": movie_id})
            return {
                "message": "Movie removed successfully and associated data cleaned up",
                "deletedShows": len(associated_shows) if associated_shows else 0,
            }
        except Exception:
            await db.movies.update_one(
                {"_id": movie_id},
                {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}},
            )
            return {"message": "Movie marked as inactive"}

    async def search_movies(self, query: str, skip: int, limit: int, db) -> List[MovieResponse]:
        filter_query = {
            "isActive": True,
            "$or": [
                {"title": {"$regex": query, "$options": "i"}},
                {"cast": {"$regex": query, "$options": "i"}},
                {"director": {"$regex": query, "$options": "i"}},
            ],
        }
        cursor = db.movies.find(filter_query).skip(skip).limit(limit)
        movies = await cursor.to_list(length=limit)
        return [MovieResponse(**normalize_movie(movie)) for movie in movies]
