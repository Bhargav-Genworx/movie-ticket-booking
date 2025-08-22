from datetime import datetime
from typing import Any, Dict, List
from fastapi import HTTPException, status

try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None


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
    cat = await db.categories.find_one({
        "name": {"$regex": f"^{category_name}$", "$options": "i"},
        "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
    })
    cat_id = cat.get("_id") if cat else None
    cat_name = (cat.get("name") if cat else None) or category_name
    alias_names = _aliases_for(cat_name)

    ors: List[Dict[str, Any]] = []
    if cat_id is not None:
        ors.extend([
            {"category": cat_id},
            {"categories": cat_id},
            {"categoryId": cat_id},
            {"categoryIds": cat_id},
        ])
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


class CategoriesController:
    async def movie_categories_mapping(self, db):
        recent = await _movies_in_category(db, "recent")
        recommended = await _movies_in_category(db, "recommended")
        three_d = await _movies_in_category(db, "3d")
        return {"recent": recent, "recommended": recommended, "3d": three_d}

    async def list_categories(self, skip: int, limit: int, is_active: bool, db):
        filter_query = {"isActive": is_active}
        cursor = db.categories.find(filter_query).skip(skip).limit(limit).sort("name", 1)
        categories = await cursor.to_list(length=limit)
        return categories

    async def get_category(self, category_id: str, db):
        category = await db.categories.find_one(_id_query(category_id))
        if not category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
        return category

    async def create_category(self, category: Dict[str, Any], db):
        existing_category = await db.categories.find_one({"_id": category.get("id")})
        if existing_category:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category ID already exists")
        existing_name = await db.categories.find_one({"name": category.get("name")})
        if existing_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category name already exists")
        category_dict = dict(category)
        if category_dict.get("id") is not None:
            category_dict["_id"] = category_dict.pop("id")
        category_dict["createdAt"] = category_dict["updatedAt"] = datetime.utcnow()
        await db.categories.insert_one(category_dict)
        return category_dict

    async def update_category(self, category_id: str, category_update: Dict[str, Any], db):
        existing_category = await db.categories.find_one(_id_query(category_id))
        if not existing_category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="t found")
        if category_update.get("name"):
            existing_name = await db.categories.find_one({
                "name": category_update.get("name"),
                "_id": {"$ne": existing_category.get("_id")}
            })
            if existing_name:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category name already exists")
        update_data = {k: v for k, v in (category_update or {}).items() if v is not None}
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.categories.update_one(_id_query(category_id), {"$set": update_data})
        updated_category = await db.categories.find_one(_id_query(category_id))
        return updated_category

    async def delete_category(self, category_id: str, db):
        existing_category = await db.categories.find_one(_id_query(category_id))
        if not existing_category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
        movies_using_category = await db.movies.count_documents({"$or": [
            {"category": category_id},
            {"category": existing_category.get("_id")}
        ]})
        if movies_using_category > 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot delete category. It is being used by {movies_using_category} movies.")
        await db.categories.update_one(_id_query(category_id), {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}})
        return {"message": "Category deleted successfully"}

    async def add_movies_to_category(self, category_name: str, movie_ids: List[str], db):
        category = await db.categories.find_one({
            "name": {"$regex": f"^{category_name}$", "$options": "i"},
            "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
        })
        if not category:
            now = datetime.utcnow()
            new_doc = {"_id": category_name.strip().lower(), "name": category_name.strip(), "isActive": True, "createdAt": now, "updatedAt": now}
            await db.categories.insert_one(new_doc)
            category = new_doc
        if not movie_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No movie IDs provided")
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
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="None of the provided movie IDs were found")
        update_filter_in: List[Any] = list(valid_ids)
        if ObjectId is not None:
            for mid in valid_ids:
                try:
                    update_filter_in.append(ObjectId(mid))
                except Exception:
                    pass
        await db.movies.update_many({"_id": {"$in": update_filter_in}}, {"$set": {"category": category["_id"], "updatedAt": datetime.utcnow()}})
        cur = db.movies.find({"category": category["_id"]}, {"_id": 1})
        movies_in_cat = await cur.to_list(length=None)
        return [str(m["_id"]) for m in movies_in_cat]

    async def remove_movie_from_category(self, category_name: str, movie_id: str, db):
        category = await db.categories.find_one({
            "name": {"$regex": f"^{category_name}$", "$options": "i"},
            "$or": [{"isActive": True}, {"is_active": True}, {"isActive": {"$exists": False}}]
        })
        if not category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
        movie = await db.movies.find_one(_id_query(movie_id))
        if not movie:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found")
        if str(movie.get("category")) != str(category["_id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found in this category")
        await db.movies.update_one(_id_query(movie_id), {"$unset": {"category": ""}, "$set": {"updatedAt": datetime.utcnow()}})
        return {"message": "Movie removed from category successfully"}
