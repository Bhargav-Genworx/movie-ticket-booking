from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from typing import List, Optional
from datetime import datetime
from bson import ObjectId

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.theatre_schema import (
    TheatreCreate, TheatreUpdate, TheatreResponse,
    ScreenCreate, ScreenResponse
)
from ..schemas.user_schema import UserInDB

router = APIRouter()

def _maybe_object_id(id_str: str):
    """Return ObjectId(id_str) if id_str is a valid 24-hex, else None."""
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass
    return None

@router.get("/")
@router.get("")
async def get_all_theatres(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    city: Optional[str] = None,
    is_active: bool = True,
    db = Depends(get_database)
):
    """Get all theatres with optional filtering and populated screens (Node parity)."""
    # Support both isActive (camel) and is_active (snake) flags in DB
    filter_query = {"$or": [{"is_active": is_active}, {"isActive": is_active}]}

    if city:
        # Some DBs might use 'city', others 'location' (Node uses 'location' as free-form string)
        filter_query = {
            "$and": [
                filter_query,
                {"$or": [
                    {"city": {"$regex": city, "$options": "i"}},
                    {"location": {"$regex": city, "$options": "i"}}
                ]}
            ]
        }

    cursor = db.theatres.find(filter_query).skip(skip).limit(limit)
    theatres = await cursor.to_list(length=limit)

    # Populate screens for each theatre using snake_case 'theatre_id'
    populated = []
    for th in theatres:
        tid = th.get("_id")
        # Match screens where theatre_id equals either raw tid or its string form
        screen_query = {"$or": [{"theatre_id": tid}, {"theatre_id": str(tid)}]}
        screens = await db.screens.find(screen_query).to_list(length=None)
        # Shape screens for Angular: { _id, theatre_id, name }
        th["_id"] = str(th.get("_id")) if th.get("_id") is not None else th.get("_id")
        th["screens"] = [{
            "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
            "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
            "name": s.get("name")
        } for s in screens]
        populated.append(th)

    return populated

@router.get("/{theatre_id}")
async def get_theatre_by_id(theatre_id: str, db = Depends(get_database)):
    """Get theatre by ID with populated screens (Node parity)."""
    maybe_oid = _maybe_object_id(theatre_id)
    theatre = await db.theatres.find_one({"$or": [{"_id": theatre_id}, {"_id": maybe_oid}]})
    if not theatre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theatre not found"
        )

    screen_query = {"$or": [{"theatre_id": theatre_id}, {"theatre_id": maybe_oid}]}
    screens = await db.screens.find(screen_query).to_list(length=None)
    theatre["_id"] = str(theatre.get("_id")) if theatre.get("_id") is not None else theatre.get("_id")
    theatre["screens"] = [{
        "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
        "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
        "name": s.get("name")
    } for s in screens]

    return theatre

@router.post("/")
async def create_theatre(
    theatre: TheatreCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new theatre (Admin only)"""
    # Check if theatre ID already exists
    existing_theatre = await db.theatres.find_one({"_id": theatre.id})
    if existing_theatre:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Theatre ID already exists"
        )
    
    # Create theatre document
    theatre_dict = theatre.dict()
    theatre_dict["createdAt"] = theatre_dict["updatedAt"] = datetime.utcnow()
    
    # Insert theatre
    await db.theatres.insert_one(theatre_dict)
    
    return theatre_dict

@router.put("/{theatre_id}")
async def update_theatre(
    theatre_id: str,
    theatre_update: TheatreUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update theatre (Admin only)"""
    # Check if theatre exists
    existing_theatre = await db.theatres.find_one({"_id": theatre_id})
    if not existing_theatre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theatre not found"
        )
    
    # Update theatre
    update_data = theatre_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.theatres.update_one(
            {"_id": theatre_id},
            {"$set": update_data}
        )
    
    # Return updated theatre
    updated_theatre = await db.theatres.find_one({"_id": theatre_id})
    return updated_theatre

