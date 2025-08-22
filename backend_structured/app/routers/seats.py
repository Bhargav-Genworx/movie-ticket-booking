from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from typing import List, Optional, Union
from datetime import datetime
from bson import ObjectId
from pydantic import BaseModel

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.seat_schema import (
    SeatCreate, SeatUpdate, SeatResponse, ShowSeatResponse,
    SeatTemplateCreate, SeatTemplateResponse, SeatOperationCreate
)
from ..schemas.user_schema import UserInDB

router = APIRouter()

def _maybe_int(v: Union[str, int, None]) -> Optional[int]:
    try:
        if isinstance(v, str) and v.isdigit():
            return int(v)
        if isinstance(v, int):
            return v
    except Exception:
        pass
    return None

def _maybe_object_id(id_str: Union[str, int, None]):
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass
    return None

def _split_row_col(seat_number: Optional[str]):
    """Split a seat number like 'A12' or 'AA7' into (row, column).
    Returns (None, None) if parsing fails.
    """
    if not seat_number or not isinstance(seat_number, str):
        return None, None
    i = 0
    n = len(seat_number)
    while i < n and seat_number[i].isalpha():
        i += 1
    row = seat_number[:i] or None
    col_part = seat_number[i:]
    try:
        col = int(col_part) if col_part else None
    except Exception:
        col = None
    return row, col

def _str_if_oid(v):
    try:
        if isinstance(v, ObjectId):
            return str(v)
    except Exception:
        pass
    return v

@router.get("/show/{show_id}", response_model=dict)
async def get_show_seats(
    show_id: str,
    db = Depends(get_database)
):
    """Get all seats for a specific show.
    Supports two schemas:
    1) Embedded document: one show_seats doc with `seats` array (snake_case) [current].
    2) Legacy per-seat documents with camelCase fields (showId/seatNumber/etc.).
    """
    # Verify show exists (support string, int, ObjectId)
    oid = _maybe_object_id(show_id)
    iid = _maybe_int(show_id)
    show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": iid}, {"_id": oid}]})
    if not show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )

    # Try embedded schema first
    show_seat_doc = await db.show_seats.find_one({"$or": [{"show_id": show_id}, {"show_id": iid}, {"show_id": oid}]})
    # If missing, attempt to build from seat template on-demand
    if not show_seat_doc:
        try:
            from .shows import create_show_seats  # local import to avoid circular at module import time
            screen_id = show.get("screen_id") or show.get("screenId")
            if screen_id:
                await create_show_seats(show.get("_id"), screen_id, db)
                show_seat_doc = await db.show_seats.find_one({"$or": [{"show_id": show_id}, {"show_id": iid}, {"show_id": oid}]})
        except Exception:
            pass
    if show_seat_doc and isinstance(show_seat_doc.get("seats"), list):
        # Return object matching frontend interface ShowSeat
        base_id = _str_if_oid(show_seat_doc.get("_id", f"show_seats_{show_id}"))
        screen_id = _str_if_oid(show_seat_doc.get("screen_id") or show_seat_doc.get("screenId") or (show.get("screen_id") or show.get("screenId")))
        # Normalize seats to snake_case fields used by frontend
        seats_norm = []
        for s in show_seat_doc["seats"]:
            seat_number = s.get("seat_number") or s.get("seatNumber")
            seat_type = (s.get("seat_type") or s.get("seatType") or "normal")
            status = (s.get("status") or "available").lower()
            seats_norm.append({
                "seat_number": str(seat_number),
                "seat_type": seat_type,
                "status": status,
                "booking_id": _str_if_oid(s.get("booking_id"))
            })
        show_id_val = _maybe_int(show.get("_id")) if show.get("_id") is not None else _maybe_int(show_id)
        return {
            "_id": base_id,
            "show_id": show_id_val if show_id_val is not None else _str_if_oid(show.get("_id")),
            "screen_id": screen_id,
            "seats": seats_norm
        }

    # Fallback: legacy per-seat docs -> build matching object
    cursor = db.show_seats.find({"showId": show_id}).sort("seatNumber", 1)
    seats = await cursor.to_list(length=None)
    seats_norm = [{
        "seat_number": s.get("seatNumber"),
        "seat_type": s.get("seatType", "normal"),
        "status": ("booked" if s.get("isBooked") else ("blocked" if s.get("isBlocked") else "available")),
        "booking_id": _str_if_oid(s.get("bookingId"))
    } for s in seats]
    show_id_val = _maybe_int(show_id)
    return {
        "_id": f"show_seats_{show_id}",
        "show_id": show_id_val if show_id_val is not None else show_id,
        "screen_id": _str_if_oid(show.get("screen_id") or show.get("screenId")),
        "seats": seats_norm
    }

