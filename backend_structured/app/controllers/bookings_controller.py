from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import io
import base64

import qrcode  # type: ignore
from bson import ObjectId
from fastapi import HTTPException, status

from app.schemas.booking_schema import BookingCreate, BookingUpdate, BookingResponse, BookingInDB  # type: ignore
from app.schemas.user_schema import UserInDB  # type: ignore
from app.utils.serialization import to_serializable  # type: ignore


def _maybe_object_id(id_str):
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass
    return None


def _maybe_int(v):
    try:
        if isinstance(v, int):
            return v
        if isinstance(v, str) and v.isdigit():
            return int(v)
    except Exception:
        pass
    return None


def normalize_booking(booking: dict) -> dict:
    if not booking:
        return booking
    if "_id" in booking and isinstance(booking.get("_id"), ObjectId):
        booking["_id"] = str(booking["_id"])
    if "user_id" in booking and isinstance(booking.get("user_id"), ObjectId):
        booking["user_id"] = str(booking["user_id"])
    if "show_id" in booking and isinstance(booking.get("show_id"), ObjectId):
        booking["show_id"] = str(booking["show_id"])
    return booking


def generate_qr_code(data: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    img_base64 = base64.b64encode(buffer.getvalue()).decode()
    return f"data:image/png;base64,{img_base64}"


class BookingsController:
    async def _get_booking_details_with_relations(self, booking_id: str, db) -> Optional[Dict[str, Any]]:
        try:
            if isinstance(booking_id, str):
                booking_id = ObjectId(booking_id)
            pipeline = [
                {"$match": {"_id": booking_id}},
                {
                    "$lookup": {
                        "from": "users",
                        "localField": "user_id",
                        "foreignField": "_id",
                        "as": "user_details",
                        "pipeline": [{"$project": {"name": 1, "email": 1, "phone": 1}}],
                    }
                },
                {"$unwind": {"path": "$user_details", "preserveNullAndEmptyArrays": True}},
                {"$lookup": {"from": "shows", "localField": "show_id", "foreignField": "_id", "as": "show_details"}},
                {"$unwind": {"path": "$show_details", "preserveNullAndEmptyArrays": True}},
            ]
            booking_result = await db.bookings.aggregate(pipeline).to_list(length=1)
            if not booking_result:
                return None
            booking = booking_result[0]

            if "show_details" in booking and booking["show_details"]:
                show = booking["show_details"]
                if "movie_id" in show:
                    movie = await db.movies.find_one({"_id": show["movie_id"]})
                    if movie:
                        if not isinstance(movie.get("_id"), str):
                            movie["_id"] = str(movie["_id"])
                        show["movie_details"] = movie
                if "screen_id" in show:
                    screen = await db.screens.find_one({"_id": show["screen_id"]})
                    if screen:
                        if not isinstance(screen.get("_id"), str):
                            screen["_id"] = str(screen["_id"])
                        if screen.get("theatre_id") is not None and not isinstance(screen.get("theatre_id"), str):
                            try:
                                screen["theatre_id"] = str(screen["theatre_id"])
                            except Exception:
                                pass
                        show["screen_details"] = screen
                theatre_id = show.get("theatre_id")
                if not theatre_id and show.get("screen_details"):
                    theatre_id = show["screen_details"].get("theatre_id")
                if theatre_id is not None:
                    theatre = await db.theatres.find_one({"_id": theatre_id})
                    if not theatre:
                        try:
                            theatre = await db.theatres.find_one({"_id": ObjectId(str(theatre_id))})
                        except Exception:
                            pass
                    if theatre:
                        if not isinstance(theatre.get("_id"), str):
                            theatre["_id"] = str(theatre["_id"])
                        show["theatre_details"] = theatre
                booking["show_id"] = show
                try:
                    del booking["show_details"]
                except KeyError:
                    pass
            return to_serializable(normalize_booking(booking))
        except Exception as e:
            print(f"Error in _get_booking_details_with_relations: {str(e)}")
            return None

    async def get_user_bookings(self, db, current_user: UserInDB) -> List[dict]:
        user_id = ObjectId(current_user.id)
        bookings_cursor = db.bookings.find({"user_id": user_id}).sort("created_at", -1)
        bookings = await bookings_cursor.to_list(length=None)
        populated_bookings = []
        for booking in bookings:
            populated = await self._get_booking_details_with_relations(str(booking["_id"]), db)
            if populated:
                populated_bookings.append(populated)
            else:
                populated_bookings.append(normalize_booking(booking))
        return to_serializable(populated_bookings)

    async def get_all_bookings_admin(self, db) -> List[dict]:
        bookings = await db.bookings.find({}).sort("created_at", -1).to_list(length=None)
        populated_bookings = []
        for booking in bookings:
            populated_booking = await self._get_booking_details_with_relations(str(booking["_id"]), db)
            if populated_booking:
                populated_bookings.append(populated_booking)
        return to_serializable(populated_bookings)

    async def get_booking_by_id(self, booking_id: str, db, current_user: UserInDB):
        populated_booking = await self._get_booking_details_with_relations(booking_id, db)
        if not populated_booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if populated_booking["user_id"] != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Not authorized to view this booking")
        return to_serializable(populated_booking)

    async def create_booking(self, booking_data: dict, db, current_user: UserInDB):
        user_id = ObjectId(current_user.id)
        show_id_raw = booking_data.get("show_id")
        seat_numbers = booking_data.get("seat_numbers")
        snacks_items = booking_data.get("snacks_items", [])
        parking_charges = booking_data.get("parking_charges", 0)

        if show_id_raw is None or show_id_raw == "" or not seat_numbers or not isinstance(seat_numbers, list) or len(seat_numbers) == 0:
            raise HTTPException(status_code=400, detail="Show ID and seat numbers are required.")
        oid = _maybe_object_id(show_id_raw)
        iid = _maybe_int(show_id_raw)
        show_query = {"$or": [{"_id": show_id_raw}]}
        if oid is not None:
            show_query["$or"].append({"_id": oid})
        if iid is not None:
            show_query["$or"].append({"_id": iid})
        show = await db.shows.find_one(show_query)
        if not show:
            raise HTTPException(status_code=404, detail="Show not found.")
        if not show.get("is_active", True) or show["show_datetime"] < datetime.utcnow():
            raise HTTPException(status_code=400, detail="Cannot book seats for this show.")

        ss_query = {"$or": [{"show_id": show_id_raw}, {"show_id": show.get("_id")}]}
        if oid is not None:
            ss_query["$or"].append({"show_id": oid})
        if iid is not None:
            ss_query["$or"].append({"show_id": iid})
        show_seat_doc = await db.show_seats.find_one(ss_query)
        if not show_seat_doc:
            raise HTTPException(status_code=404, detail="Seat layout for this show not found.")

        base_amount = 0
        seats_to_book = []
        unavailable_seats = []
        for seat_number in seat_numbers:
            seat_in_show_seat = None
            for seat in show_seat_doc["seats"]:
                if seat["seat_number"] == seat_number:
                    seat_in_show_seat = seat
                    break
            if not seat_in_show_seat or seat_in_show_seat["status"] != "available":
                unavailable_seats.append(seat_number)
            else:
                seat_price = show["normal_price"]
                if seat_in_show_seat["seat_type"] == "premium":
                    seat_price = show["premium_price"]
                seats_to_book.append({
                    "seat_number": seat_number,
                    "seat_type": seat_in_show_seat["seat_type"],
                    "price_at_booking": seat_price,
                })
                base_amount += seat_price
        if unavailable_seats:
            raise HTTPException(status_code=409, detail=f"The following seats are no longer available: {', '.join(unavailable_seats)}")

        snacks_items_processed = []
        snacks_total = 0
        if snacks_items and isinstance(snacks_items, list) and len(snacks_items) > 0:
            snack_price_map = {"Popcorn": 150, "Coke": 80, "Nachos": 200}
            for snack in snacks_items:
                price = snack_price_map.get(snack["name"])
                if price:
                    total_price = price * snack["quantity"]
                    snacks_items_processed.append({
                        "name": snack["name"],
                        "quantity": snack["quantity"],
                        "price_per_item": price,
                        "total_price": total_price,
                    })
                    snacks_total += total_price

        convenience_fee = max(30, round(base_amount * 0.05))
        final_amount = base_amount + convenience_fee + snacks_total + parking_charges

        new_booking = {
            "_id": ObjectId(),
            "user_id": user_id,
            "show_id": show.get("_id"),
            "seats_booked": seats_to_book,
            "base_amount": base_amount,
            "snacks_items": snacks_items_processed,
            "parking_charges": parking_charges,
            "convenience_fee": convenience_fee,
            "final_amount": final_amount,
            "status": "confirmed",
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
        await db.bookings.insert_one(new_booking)

        for seat in show_seat_doc["seats"]:
            if seat["seat_number"] in seat_numbers:
                seat["status"] = "booked"
                seat["booking_id"] = new_booking["_id"]
        await db.show_seats.update_one({"_id": show_seat_doc["_id"]}, {"$set": {"seats": show_seat_doc["seats"]}})

        populated_booking = await self._get_booking_details_with_relations(str(new_booking["_id"]), db)
        return populated_booking

    async def cancel_booking(self, booking_id: str, db, current_user: UserInDB):
        booking_id_obj = ObjectId(booking_id)
        user_id = current_user.id
        user_role = current_user.role

        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if str(booking["user_id"]) != user_id and user_role != "admin":
            raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")
        show = await db.shows.find_one({"_id": booking["show_id"]})
        if not show:
            raise HTTPException(status_code=404, detail="Associated show not found.")
        five_hours_before_show = show["show_datetime"] - timedelta(hours=5)
        if datetime.utcnow() >= five_hours_before_show and user_role != "admin":
            raise HTTPException(status_code=400, detail="Cancellation is only allowed up to 5 hours before the showtime.")

        await db.bookings.update_one({"_id": booking_id_obj}, {"$set": {"status": "cancelled", "updated_at": datetime.utcnow()}})

        show_seat_doc = await db.show_seats.find_one({"show_id": booking["show_id"]})
        seat_numbers = []
        if show_seat_doc:
            seat_numbers = [seat["seat_number"] for seat in booking["seats_booked"]]
            for seat in show_seat_doc["seats"]:
                if seat["seat_number"] in seat_numbers:
                    seat["status"] = "available"
                    seat["booking_id"] = None
            await db.show_seats.update_one({"_id": show_seat_doc["_id"]}, {"$set": {"seats": show_seat_doc["seats"]}})
        print(f"Booking {booking_id} cancelled by user {user_id}. Seats freed: {seat_numbers}")
        return {"message": "Booking cancelled successfully"}

    async def partial_cancel_booking(self, booking_id: str, seat_cancel_request: dict, db, current_user: UserInDB):
        booking_id_obj = ObjectId(booking_id)
        user_id = current_user.id
        user_role = current_user.role

        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if str(booking["user_id"]) != user_id and user_role != "admin":
            raise HTTPException(status_code=403, detail="Not authorized to modify this booking")
        if booking["status"] in ["cancelled", "refunded"]:
            raise HTTPException(status_code=400, detail="Cannot modify a cancelled or refunded booking.")
        show = await db.shows.find_one({"_id": booking["show_id"]})
        if not show:
            raise HTTPException(status_code=404, detail="Associated show not found.")
        five_hours_before_show = show["show_datetime"] - timedelta(hours=5)
        if datetime.utcnow() >= five_hours_before_show and user_role != "admin":
            raise HTTPException(status_code=400, detail="Partial cancellation is only allowed up to 5 hours before the showtime.")

        seat_numbers_to_cancel = seat_cancel_request.get("seat_numbers", [])
        if not seat_numbers_to_cancel:
            raise HTTPException(status_code=400, detail="No seat numbers specified for cancellation.")
        booked_seat_numbers = [seat["seat_number"] for seat in booking["seats_booked"]]
        invalid_seats = [seat for seat in seat_numbers_to_cancel if seat not in booked_seat_numbers]
        if invalid_seats:
            raise HTTPException(status_code=400, detail=f"The following seats are not part of this booking: {', '.join(invalid_seats)}")
        if len(seat_numbers_to_cancel) >= len(booking["seats_booked"]):
            raise HTTPException(status_code=400, detail="Cannot cancel all seats. Use full cancellation instead.")

        cancelled_seats_data = [seat for seat in booking["seats_booked"] if seat["seat_number"] in seat_numbers_to_cancel]
        refund_amount = sum(seat["price_at_booking"] for seat in cancelled_seats_data)
        remaining_seats = [seat for seat in booking["seats_booked"] if seat["seat_number"] not in seat_numbers_to_cancel]
        new_base_amount = sum(seat["price_at_booking"] for seat in remaining_seats)
        new_convenience_fee = max(30, round(new_base_amount * 0.05))
        new_final_amount = new_base_amount + new_convenience_fee + booking.get("parking_charges", 0)
        if booking.get("snacks_items"):
            snacks_total = sum(item["total_price"] for item in booking["snacks_items"])
            new_final_amount += snacks_total
        await db.bookings.update_one(
            {"_id": booking_id_obj},
            {
                "$set": {
                    "seats_booked": remaining_seats,
                    "base_amount": new_base_amount,
                    "convenience_fee": new_convenience_fee,
                    "final_amount": new_final_amount,
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        show_seat_doc = await db.show_seats.find_one({"show_id": booking["show_id"]})
        if show_seat_doc:
            for seat in show_seat_doc["seats"]:
                if seat["seat_number"] in seat_numbers_to_cancel:
                    seat["status"] = "available"
                    seat["booking_id"] = None
            await db.show_seats.update_one({"_id": show_seat_doc["_id"]}, {"$set": {"seats": show_seat_doc["seats"]}})
        print(
            f"Partial cancellation for booking {booking_id} by user {user_id}. Seats cancelled: {seat_numbers_to_cancel}, Refund: {refund_amount}"
        )
        return {
            "message": f"Successfully cancelled {len(seat_numbers_to_cancel)} seats",
            "cancelled_seats": seat_numbers_to_cancel,
            "refund_amount": refund_amount,
            "new_total": new_final_amount,
        }

    async def get_booking_qr_code(self, booking_id: str, db, current_user: UserInDB) -> Dict[str, str]:
        booking_id_obj = ObjectId(booking_id)
        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if str(booking["user_id"]) != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Not authorized to view this booking")
        qr_code = booking.get("qr_code")
        if not qr_code:
            qr_data = f"BOOKING:{booking_id}:USER:{current_user.id}:SHOW:{str(booking['show_id'])}"
            qr_code = generate_qr_code(qr_data)
            await db.bookings.update_one({"_id": booking_id_obj}, {"$set": {"qr_code": qr_code}})
        return {"qrCode": qr_code}
