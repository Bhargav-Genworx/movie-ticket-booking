from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional, Union
from datetime import datetime, date
from bson import ObjectId

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.show_schema import (
    ShowCreate, ShowUpdate, ShowResponse
)
from ..schemas.user_schema import UserInDB
from ..utils.serialization import to_serializable

router = APIRouter()

def _maybe_object_id(id_str: Union[str, int, None]):
    """Return ObjectId(id_str) if id_str is a valid 24-hex string; else None."""
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass

@router.get("/allowed-times")
async def get_allowed_times(
    show_date: Optional[str] = None,
):
    """Return allowed time slots for the given date based on current local time.
    The UI can use this to hide past times and avoid server-side validation errors.
    """
    # Fixed slots used in the app
    fixed_slots = ["11:00", "14:00", "18:00", "21:00"]
    now_local = datetime.now()
    today = now_local.date()

    # Parse incoming date (YYYY-MM-DD) if provided
    selected_date = None
    if show_date:
        try:
            selected_date = datetime.fromisoformat(show_date).date()
        except Exception:
            # If invalid, return all as a safe fallback
            return {"date": show_date, "now": now_local.strftime("%H:%M"), "allowed_slots": fixed_slots}

    if selected_date and selected_date == today:
        # Only future times today
        allowed = []
        for t in fixed_slots:
            try:
                hh, mm = t.split(":")
                slot_dt = now_local.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
                if slot_dt > now_local:
                    allowed.append(t)
            except Exception:
                continue
        return {"date": selected_date.isoformat(), "now": now_local.strftime("%H:%M"), "allowed_slots": allowed}
    # For other days, all slots are allowed
    return {"date": (selected_date.isoformat() if selected_date else None), "now": now_local.strftime("%H:%M"), "allowed_slots": fixed_slots}
    return None

def _maybe_int(v: Union[str, int, None]) -> Optional[int]:
    try:
        if isinstance(v, str) and v.isdigit():
            return int(v)
        if isinstance(v, int):
            return v
    except Exception:
        pass
    return None

def _parse_to_local_naive(dt_value) -> Optional[datetime]:
    """Parse an incoming datetime value (possibly ISO string with 'Z' or offset)
    into a naive local datetime preserving the wall-clock time as per local tz.
    """
    if dt_value is None:
        return None
    if isinstance(dt_value, datetime):
        # If aware, convert to local then strip tzinfo
        if dt_value.tzinfo:
            local_tz = datetime.now().astimezone().tzinfo
            return dt_value.astimezone(local_tz).replace(tzinfo=None)
        return dt_value
    if isinstance(dt_value, str):
        s = dt_value.replace('Z', '+00:00')
        try:
            parsed = datetime.fromisoformat(s)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid show_datetime format")
        if parsed.tzinfo:
            local_tz = datetime.now().astimezone().tzinfo
            return parsed.astimezone(local_tz).replace(tzinfo=None)
        return parsed
    return None

def to_snake_show(doc: dict) -> dict:
    """Return a show document shaped for Angular (snake_case)."""
    if not doc:
        return doc
    d = dict(doc)
    # Normalize ID/stringify ObjectIds
    if "_id" in d and d["_id"] is not None:
        d["_id"] = str(d["_id"]) if not isinstance(d["_id"], (int, float)) else d["_id"]
    # Ensure snake_case keys
    d["movie_id"] = d.get("movie_id") or d.get("movieId")
    d["screen_id"] = d.get("screen_id") or d.get("screenId")
    if d.get("movie_id") is not None:
        d["movie_id"] = str(d["movie_id"])
    if d.get("screen_id") is not None:
        d["screen_id"] = str(d["screen_id"])
    d["is_active"] = d.get("is_active") if d.get("is_active") is not None else d.get("isActive")
    # Date time single field
    if "show_datetime" not in d or not d["show_datetime"]:
        # Try compose from showDate/showTime
        sd = d.get("showDate")
        st = d.get("showTime")
        if sd and st:
            try:
                d["show_datetime"] = datetime.combine(sd if isinstance(sd, date) else datetime.fromisoformat(str(sd)), st if hasattr(st, 'hour') else datetime.fromisoformat(str(st)).time())
            except Exception:
                pass
    # Remove unwanted or camelCase keys for consistency in response (keep populated details for Angular)
    for k in ["movieId", "screenId", "theatreId", "showDate", "showTime", "price", "isActive"]:
        d.pop(k, None)
    # Serialize datetime fields and add derived fields to avoid client tz drift
    if isinstance(d.get("show_datetime"), datetime):
        dt = d["show_datetime"]
        d["show_date"] = dt.date().isoformat()
        d["show_time"] = dt.strftime("%H:%M")
        d["show_datetime"] = dt.isoformat()
    if isinstance(d.get("created_at"), datetime):
        d["created_at"] = d["created_at"].isoformat()
    return d