@router.get("/screen/{screen_id}", response_model=List[SeatResponse])
async def get_screen_seats(
    screen_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get all seats for a specific screen (Admin only)"""
    # Support both snake_case and camelCase
    cursor = db.seats.find({"$or": [{"screen_id": screen_id}, {"screenId": screen_id}]}).sort("row", 1).sort("column", 1)
    seats = await cursor.to_list(length=None)
    
    return [SeatResponse(**seat) for seat in seats]

@router.post("/", response_model=SeatResponse)
async def create_seat(
    seat: SeatCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new seat (Admin only)"""
    # Check if seat ID already exists
    existing_seat = await db.seats.find_one({"_id": seat.id})
    if existing_seat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seat ID already exists"
        )
    
    # Create seat document
    seat_dict = seat.dict()
    seat_dict["createdAt"] = seat_dict["updatedAt"] = datetime.utcnow()
    
    # Insert seat
    await db.seats.insert_one(seat_dict)
    
    return SeatResponse(**seat_dict)

@router.put("/{seat_id}", response_model=SeatResponse)
async def update_seat(
    seat_id: str,
    seat_update: SeatUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update seat (Admin only)"""
    # Check if seat exists
    existing_seat = await db.seats.find_one({"_id": seat_id})
    if not existing_seat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seat not found"
        )
    
    # Update seat
    update_data = seat_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.seats.update_one(
            {"_id": seat_id},
            {"$set": update_data}
        )
    
    # Return updated seat
    updated_seat = await db.seats.find_one({"_id": seat_id})
    return SeatResponse(**updated_seat)

class _SeatOpRequest(BaseModel):
    show_id: Union[str, int]
    seat_numbers: List[str]
    reason: Optional[str] = None

@router.post("/block", response_model=dict)
async def block_seats(
    payload: _SeatOpRequest = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Block seats for a show (Admin only)"""
    # Verify show exists
    oid = _maybe_object_id(str(payload.show_id))
    iid = _maybe_int(payload.show_id if isinstance(payload.show_id, str) else str(payload.show_id))
    show = await db.shows.find_one({"$or": [{"_id": payload.show_id}, {"_id": iid}, {"_id": oid}]})
    if not show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )
    
    # Embedded schema path
    doc = await db.show_seats.find_one({"$or": [{"show_id": payload.show_id}, {"show_id": iid}, {"show_id": oid}]})
    if doc and isinstance(doc.get("seats"), list):
        mutated = False
        for seat in doc["seats"]:
            sn = str(seat.get("seat_number") or seat.get("seatNumber"))
            if sn in set(map(str, payload.seat_numbers)):
                if seat.get("status") == "booked":
                    continue
                seat["status"] = "blocked"
                mutated = True
        if mutated:
            await db.show_seats.update_one({"_id": doc["_id"]}, {"$set": {"seats": doc["seats"]}})
    else:
        # Legacy per-seat docs path
        existing_seats = await db.show_seats.find({
            "showId": payload.show_id,
            "seatId": {"$in": payload.seat_numbers}
        }).to_list(length=None)
        if len(existing_seats) != len(payload.seat_numbers):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Some seats not found"
            )
        booked_seats = [seat for seat in existing_seats if seat["isBooked"]]
        if booked_seats:
            booked_seat_ids = [seat["seatId"] for seat in booked_seats]
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot block already booked seats: {', '.join(booked_seat_ids)}"
            )
        await db.show_seats.update_many(
            {"showId": payload.show_id, "seatId": {"$in": payload.seat_numbers}},
            {"$set": {"isBlocked": True}}
        )
    
    # Log the operation
    operation_id = f"OP{str(await db.seat_operations.count_documents({}) + 1).zfill(3)}"
    operation = {
        "_id": operation_id,
        "showId": payload.show_id,
        "seatIds": payload.seat_numbers,
        "operation": "block",
        "performedBy": current_user.id,
        "reason": payload.reason,
        "createdAt": datetime.utcnow()
    }
    await db.seat_operations.insert_one(operation)
    
    return {"msg": f"Successfully blocked {len(payload.seat_numbers)} seats"}

