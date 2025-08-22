from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime
try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.common_schema import (
    CategoryCreate, CategoryUpdate, CategoryResponse
)
from ..schemas.user_schema import UserInDB

router = APIRouter()

# -------- Helpers --------
def _id_query(id_str: str) -> Dict[str, Any]:
    ors = [{"_id": id_str}]
    if ObjectId is not None:
        try:
            ors.append({"_id": ObjectId(id_str)})
        except Exception:
            pass
    return {"$or": ors}
def _aliases_for(category_name: str) -> List[str]:
    name = category_name.strip().lower()
    if name == "recent":
        return ["recent", "recent releases", "recent-release", "recent_releases", "new", "new releases"]
    if name == "recommended":
        return ["recommended", "recommendations", "featured", "top picks", "top-picks"]
    if name in ("3d", "3D"):
        return ["3d", "3D", "3 d", "3-d", "3d releases", "3D releases"]
    return [category_name]

async def _movies_in_category(db, category_name: str) -> List[str]:
    # Try to find an active category doc by name (support isActive/is_active)
    cat = await db.categories.find_one({
        "name": {"$regex": f"^{category_name}$", "$options": "i"},
        "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
    })
    cat_id = cat.get("_id") if cat else None
    # Prefer exact stored name; fallback to requested
    cat_name = (cat.get("name") if cat else None) or category_name
    alias_names = _aliases_for(cat_name)

    # Build flexible movie linkage query even if category doc is missing
    ors: List[Dict[str, Any]] = []
    if cat_id is not None:
        ors.extend([
            {"category": cat_id},
            {"categories": cat_id},
            {"categoryId": cat_id},
            {"categoryIds": cat_id},
        ])
    # Always include name-based matches with aliases
    for n in alias_names:
        ors.extend([
            {"category": {"$regex": f"^{n}$", "$options": "i"}},
            {"categories": {"$regex": f"^{n}$", "$options": "i"}},
            {"categoryName": {"$regex": f"^{n}$", "$options": "i"}},
            {"categoryNames": {"$regex": f"^{n}$", "$options": "i"}},
        ])
    cur = db.movies.find({"$or": ors}, {"_id": 1})
    docs = await cur.to_list(length=None)
    return [str(d["_id"]) for d in docs]

@router.get("/")
@router.get("")
async def get_movie_categories_mapping(
    db = Depends(get_database)
):
    """Return mapping object expected by Angular admin UI for movie categories.
    Shape: { recent: [movieIds], recommended: [movieIds], '3d': [movieIds] }
    """
    recent = await _movies_in_category(db, "recent")
    recommended = await _movies_in_category(db, "recommended")
    three_d = await _movies_in_category(db, "3d")
    return {"recent": recent, "recommended": recommended, "3d": three_d}

@router.get("/all", response_model=List[CategoryResponse])
async def get_all_categories(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    is_active: bool = True,
    db = Depends(get_database)
):
    """Get all categories (list)."""
    filter_query = {"isActive": is_active}
    cursor = db.categories.find(filter_query).skip(skip).limit(limit).sort("name", 1)
    categories = await cursor.to_list(length=limit)
    return [CategoryResponse(**category) for category in categories]

@router.get("/{category_id}", response_model=CategoryResponse)
async def get_category_by_id(category_id: str, db = Depends(get_database)):
    """Get category by ID"""
    category = await db.categories.find_one(_id_query(category_id))
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )
    
    return CategoryResponse(**category)

@router.post("/", response_model=CategoryResponse)
async def create_category(
    category: CategoryCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new category (Admin only)"""
    # Check if category ID already exists
    existing_category = await db.categories.find_one({"_id": category.id})
    if existing_category:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Category ID already exists"
        )
    
    # Check if category name already exists
    existing_name = await db.categories.find_one({"name": category.name})
    if existing_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Category name already exists"
        )
    
    # Create category document
    category_dict = category.dict()
    category_dict["createdAt"] = category_dict["updatedAt"] = datetime.utcnow()
    
    # Insert category
    await db.categories.insert_one(category_dict)
    
    return CategoryResponse(**category_dict)

@router.put("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: str,
    category_update: CategoryUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update category (Admin only)"""
    # Check if category exists
    existing_category = await db.categories.find_one(_id_query(category_id))
    if not existing_category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="t found"
        )
    
    # Check if new name conflicts with existing category
    if category_update.name:
        existing_name = await db.categories.find_one({
            "name": category_update.name,
            "_id": {"$ne": existing_category.get("_id")}
        })
        if existing_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Category name already exists"
            )
    
    # Update category
    update_data = category_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.categories.update_one(_id_query(category_id), {"$set": update_data})
    
    # Return updated category
    updated_category = await db.categories.find_one(_id_query(category_id))
    return CategoryResponse(**updated_category)

