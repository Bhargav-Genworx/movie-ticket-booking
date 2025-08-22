from datetime import datetime
from typing import Optional, List, Any, Dict
from fastapi import HTTPException, status
from bson import ObjectId

from app.schemas.theatre_schema import TheatreCreate, TheatreUpdate  # type: ignore


def _maybe_object_id(id_str: str):
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass
    return None


class TheatresController:
    async def get_all_theatres(self, skip: int, limit: int, city: Optional[str], is_active: bool, db):
        filter_query: Dict[str, Any] = {"$or": [{"is_active": is_active}, {"isActive": is_active}]}
        if city:
            filter_query = {
                "$and": [
                    filter_query,
                    {"$or": [
                        {"city": {"$regex": city, "$options": "i"}},
                        {"location": {"$regex": city, "$options": "i"}},
                    ]},
                ]
            }
        cursor = db.theatres.find(filter_query).skip(skip).limit(limit)
        theatres = await cursor.to_list(length=limit)
        populated = []
        for th in theatres:
            tid = th.get("_id")
            screen_query = {"$or": [{"theatre_id": tid}, {"theatre_id": str(tid)}]}
            screens = await db.screens.find(screen_query).to_list(length=None)
            th["_id"] = str(th.get("_id")) if th.get("_id") is not None else th.get("_id")
            th["screens"] = [{
                "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
                "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
                "name": s.get("name"),
            } for s in screens]
            populated.append(th)
        return populated

    async def get_theatre_by_id(self, theatre_id: str, db):
        maybe_oid = _maybe_object_id(theatre_id)
        theatre = await db.theatres.find_one({"$or": [{"_id": theatre_id}, {"_id": maybe_oid}]})
        if not theatre:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theatre not found")
        screen_query = {"$or": [{"theatre_id": theatre_id}, {"theatre_id": maybe_oid}]}
        screens = await db.screens.find(screen_query).to_list(length=None)
        theatre["_id"] = str(theatre.get("_id")) if theatre.get("_id") is not None else theatre.get("_id")
        theatre["screens"] = [{
            "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
            "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
            "name": s.get("name"),
        } for s in screens]
        return theatre

    async def create_theatre(self, theatre: TheatreCreate, db):
        existing_theatre = await db.theatres.find_one({"_id": theatre.id})
        if existing_theatre:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Theatre ID already exists")
        theatre_dict = theatre.dict()
        theatre_dict["createdAt"] = theatre_dict["updatedAt"] = datetime.utcnow()
        await db.theatres.insert_one(theatre_dict)
        return theatre_dict

    async def update_theatre(self, theatre_id: str, theatre_update: TheatreUpdate, db):
        existing_theatre = await db.theatres.find_one({"_id": theatre_id})
        if not existing_theatre:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theatre not found")
        update_data = theatre_update.dict(exclude_unset=True)
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.theatres.update_one({"_id": theatre_id}, {"$set": update_data})
        updated_theatre = await db.theatres.find_one({"_id": theatre_id})
        return updated_theatre

    async def delete_theatre(self, theatre_id: str, db):
        existing_theatre = await db.theatres.find_one({"_id": theatre_id})
        if not existing_theatre:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theatre not found")
        await db.theatres.update_one({"_id": theatre_id}, {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}})
        return {"message": "Theatre deleted successfully"}

    async def get_theatre_screens(self, theatre_id: str, db):
        maybe_oid = _maybe_object_id(theatre_id)
        theatre = await db.theatres.find_one({"$or": [{"_id": theatre_id}, {"_id": maybe_oid}]})
        if not theatre:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theatre not found")
        cursor = db.screens.find({"$or": [{"theatre_id": theatre_id}, {"theatre_id": maybe_oid}]})
        screens = await cursor.to_list(length=None)
        return [{
            "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
            "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
            "name": s.get("name"),
        } for s in screens]

    async def create_screen(self, theatre_id: str, payload: dict, db):
        theatre = await db.theatres.find_one({"_id": theatre_id})
        if not theatre:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theatre not found")
        name = (payload or {}).get("name")
        if not name or not isinstance(name, str):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Field 'name' is required")
        existing_screen = await db.screens.find_one({"theatre_id": theatre_id, "name": name})
        if existing_screen:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Screen with name '{name}' already exists in this theatre.")
        screen_doc = {"theatre_id": theatre_id, "name": name, "created_at": datetime.utcnow()}
        insert_result = await db.screens.insert_one(screen_doc)
        screen_id = insert_result.inserted_id

        def generate_standard_seat_layout():
            seats = []
            rows = "ABCDEFGHIJK"
            seats_per_row = 18
            for row_char in rows:
                seat_type = 'premium' if row_char == 'K' else 'normal'
                price_multiplier = 1.5 if row_char == 'K' else 1.0
                for j in range(1, seats_per_row + 1):
                    seats.append({
                        "seat_number": f"{row_char}{j}",
                        "seat_type": seat_type,
                        "price_multiplier": price_multiplier,
                    })
            return seats

        seat_template_id = f"template_screen_{name.replace(' ', '_').lower()}_{str(screen_id)}"
        seat_template_doc = {"_id": seat_template_id, "screen_id": screen_id, "seats": generate_standard_seat_layout()}
        try:
            await db.seat_templates.insert_one(seat_template_doc)
        except Exception:
            pass
        return {"_id": str(screen_id), "theatre_id": str(theatre_id), "name": name}

    async def get_theatre_cities(self, db):
        pipeline = [{"$match": {"isActive": True}}, {"$group": {"_id": "$city"}}, {"$sort": {"_id": 1}}]
        result = await db.theatres.aggregate(pipeline).to_list(length=None)
        cities = [item["_id"] for item in result]
        return {"cities": cities}