@router.delete("/{theatre_id}")
async def delete_theatre(
    theatre_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete theatre (Admin only)"""
    # Check if theatre exists
    existing_theatre = await db.theatres.find_one({"_id": theatre_id})
    if not existing_theatre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theatre not found"
        )
    
    # Soft delete - mark as inactive
    await db.theatres.update_one(
        {"_id": theatre_id},
        {"$set": {"isActive": False, "updatedAt": datetime.utcnow()}}
    )
    
    return {"message": "Theatre deleted successfully"}

@router.get("/{theatre_id}/screens")
async def get_theatre_screens(
    theatre_id: str,
    db = Depends(get_database)
):
    """Get all screens for a theatre"""
    # Verify theatre exists
    maybe_oid = _maybe_object_id(theatre_id)
    theatre = await db.theatres.find_one({"$or": [{"_id": theatre_id}, {"_id": maybe_oid}]})
    if not theatre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theatre not found"
        )
    
    cursor = db.screens.find({"$or": [{"theatre_id": theatre_id}, {"theatre_id": maybe_oid}]})
    screens = await cursor.to_list(length=None)

    return [{
        "_id": str(s.get("_id")) if s.get("_id") is not None else s.get("_id"),
        "theatre_id": str(s.get("theatre_id")) if s.get("theatre_id") is not None else s.get("theatre_id"),
        "name": s.get("name")
    } for s in screens]

@router.post("/{theatre_id}/screens")
async def create_screen(
    theatre_id: str,
    payload: dict = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new screen for a theatre (Admin only)"""
    # Verify theatre exists
    theatre = await db.theatres.find_one({"_id": theatre_id})
    if not theatre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Theatre not found"
        )
    
    name = (payload or {}).get("name")
    if not name or not isinstance(name, str):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Field 'name' is required")

    # Ensure unique screen name within theatre
    existing_screen = await db.screens.find_one({"theatre_id": theatre_id, "name": name})
    if existing_screen:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Screen with name '{name}' already exists in this theatre.")

    # Create screen document (Mongo will generate _id)
    screen_doc = {
        "theatre_id": theatre_id,
        "name": name,
        "created_at": datetime.utcnow()
    }
    insert_result = await db.screens.insert_one(screen_doc)
    screen_id = insert_result.inserted_id

    # Auto-create default SeatTemplate for this screen (Node parity)
    def generate_standard_seat_layout():
        seats = []
        rows = "ABCDEFGHIJK"  # 11 rows
        seats_per_row = 18
        for idx, row_char in enumerate(rows):
            seat_type = 'premium' if row_char == 'K' else 'normal'
            price_multiplier = 1.5 if row_char == 'K' else 1.0
            for j in range(1, seats_per_row + 1):
                seats.append({
                    "seat_number": f"{row_char}{j}",
                    "seat_type": seat_type,
                    "price_multiplier": price_multiplier
                })
        return seats

    seat_template_id = f"template_screen_{name.replace(' ', '_').lower()}_{str(screen_id)}"
    seat_template_doc = {
        "_id": seat_template_id,
        "screen_id": screen_id,
        "seats": generate_standard_seat_layout()
    }
    try:
        await db.seat_templates.insert_one(seat_template_doc)
    except Exception:
        # If template exists or insertion fails, proceed without blocking screen creation
        pass

    # Return created screen in snake_case shape
    return {
        "_id": str(screen_id),
        "theatre_id": str(theatre_id),
        "name": name
    }

@router.get("/cities")
async def get_theatre_cities(db = Depends(get_database)):
    """Get list of cities with theatres"""
    pipeline = [
        {"$match": {"isActive": True}},
        {"$group": {"_id": "$city"}},
        {"$sort": {"_id": 1}}
    ]
    
    result = await db.theatres.aggregate(pipeline).to_list(length=None)
    cities = [item["_id"] for item in result]
    
    return {"cities": cities}