@router.get("/")
@router.get("")
async def get_all_shows(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    movie_id: Optional[str] = None,
    screen_id: Optional[str] = None,
    show_date: Optional[date] = None,
    is_active: bool = True,
    db = Depends(get_database)
):
    """Get all shows with populated movie and screen details"""
    filter_query = {"is_active": is_active}

    if movie_id:
        moid = _maybe_object_id(movie_id)
        filter_query["$and"] = filter_query.get("$and", []) + [{"$or": [{"movie_id": movie_id}, {"movie_id": moid}]}]
    if screen_id:
        soid = _maybe_object_id(screen_id)
        filter_query["$and"] = filter_query.get("$and", []) + [{"$or": [{"screen_id": screen_id}, {"screen_id": soid}]}]
    if show_date:
        # Filter for shows on specific date
        start_date = datetime.combine(show_date, datetime.min.time())
        end_date = datetime.combine(show_date, datetime.max.time())
        filter_query["show_datetime"] = {"$gte": start_date, "$lte": end_date}
    
    # Get shows with populated details using aggregation
    pipeline = [
        {"$match": filter_query},
        {"$skip": skip},
        {"$limit": limit},
        {"$sort": {"show_datetime": 1}},
        {
            "$lookup": {
                "from": "movies",
                "localField": "movie_id",
                "foreignField": "_id",
                "as": "movie_details"
            }
        },
        {"$unwind": {"path": "$movie_details", "preserveNullAndEmptyArrays": True}},
        {
            "$lookup": {
                "from": "screens",
                "localField": "screen_id",
                "foreignField": "_id",
                "as": "screen_details"
            }
        },
        {"$unwind": {"path": "$screen_details", "preserveNullAndEmptyArrays": True}}
    ]
    
    try:
        shows = await db.shows.aggregate(pipeline).to_list(length=limit)
    except Exception:
        # Fallback to simple query if aggregation fails
        cursor = db.shows.find(filter_query).skip(skip).limit(limit).sort("show_datetime", 1)
        shows = await cursor.to_list(length=limit)

    # Shape for Angular
    return to_serializable([to_snake_show(s) for s in shows])

@router.get("/{show_id}")
async def get_show_by_id(show_id: Union[str, int], db = Depends(get_database)):
    """Get show by ID with populated movie and screen details"""
    # Get show with populated details using aggregation
    # Robust ID matching to support numeric, string, or ObjectId show IDs
    try:
        iid = int(show_id) if isinstance(show_id, str) and show_id.isdigit() else (show_id if isinstance(show_id, int) else None)
    except Exception:
        iid = None
    oid = _maybe_object_id(show_id)
    pipeline = [
        {"$match": {"$or": [{"_id": show_id}, {"_id": iid}, {"_id": oid}]}},
        {
            "$lookup": {
                "from": "movies",
                "localField": "movie_id",
                "foreignField": "_id",
                "as": "movie_details"
            }
        },
        {"$unwind": {"path": "$movie_details", "preserveNullAndEmptyArrays": True}},
        {
            "$lookup": {
                "from": "screens",
                "localField": "screen_id",
                "foreignField": "_id",
                "as": "screen_details"
            }
        },
        {"$unwind": {"path": "$screen_details", "preserveNullAndEmptyArrays": True}}
    ]
    
    shows = await db.shows.aggregate(pipeline).to_list(length=1)
    if not shows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )

    return to_serializable(to_snake_show(shows[0]))