@router.delete("/{category_id}")
async def delete_category(
    category_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete category (Admin only)"""
    # Check if category exists
    existing_category = await db.categories.find_one(_id_query(category_id))
    if not existing_category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )
    
    # Check if category is being used by any movies
    movies_using_category = await db.movies.count_documents({"$or": [
        {"category": category_id},
        {"category": existing_category.get("_id")}
    ]})
    if movies_using_category > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot delete category. It is being used by {movies_using_category} movies."
        )
    
    # Soft delete - mark as inactive
    await db.categories.update_one(_id_query(category_id), {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}})
    
    return {"message": "Category deleted successfully"}

# ------- Additional endpoints for Node parity (by categoryName) -------

class AddMoviesToCategoryRequest(BaseModel):
    movieIds: List[str]

@router.post("/{category_name}", response_model=List[str])
async def add_movies_to_category(
    category_name: str,
    payload: AddMoviesToCategoryRequest,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Add movies to a specific category by name (Admin only).
    Mirrors Node route: POST /api/categories/:categoryName
    Returns the list of movie IDs currently in this category.
    """
    # Find category by name (case-insensitive), treat isActive/is_active/missing as active
    category = await db.categories.find_one({
        "name": {"$regex": f"^{category_name}$", "$options": "i"},
        "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
    })
    if not category:
        # Auto-create missing category to match Node/Angular admin expectations
        now = datetime.utcnow()
        new_doc = {
            "_id": category_name.strip().lower(),
            "name": category_name.strip(),
            "isActive": True,
            "createdAt": now,
            "updatedAt": now
        }
        await db.categories.insert_one(new_doc)
        category = new_doc

    # Validate movie IDs exist
    movie_ids = payload.movieIds or []
    if not movie_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No movie IDs provided"
        )

    # Build $in list that supports both string IDs and ObjectIds
    in_list: List[Any] = list(movie_ids)
    if ObjectId is not None:
        for mid in movie_ids:
            try:
                in_list.append(ObjectId(mid))
            except Exception:
                pass
    existing_movies_cursor = db.movies.find({"_id": {"$in": in_list}}, {"_id": 1})
    existing_movies = await existing_movies_cursor.to_list(length=len(movie_ids))
    existing_ids = {str(m["_id"]) for m in existing_movies}
    valid_ids = [mid for mid in movie_ids if str(mid) in existing_ids]
    if not valid_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="None of the provided movie IDs were found"
        )

    # Assign category to movies (single-category model)
    # Update by supporting both string and ObjectId forms in filter
    update_filter_in: List[Any] = list(valid_ids)
    if ObjectId is not None:
        for mid in valid_ids:
            try:
                update_filter_in.append(ObjectId(mid))
            except Exception:
                pass
    await db.movies.update_many(
        {"_id": {"$in": update_filter_in}},
        {"$set": {"category": category["_id"], "updatedAt": datetime.utcnow()}}
    )

    # Return current list of movies in this category (as string IDs)
    cur = db.movies.find({"category": category["_id"]}, {"_id": 1})
    movies_in_cat = await cur.to_list(length=None)
    return [str(m["_id"]) for m in movies_in_cat]

@router.delete("/{category_name}/movies/{movie_id}")
async def remove_movie_from_category(
    category_name: str,
    movie_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Remove a movie from a specific category by name (Admin only).
    Mirrors Node route: DELETE /api/categories/:categoryName/movies/:movieId
    """
    # Find category by name (case-insensitive), treat isActive/is_active/missing as active
    category = await db.categories.find_one({
        "name": {"$regex": f"^{category_name}$", "$options": "i"},
        "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
    })
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )

    # Ensure movie exists and currently linked to this category
    movie = await db.movies.find_one(_id_query(movie_id))
    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )

    # Compare IDs robustly across string/ObjectId types
    if str(movie.get("category")) != str(category["_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found in this category"
        )

    # Unset the category
    await db.movies.update_one(
        _id_query(movie_id),
        {"$unset": {"category": ""}, "$set": {"updatedAt": datetime.utcnow()}}
    )

    return {"message": "Movie removed from category successfully"}
