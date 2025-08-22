from typing import List, Optional, Union
from datetime import datetime, date
from fastapi import HTTPException, status

# Reuse helpers from existing router implementation to avoid duplication
from app.routers.shows import (  # type: ignore
    _maybe_object_id,
    _maybe_int,
    _parse_to_local_naive,
    to_snake_show,
    create_show_seats,
)
from app.utils.serialization import to_serializable  # type: ignore


class ShowsController:
    def get_allowed_times(self, show_date: Optional[str] = None):
        fixed_slots = ["11:00", "14:00", "18:00", "21:00"]
        now_local = datetime.now()
        today = now_local.date()
        selected_date = None
        if show_date:
            try:
                selected_date = datetime.fromisoformat(show_date).date()
            except Exception:
                return {"date": show_date, "now": now_local.strftime("%H:%M"), "allowed_slots": fixed_slots}
        if selected_date and selected_date == today:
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
        return {"date": (selected_date.isoformat() if selected_date else None), "now": now_local.strftime("%H:%M"), "allowed_slots": fixed_slots}

    async def get_all_shows(
        self,
        db,
        skip: int = 0,
        limit: int = 100,
        movie_id: Optional[str] = None,
        screen_id: Optional[str] = None,
        show_date: Optional[date] = None,
        is_active: bool = True,
    ):
        filter_query = {"is_active": is_active}
        if movie_id:
            moid = _maybe_object_id(movie_id)
            filter_query["$and"] = filter_query.get("$and", []) + [{"$or": [{"movie_id": movie_id}, {"movie_id": moid}]}]
        if screen_id:
            soid = _maybe_object_id(screen_id)
            filter_query["$and"] = filter_query.get("$and", []) + [{"$or": [{"screen_id": screen_id}, {"screen_id": soid}]}]
        if show_date:
            start_date = datetime.combine(show_date, datetime.min.time())
            end_date = datetime.combine(show_date, datetime.max.time())
            filter_query["show_datetime"] = {"$gte": start_date, "$lte": end_date}

        pipeline = [
            {"$match": filter_query},
            {"$skip": skip},
            {"$limit": limit},
            {"$sort": {"show_datetime": 1}},
            {"$lookup": {"from": "movies", "localField": "movie_id", "foreignField": "_id", "as": "movie_details"}},
            {"$unwind": {"path": "$movie_details", "preserveNullAndEmptyArrays": True}},
            {"$lookup": {"from": "screens", "localField": "screen_id", "foreignField": "_id", "as": "screen_details"}},
            {"$unwind": {"path": "$screen_details", "preserveNullAndEmptyArrays": True}},
        ]
        try:
            shows = await db.shows.aggregate(pipeline).to_list(length=limit)
        except Exception:
            cursor = db.shows.find(filter_query).skip(skip).limit(limit).sort("show_datetime", 1)
            shows = await cursor.to_list(length=limit)
        return to_serializable([to_snake_show(s) for s in shows])

    async def get_show_by_id(self, db, show_id: Union[str, int]):
        try:
            iid = int(show_id) if isinstance(show_id, str) and show_id.isdigit() else (show_id if isinstance(show_id, int) else None)
        except Exception:
            iid = None
        oid = _maybe_object_id(show_id)
        pipeline = [
            {"$match": {"$or": [{"_id": show_id}, {"_id": iid}, {"_id": oid}]}},
            {"$lookup": {"from": "movies", "localField": "movie_id", "foreignField": "_id", "as": "movie_details"}},
            {"$unwind": {"path": "$movie_details", "preserveNullAndEmptyArrays": True}},
            {"$lookup": {"from": "screens", "localField": "screen_id", "foreignField": "_id", "as": "screen_details"}},
            {"$unwind": {"path": "$screen_details", "preserveNullAndEmptyArrays": True}},
        ]
        shows = await db.shows.aggregate(pipeline).to_list(length=1)
        if not shows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")
        return to_serializable(to_snake_show(shows[0]))

    async def create_show(self, db, show: dict):
        try:
            new_id = show.get("_id")
            movie_id = show.get("movie_id") or show.get("movieId")
            screen_id = show.get("screen_id") or show.get("screenId")
            show_datetime = show.get("show_datetime")
            if not show_datetime:
                sd = show.get("show_date") or show.get("showDate")
                st = show.get("show_time") or show.get("showTime")
                if sd and st:
                    try:
                        sd_dt = sd if isinstance(sd, date) else datetime.fromisoformat(str(sd)).date()
                        st_tm = st if hasattr(st, "hour") else datetime.fromisoformat(str(st)).time()
                        show_datetime = datetime.combine(sd_dt, st_tm)
                    except Exception:
                        pass
            normal_price = show.get("normal_price") or show.get("normalPrice")
            premium_price = show.get("premium_price") or show.get("premiumPrice")
            is_active = show.get("is_active") if show.get("is_active") is not None else show.get("isActive", True)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid payload")

        existing_show = await db.shows.find_one({"_id": new_id})
        if existing_show and existing_show.get("is_active", True):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show ID already exists")

        moid = _maybe_object_id(movie_id)
        movie = await db.movies.find_one({"$or": [{"_id": movie_id}, {"_id": moid}]})
        if not movie:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Movie not found")

        soid = _maybe_object_id(screen_id)
        screen_lookup_id = soid or screen_id
        screen = await db.screens.find_one({"_id": screen_lookup_id})
        if not screen:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Screen not found")

        show_dt = _parse_to_local_naive(show_datetime)
        now_local = datetime.now()
        if show_dt and show_dt.date() == now_local.date() and show_dt <= now_local:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show time must be in the future for today's date")

        show_doc = {
            "_id": new_id,
            "movie_id": movie_id,
            "screen_id": screen_lookup_id,
            "show_datetime": show_dt,
            "normal_price": normal_price,
            "premium_price": premium_price,
            "seating_layout_id": f"show_seats_{new_id}",
            "is_active": is_active,
            "created_at": datetime.utcnow(),
        }

        if existing_show and not existing_show.get("is_active", False):
            show_doc["updatedAt"] = datetime.utcnow()
            show_doc["is_active"] = True
            await db.shows.update_one({"_id": new_id}, {"$set": show_doc})
            await db.show_seats.delete_one({"_id": f"show_seats_{new_id}"})
            await create_show_seats(new_id, screen_lookup_id, db)
        else:
            await db.shows.insert_one(show_doc)
            await create_show_seats(new_id, screen_lookup_id, db)

        return to_serializable(to_snake_show(show_doc))

    async def update_show(self, db, show_id: str, show_update: dict):
        oid = _maybe_object_id(show_id)
        iid = _maybe_int(show_id)
        existing_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
        if not existing_show:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")

        update_data_raw = show_update or {}
        update_data = {k: v for k, v in update_data_raw.items() if v is not None}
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

        sd = update_data_raw.get("show_date") or update_data_raw.get("showDate")
        st = update_data_raw.get("show_time") or update_data_raw.get("showTime")
        if sd and st and "show_datetime" not in update_data:
            try:
                sd_dt = sd if isinstance(sd, date) else datetime.fromisoformat(str(sd)).date()
                st_tm = st if hasattr(st, "hour") else datetime.fromisoformat(str(st)).time()
                update_data["show_datetime"] = datetime.combine(sd_dt, st_tm)
            except Exception:
                pass
        if "show_datetime" in update_data:
            parsed_dt = _parse_to_local_naive(update_data["show_datetime"]) or existing_show.get("show_datetime")
            now_local = datetime.now()
            if parsed_dt and parsed_dt.date() == now_local.date() and parsed_dt <= now_local:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show time must be in the future for today's date")
            update_data["show_datetime"] = parsed_dt

        if "screen_id" in update_data:
            soid = _maybe_object_id(update_data["screen_id"])
            update_data["screen_id"] = soid or update_data["screen_id"]
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.shows.update_one(
                {"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]},
                {"$set": update_data},
            )

        updated_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
        return to_serializable(to_snake_show(updated_show))

    async def delete_show(self, db, show_id: str):
        oid = _maybe_object_id(show_id)
        iid = _maybe_int(show_id)
        existing_show = await db.shows.find_one({"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]})
        if not existing_show:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")
        await db.shows.update_one(
            {"$or": [{"_id": show_id}, {"_id": oid}, {"_id": iid}]},
            {"$set": {"is_active": False, "updatedAt": datetime.utcnow()}},
        )
        await db.show_seats.delete_one({"_id": f"show_seats_{show_id}"})
        return {"message": "Show deleted successfully"}

    async def get_theatres_by_movie(self, db, movie_id: str, show_date: Optional[date] = None) -> List[dict]:
        filter_query = {"movie_id": movie_id, "is_active": True}
        if show_date:
            start_date = datetime.combine(show_date, datetime.min.time())
            end_date = datetime.combine(show_date, datetime.max.time())
            filter_query["show_datetime"] = {"$gte": start_date, "$lte": end_date}
        pipeline = [
            {"$match": filter_query},
            {"$lookup": {"from": "theatres", "localField": "screen_id", "foreignField": "_id", "as": "theatre"}},
            {"$unwind": "$theatre"},
            {"$group": {
                "_id": "$screen_id",
                "theatre": {"$first": "$theatre"},
                "shows": {"$push": {
                    "showId": "$_id",
                    "show_datetime": "$show_datetime",
                    "normal_price": "$normal_price",
                    "premium_price": "$premium_price",
                    "screen_id": "$screen_id",
                }},
            }},
            {"$project": {"_id": 0, "theatreId": "$_id", "theatre": 1, "shows": 1}},
        ]
        result = await db.shows.aggregate(pipeline).to_list(length=None)
        return result