@router.post("/")
@router.post("")
async def create_show(
    show: dict,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new show (Admin only)"""
    # Accept both snake_case and camelCase keys from Angular
    try:
        new_id = show.get("_id")
        movie_id = show.get("movie_id") or show.get("movieId")
        screen_id = show.get("screen_id") or show.get("screenId")
        show_datetime = show.get("show_datetime")
        if not show_datetime:
            sd = show.get("show_date") or show.get("showDate")
            st = show.get("show_time") or show.get("showTime")
            if sd and st:
                # Compose ISO datetime from date and time strings
                try:
                    sd_dt = sd if isinstance(sd, date) else datetime.fromisoformat(str(sd)).date()
                    st_tm = st if hasattr(st, 'hour') else datetime.fromisoformat(str(st)).time()
                    show_datetime = datetime.combine(sd_dt, st_tm)
                except Exception:
                    pass
        normal_price = show.get("normal_price") or show.get("normalPrice")
        premium_price = show.get("premium_price") or show.get("premiumPrice")
        is_active = show.get("is_active") if show.get("is_active") is not None else show.get("isActive", True)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid payload")

    # Check if show ID already exists
    existing_show = await db.shows.find_one({"_id": new_id})
    if existing_show and existing_show.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Show ID already exists"
        )
    
    # Verify movie exists (support string or ObjectId stored in DB)
    moid = _maybe_object_id(movie_id)
    movie = await db.movies.find_one({"$or": [{"_id": movie_id}, {"_id": moid}]})
    if not movie:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Movie not found"
        )
    # Validate screen exists (support ObjectId)
    soid = _maybe_object_id(screen_id)
    screen_lookup_id = soid or screen_id
    screen = await db.screens.find_one({"_id": screen_lookup_id})
    if not screen:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Screen not found")

    # Create show document
    # If DB stores screen_id as ObjectId, persist it as such in show_doc to allow joins
    persisted_screen_id = screen_lookup_id
    # Normalize show_datetime to local naive to preserve wall-clock time
    show_dt = _parse_to_local_naive(show_datetime)

    # Enforce: if date is today, time must be in the future (local)
    now_local = datetime.now()
    if show_dt and show_dt.date() == now_local.date() and show_dt <= now_local:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show time must be in the future for today's date")

    show_doc = {
        "_id": new_id,
        "movie_id": movie_id,
        "screen_id": persisted_screen_id,
        "show_datetime": show_dt,
        "normal_price": normal_price,
        "premium_price": premium_price,
        "seating_layout_id": f"show_seats_{new_id}",
        "is_active": is_active,
        "created_at": datetime.utcnow()
    }
    
    if existing_show and not existing_show.get("is_active", False):
        # Reactivate and update existing inactive show
        show_doc["updatedAt"] = datetime.utcnow()
        show_doc["is_active"] = True
        await db.shows.update_one({"_id": new_id}, {"$set": show_doc})
        # Refresh show seats: remove old and recreate from current seat template
        await db.show_seats.delete_one({"_id": f"show_seats_{new_id}"})
        await create_show_seats(new_id, persisted_screen_id, db)
    else:
        # Insert new show
        await db.shows.insert_one(show_doc)
        # Create initial ShowSeat document from seat template
        await create_show_seats(new_id, persisted_screen_id, db)

    return to_serializable(to_snake_show(show_doc))

@router.put("/{show_id}")
async def update_show(
    show_id: str,
    show_update: dict,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update show (Admin only)"""
    # Robust ID matching: string, numeric, or ObjectId
    oid = _maybe_object_id(show_id)
    iid = _maybe_int(show_id)
    existing_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
    if not existing_show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )
    
    # Update show - accept camelCase and normalize datetime
    update_data_raw = show_update or {}
    update_data = {k: v for k, v in update_data_raw.items() if v is not None}
    # Map camelCase
    if "movieId" in update_data and "movie_id" not in update_data:
        update_data["movie_id"] = update_data.pop("movieId")
    if "screenId" in update_data and "screen_id" not in update_data:
        update_data["screen_id"] = update_data.pop("screenId")
    if "normalPrice" in update_data and "normal_price" not in update_data:
        update_data["normal_price"] = update_data.pop("normalPrice")
    if "premiumPrice" in update_data and "premium_price" not in update_data:
        update_data["premium_price"] = update_data.pop("premiumPrice")
    if "isActive" in update_data and "is_active" not in update_data:
        update_data["is_active"] = update_data.pop("isActive")
    # Normalize show_datetime
    sd = update_data_raw.get("show_date") or update_data_raw.get("showDate")
    st = update_data_raw.get("show_time") or update_data_raw.get("showTime")
    if sd and st and "show_datetime" not in update_data:
        try:
            sd_dt = sd if isinstance(sd, date) else datetime.fromisoformat(str(sd)).date()
            st_tm = st if hasattr(st, 'hour') else datetime.fromisoformat(str(st)).time()
            update_data["show_datetime"] = datetime.combine(sd_dt, st_tm)
        except Exception:
            pass
    if "show_datetime" in update_data:
        parsed_dt = _parse_to_local_naive(update_data["show_datetime"]) or existing_show.get("show_datetime")
        # Enforce: if today, time must be future
        now_local = datetime.now()
        if parsed_dt and parsed_dt.date() == now_local.date() and parsed_dt <= now_local:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show time must be in the future for today's date")
        update_data["show_datetime"] = parsed_dt
    # Normalize screen_id to stored type if provided
    if "screen_id" in update_data:
        soid = _maybe_object_id(update_data["screen_id"])
        update_data["screen_id"] = soid or update_data["screen_id"]
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.shows.update_one(
            {"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]},
            {"$set": update_data}
        )
    
    # Return updated show
    updated_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
    return to_serializable(to_snake_show(updated_show))

@router.delete("/{show_id}")
async def delete_show(
    show_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete show (Admin only)"""
    # Robust ID matching
    oid = _maybe_object_id(show_id)
    iid = _maybe_int(show_id)
    existing_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
    if not existing_show:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Show not found"
        )
    
    # Soft delete - mark as inactive (snake_case) and remove show_seats for this show
    await db.shows.update_one(
        {"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]},
        {"$set": {"is_active": False, "updatedAt": datetime.utcnow()}}
    )
    await db.show_seats.delete_one({"_id": f"show_seats_{show_id}"})
    
    return {"message": "Show deleted successfully"}

@router.get("/movie/{movie_id}/theatres", response_model=List[dict])
async def get_theatres_by_movie(
    movie_id: str,
    show_date: Optional[date] = None,
    db = Depends(get_database)
):
    """Get theatres showing a specific movie"""
    filter_query = {"movie_id": movie_id, "is_active": True}
    
    if show_date:
        start_date = datetime.combine(show_date, datetime.min.time())
        end_date = datetime.combine(show_date, datetime.max.time())
        filter_query["show_datetime"] = {"$gte": start_date, "$lte": end_date}
    
    # Aggregate to get unique theatres with their shows
    pipeline = [
        {"$match": filter_query},
        {"$lookup": {
            "from": "theatres",
            "localField": "screen_id",  # will not directly map to theatre; keep for compatibility if needed
            "foreignField": "_id",
            "as": "theatre"
        }},
        {"$unwind": "$theatre"},
        {"$group": {
            "_id": "$screen_id",
            "theatre": {"$first": "$theatre"},
            "shows": {"$push": {
                "showId": "$_id",
                "show_datetime": "$show_datetime",
                "normal_price": "$normal_price",
                "premium_price": "$premium_price",
                "screen_id": "$screen_id"
            }}
        }},
        {"$project": {
            "_id": 0,
            "theatreId": "$_id",
            "theatre": 1,
            "shows": 1
        }}
    ]
    
    result = await db.shows.aggregate(pipeline).to_list(length=None)
    return result

async def create_show_seats(show_id: Union[str, int], screen_id: str, db):
    """Create initial ShowSeat document for a show from seat template (Node parity)."""
    # Get seat template for the screen (support snake_case and camelCase, also ObjectId)
    soid = _maybe_object_id(screen_id)
    seat_template = await db.seat_templates.find_one({
        "$or": [
            {"screen_id": screen_id},
            {"screenId": screen_id},
            {"screen_id": soid},
            {"screenId": soid}
        ]
    })
    initial_seats = []
    if not seat_template:
        # Fallback: generate a standard layout if template missing
        rows = "ABCDEFGHIJK"  # 11 rows
        seats_per_row = 18
        for row_char in rows:
            seat_type = "premium" if row_char == "K" else "normal"
            for j in range(1, seats_per_row + 1):
                initial_seats.append({
                    "seat_number": f"{row_char}{j}",
                    "seat_type": seat_type,
                    "status": "available",
                    "booking_id": None
                })
    else:
        # Build from found template
        # Case 1: direct seats array (snake_case)
        if isinstance(seat_template.get("seats"), list) and seat_template["seats"]:
            for s in seat_template["seats"]:
                initial_seats.append({
                    "seat_number": s.get("seat_number") or s.get("seatNumber"),
                    "seat_type": (s.get("seat_type") or s.get("seatType") or "normal").lower(),
                    "status": "available",
                    "booking_id": None
                })
        else:
            # Case 2: 2D seatLayout (camelCase) -> flatten
            layout = seat_template.get("seatLayout")
            if isinstance(layout, list):
                for row in layout:
                    if not isinstance(row, list):
                        continue
                    for cell in row:
                        if not isinstance(cell, dict):
                            continue
                        if cell.get("isSeat", True):
                            sn = cell.get("seatNumber") or cell.get("seat_number")
                            st = (cell.get("seatType") or cell.get("seat_type") or "regular").lower()
                            # Map template seat types to our types
                            mapped_type = "premium" if st in ("premium", "vip") else "normal"
                            initial_seats.append({
                                "seat_number": sn,
                                "seat_type": mapped_type,
                                "status": "available",
                                "booking_id": None
                            })

    showseat_doc = {
        "_id": f"show_seats_{show_id}",
        "show_id": show_id,
        "screen_id": screen_id,
        "seats": initial_seats
    }
    try:
        await db.show_seats.insert_one(showseat_doc)
    except Exception:
        # If duplicate or other insert issue, ignore to not block show creation
        pass