@router.post("/unblock", response_model=dict)
async def unblock_seats(
    payload: _SeatOpRequest = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Unblock seats for a show (Admin only)"""
    # Verify show exists
    oid = _maybe_object_id(str(payload.show_id))
    iid = _maybe_int(payload.show_id if isinstance(payload.show_id, str) else str(payload.show_id))
    show = await db.shows.find_one({"$or": [{"_id": payload.show_id}, {"_id": iid}, {"_id": oid}]})
    if not show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )
    
    # Embedded schema path
    doc = await db.show_seats.find_one({"$or": [{"show_id": payload.show_id}, {"show_id": iid}, {"show_id": oid}]})
    modified = 0
    if doc and isinstance(doc.get("seats"), list):
        for seat in doc["seats"]:
            sn = str(seat.get("seat_number") or seat.get("seatNumber"))
            if sn in set(map(str, payload.seat_numbers)):
                if seat.get("status") == "blocked":
                    seat["status"] = "available"
                    modified += 1
        if modified:
            await db.show_seats.update_one({"_id": doc["_id"]}, {"$set": {"seats": doc["seats"]}})
        result_modified = modified
    else:
        # Legacy per-seat docs path
        result = await db.show_seats.update_many(
            {"showId": payload.show_id, "seatId": {"$in": payload.seat_numbers}},
            {"$set": {"isBlocked": False}}
        )
        result_modified = result.modified_count
    
    # Log the operation
    operation_id = f"OP{str(await db.seat_operations.count_documents({}) + 1).zfill(3)}"
    operation = {
        "_id": operation_id,
        "showId": payload.show_id,
        "seatIds": payload.seat_numbers,
        "operation": "unblock",
        "performedBy": current_user.id,
        "reason": payload.reason,
        "createdAt": datetime.utcnow()
    }
    await db.seat_operations.insert_one(operation)
    
    return {"msg": f"Successfully unblocked {result_modified} seats"}

@router.get("/template/{screen_id}", response_model=SeatTemplateResponse)
async def get_seat_template(
    screen_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get seat template for a screen (Admin only)"""
    template = await db.seat_templates.find_one({"$or": [{"screen_id": screen_id}, {"screenId": screen_id}]})
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seat template not found"
        )
    
    return SeatTemplateResponse(**template)

@router.post("/template", response_model=SeatTemplateResponse)
async def create_seat_template(
    template: SeatTemplateCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create seat template for a screen (Admin only)"""
    # Check if template already exists
    existing_template = await db.seat_templates.find_one({"screenId": template.screenId})
    if existing_template:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seat template already exists for this screen"
        )
    
    # Create template document
    template_dict = template.dict()
    template_dict["createdAt"] = template_dict["updatedAt"] = datetime.utcnow()
    
    # Insert template
    await db.seat_templates.insert_one(template_dict)
    
    return SeatTemplateResponse(**template_dict)

@router.get("/availability/{show_id}")
async def get_seat_availability(
    show_id: str,
    db = Depends(get_database)
):
    """Get seat availability summary for a show"""
    # Verify show exists
    show = await db.shows.find_one({"_id": show_id})
    if not show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )
    
    # Get seat statistics
    pipeline = [
        {"$match": {"showId": show_id}},
        {"$group": {
            "_id": None,
            "totalSeats": {"$sum": 1},
            "bookedSeats": {"$sum": {"$cond": ["$isBooked", 1, 0]}},
            "blockedSeats": {"$sum": {"$cond": ["$isBlocked", 1, 0]}},
            "availableSeats": {"$sum": {"$cond": [
                {"$and": [{"$eq": ["$isBooked", False]}, {"$eq": ["$isBlocked", False]}]},
                1, 0
            ]}}
        }}
    ]
    
    result = await db.show_seats.aggregate(pipeline).to_list(length=1)
    if not result:
        return {
            "totalSeats": 0,
            "bookedSeats": 0,
            "blockedSeats": 0,
            "availableSeats": 0
        }
    
    return result[0]
