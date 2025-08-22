from datetime import datetime
from typing import List, Dict, Any, Optional
from fastapi import HTTPException, status


class SeatsController:
    # Show-level seat map with availability
    async def get_show_seats(self, show_id: str, db):
        show = await db.shows.find_one({"_id": show_id})
        if not show:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")
        screen_id = show.get("screenId")
        if not screen_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Show missing screenId")
        # Base seats from screen template
        template = await db.seat_templates.find_one({"$or": [{"screen_id": screen_id}, {"screenId": screen_id}]})
        seats = (template or {}).get("seats", [])
        # Blocked or booked seats for the show
        blocked = await db.blocked_seats.find_one({"$or": [{"showId": show_id}, {"show_id": show_id}]}) or {"seats": []}
        booked_docs = await db.bookings.find({"showId": show_id, "status": {"$ne": "cancelled"}}).to_list(length=None)
        booked = set()
        for b in booked_docs:
            for s in b.get("seats", []):
                booked.add(s)
        result = []
        for s in seats:
            sn = s.get("seat_number") or s.get("seatNumber")
            state = "available"
            if sn in blocked.get("seats", []):
                state = "blocked"
            if sn in booked:
                state = "booked"
            result.append({**s, "state": state})
        return {"showId": show_id, "seats": result}

    # Screen-level seat documents (admin view)
    async def get_screen_seats(self, screen_id: str, db):
        cursor = db.seats.find({"$or": [{"screen_id": screen_id}, {"screenId": screen_id}]}).sort("row", 1).sort("column", 1)
        seats = await cursor.to_list(length=None)
        return seats

    # Screen-level seat template (admin)
    async def get_screen_template(self, screen_id: str, db):
        template = await db.seat_templates.find_one({"$or": [{"screen_id": screen_id}, {"screenId": screen_id}]})
        if not template:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Seat template not found")
        return template

    async def set_screen_template(self, screen_id: str, payload: dict, db):
        seats = (payload or {}).get("seats")
        if not isinstance(seats, list):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="'seats' must be a list")
        await db.seat_templates.update_one(
            {"screen_id": screen_id},
            {"$set": {"screen_id": screen_id, "seats": seats, "updatedAt": datetime.utcnow()}},
            upsert=True,
        )
        return {"screen_id": screen_id, "seats": seats}

    async def block_seats(self, show_id: str, payload: dict, db):
        seats = (payload or {}).get("seats") or []
        if not seats:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No seats provided")
        await db.blocked_seats.update_one(
            {"showId": show_id},
            {"$addToSet": {"seats": {"$each": seats}}, "$set": {"updatedAt": datetime.utcnow()}},
            upsert=True,
        )
        doc = await db.blocked_seats.find_one({"showId": show_id})
        return {"showId": show_id, "seats": doc.get("seats", [])}

    async def unblock_seats(self, show_id: str, payload: dict, db):
        seats = (payload or {}).get("seats") or []
        if not seats:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No seats provided")
        await db.blocked_seats.update_one(
            {"showId": show_id},
            {"$pull": {"seats": {"$in": seats}}, "$set": {"updatedAt": datetime.utcnow()}},
        )
        doc = await db.blocked_seats.find_one({"showId": show_id}) or {"seats": []}
        return {"showId": show_id, "seats": doc.get("seats", [])}

    async def availability_summary(self, show_id: str, db):
        seatmap = await self.get_show_seats(show_id, db)
        counts = {"available": 0, "blocked": 0, "booked": 0}
        for s in seatmap.get("seats", []):
            counts[s.get("state", "available")] = counts.get(s.get("state", "available"), 0) + 1
        counts["total"] = sum(counts.values())
        return counts

    # Seat CRUD (admin)
    async def create_seat(self, seat: dict, db):
        existing = await db.seats.find_one({"_id": seat.get("id")})
        if existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Seat ID already exists")
        doc = dict(seat)
        if doc.get("id") is not None:
            doc["_id"] = doc.pop("id")
        doc["createdAt"] = doc["updatedAt"] = datetime.utcnow()
        await db.seats.insert_one(doc)
        return doc

    async def update_seat(self, seat_id: str, seat_update: dict, db):
        existing = await db.seats.find_one({"_id": seat_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Seat not found")
        update_data = {k: v for k, v in (seat_update or {}).items() if v is not None}
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.seats.update_one({"_id": seat_id}, {"$set": update_data})
        updated = await db.seats.find_one({"_id": seat_id})
        return updated
