from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import uuid
import qrcode
import io
import base64

from bson import ObjectId

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.booking_schema import (
    BookingCreate, BookingUpdate, BookingResponse, BookingInDB
)
from ..schemas.user_schema import UserInDB
from ..utils.serialization import to_serializable

router = APIRouter()

def _maybe_object_id(id_str):
    """Return ObjectId(id_str) if id_str is a valid 24-hex string; else None."""
    try:
        if isinstance(id_str, str) and len(id_str) == 24:
            return ObjectId(id_str)
    except Exception:
        pass
    return None

def _maybe_int(v):
    """Return int(v) if v is a numeric string; else None. If already int, return it."""
    try:
        if isinstance(v, int):
            return v
        if isinstance(v, str) and v.isdigit():
            return int(v)
    except Exception:
        pass
    return None

def normalize_booking(booking: dict) -> dict:
    """Convert MongoDB ObjectId fields to strings for Booking responses."""
    if not booking:
        return booking
    if "_id" in booking and isinstance(booking.get("_id"), ObjectId):
        booking["_id"] = str(booking["_id"])
    if "user_id" in booking and isinstance(booking.get("user_id"), ObjectId):
        booking["user_id"] = str(booking["user_id"])
    if "show_id" in booking and isinstance(booking.get("show_id"), ObjectId):
        booking["show_id"] = str(booking["show_id"])
    return booking

async def get_booking_details_with_relations(booking_id: str, db) -> Optional[Dict[str, Any]]:
    """Helper to get booking details with populated references (equivalent to Node.js getBookingDetailsWithRelations)"""
    try:
        # Convert string ID to ObjectId if needed
        if isinstance(booking_id, str):
            booking_id = ObjectId(booking_id)
        
        # Get booking with populated user details
        booking_pipeline = [
            {"$match": {"_id": booking_id}},
            {
                "$lookup": {
                    "from": "users",
                    "localField": "user_id",
                    "foreignField": "_id",
                    "as": "user_details",
                    "pipeline": [{"$project": {"name": 1, "email": 1, "phone": 1}}]
                }
            },
            {"$unwind": {"path": "$user_details", "preserveNullAndEmptyArrays": True}},
            {
                "$lookup": {
                    "from": "shows",
                    "localField": "show_id",
                    "foreignField": "_id",
                    "as": "show_details"
                }
            },
            {"$unwind": {"path": "$show_details", "preserveNullAndEmptyArrays": True}}
        ]
        
        booking_result = await db.bookings.aggregate(booking_pipeline).to_list(length=1)
        if not booking_result:
            return None
            
        booking = booking_result[0]
        
        # Populate movie, screen, and theatre details from the show
        if "show_details" in booking and booking["show_details"]:
            show = booking["show_details"]
            
            # Get movie details
            if "movie_id" in show:
                movie = await db.movies.find_one({"_id": show["movie_id"]})
                if movie:
                    if not isinstance(movie.get("_id"), str):
                        movie["_id"] = str(movie["_id"])
                    show["movie_details"] = movie
            
            # Get screen details
            if "screen_id" in show:
                screen = await db.screens.find_one({"_id": show["screen_id"]})
                if screen:
                    # Coerce ids to strings for frontend
                    if not isinstance(screen.get("_id"), str):
                        screen["_id"] = str(screen["_id"])
                    if screen.get("theatre_id") is not None and not isinstance(screen.get("theatre_id"), str):
                        try:
                            screen["theatre_id"] = str(screen["theatre_id"])
                        except Exception:
                            pass
                    show["screen_details"] = screen

            # Get theatre details (prefer show.theatre_id, else screen.theatre_id)
            theatre_id = show.get("theatre_id")
            if not theatre_id and show.get("screen_details"):
                theatre_id = show["screen_details"].get("theatre_id")
            if theatre_id is not None:
                theatre = await db.theatres.find_one({"_id": theatre_id})
                if not theatre:
                    # Try matching by ObjectId if string provided, or by string if ObjectId stored
                    try:
                        theatre = await db.theatres.find_one({"_id": ObjectId(str(theatre_id))})
                    except Exception:
                        pass
                if theatre:
                    if not isinstance(theatre.get("_id"), str):
                        theatre["_id"] = str(theatre["_id"])
                    show["theatre_details"] = theatre

            # Replace raw show_id with the populated show object for frontend compatibility
            booking["show_id"] = show
            # Remove the temporary field
            try:
                del booking["show_details"]
            except KeyError:
                pass
        
        return to_serializable(normalize_booking(booking))
        
    except Exception as e:
        print(f"Error in get_booking_details_with_relations: {str(e)}")
        return None



@router.get("/my", response_model=List[dict])
async def get_user_bookings(
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get all bookings for the logged-in user (equivalent to Node.js getUserBookings)"""
    try:
        # Access the user ID correctly from UserInDB model
        user_id_str = current_user.id
        print(f"Getting bookings for user: {user_id_str}")
        
        # Convert user ID to ObjectId
        user_id = ObjectId(user_id_str)
        print(f"Searching for bookings with user_id: {user_id}")
        
        # Get user's bookings sorted by creation date (most recent first)
        bookings_cursor = db.bookings.find({"user_id": user_id}).sort("created_at", -1)
        bookings = await bookings_cursor.to_list(length=None)
        print(f"Found {len(bookings)} bookings")
        
        # If no bookings found, return empty list
        if not bookings:
            return []
        
        # Populate related details (show, movie, screen/theatre) for each booking
        populated_bookings = []
        for booking in bookings:
            populated = await get_booking_details_with_relations(str(booking["_id"]), db)
            if populated:
                populated_bookings.append(populated)
            else:
                # Fallback to normalized booking if population fails
                populated_bookings.append(normalize_booking(booking))
        
        return to_serializable(populated_bookings)
        
    except Exception as e:
        print(f"Error in get_user_bookings: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Server Error: {str(e)}"
        )

@router.get("", response_model=List[dict], include_in_schema=False)
@router.get("/", response_model=List[dict])
async def get_all_bookings_admin(
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get all bookings for admin (equivalent to Node.js getAllBookingsAdmin)"""
    try:
        bookings = await db.bookings.find({}).sort("created_at", -1).to_list(length=None)
        
        # Populate details for each booking
        populated_bookings = []
        for booking in bookings:
            populated_booking = await get_booking_details_with_relations(str(booking["_id"]), db)
            if populated_booking:
                populated_bookings.append(populated_booking)
        
        return to_serializable(populated_bookings)
        
    except Exception as e:
        print(f"Error in get_all_bookings_admin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.get("/{booking_id}")
async def get_booking_by_id(
    booking_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get single booking by ID (equivalent to Node.js getBookingById)"""
    try:
        # Get populated booking details
        populated_booking = await get_booking_details_with_relations(booking_id, db)
        if not populated_booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found"
            )
        
        # Check authorization: Only booking owner or admin can view
        if populated_booking["user_id"] != current_user.id and current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this booking"
            )
        
        return to_serializable(populated_booking)
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in get_booking_by_id: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.post("", include_in_schema=False)
@router.post("/")
async def create_booking(
    booking_data: dict,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Create a new booking (equivalent to Node.js createBooking with comprehensive logic)"""
    try:
        user_id = ObjectId(current_user.id)
        show_id_raw = booking_data.get("show_id")
        seat_numbers = booking_data.get("seat_numbers")
        snacks_items = booking_data.get("snacks_items", [])
        parking_charges = booking_data.get("parking_charges", 0)
        
        # --- 1. Basic Validation ---
        if show_id_raw is None or show_id_raw == "" or not seat_numbers or not isinstance(seat_numbers, list) or len(seat_numbers) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Show ID and seat numbers are required."
            )
        # --- 2. Fetch Show and Seat details ---
        oid = _maybe_object_id(show_id_raw)
        iid = _maybe_int(show_id_raw)
        show_query = {"$or": [{"_id": show_id_raw}]}
        if oid is not None:
            show_query["$or"].append({"_id": oid})
        if iid is not None:
            show_query["$or"].append({"_id": iid})
        show = await db.shows.find_one(show_query)
        if not show:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Show not found."
            )
        
        # Check if show is active and not in the past
        if not show.get("is_active", True) or show["show_datetime"] < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot book seats for this show."
            )
        
        # Fetch show seat document (match stored type int/str/ObjectId)
        ss_query = {"$or": [
            {"show_id": show_id_raw},
            {"show_id": show.get("_id")},
        ]}
        if oid is not None:
            ss_query["$or"].append({"show_id": oid})
        if iid is not None:
            ss_query["$or"].append({"show_id": iid})
        show_seat_doc = await db.show_seats.find_one(ss_query)
        if not show_seat_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seat layout for this show not found."
            )
        
        # --- 3. Check Seat Availability and Calculate Pricing ---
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
                    "price_at_booking": seat_price
                })
                base_amount += seat_price
        
        if unavailable_seats:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"The following seats are no longer available: {', '.join(unavailable_seats)}"
            )
        
        # --- 4. Calculate Final Pricing (Snacks, Fees, etc.) ---
        snacks_items_processed = []
        snacks_total = 0
        
        if snacks_items and isinstance(snacks_items, list) and len(snacks_items) > 0:
            # Hardcoded snack prices (in real app, fetch from database)
            snack_price_map = {
                "Popcorn": 150,
                "Coke": 80,
                "Nachos": 200
            }
            
            for snack in snacks_items:
                price = snack_price_map.get(snack["name"])
                if price:
                    total_price = price * snack["quantity"]
                    snacks_items_processed.append({
                        "name": snack["name"],
                        "quantity": snack["quantity"],
                        "price_per_item": price,
                        "total_price": total_price
                    })
                    snacks_total += total_price
        
        convenience_fee = max(30, round(base_amount * 0.05))
        final_amount = base_amount + convenience_fee + snacks_total + parking_charges
        
        # --- 5. Create Booking and Update Seats ---
        new_booking = {
            "_id": ObjectId(),
            "user_id": user_id,
            # Persist show_id exactly as stored in the shows collection to keep types aligned
            "show_id": show.get("_id"),
            "seats_booked": seats_to_book,
            "base_amount": base_amount,
            "snacks_items": snacks_items_processed,
            "parking_charges": parking_charges,
            "convenience_fee": convenience_fee,
            "final_amount": final_amount,
            "status": "confirmed",
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        
        await db.bookings.insert_one(new_booking)
        
        # Update the status of the booked seats in the ShowSeat document
        for seat in show_seat_doc["seats"]:
            if seat["seat_number"] in seat_numbers:
                seat["status"] = "booked"
                seat["booking_id"] = new_booking["_id"]
        
        await db.show_seats.update_one(
            {"_id": show_seat_doc["_id"]},
            {"$set": {"seats": show_seat_doc["seats"]}}
        )
        
        # --- 6. Respond with populated booking details ---
        populated_booking = await get_booking_details_with_relations(str(new_booking["_id"]), db)
        return populated_booking
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in create_booking: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.put("/{booking_id}/status")
async def cancel_booking(
    booking_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Cancel a full booking (equivalent to Node.js cancelBooking with 5-hour window enforcement)"""
    try:
        booking_id_obj = ObjectId(booking_id)
        user_id = current_user.id
        user_role = current_user.role
        
        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found"
            )
        
        # Authorization: Only booking owner or admin can cancel
        if str(booking["user_id"]) != user_id and user_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to cancel this booking"
            )
        
        # Check if already cancelled or refunded
        if booking["status"] in ["cancelled", "refunded"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Booking is already cancelled or refunded."
            )
        
        # Get associated show details for time check
        show = await db.shows.find_one({"_id": booking["show_id"]})
        if not show:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated show not found."
            )
        
        # 5-hour cancellation window check
        five_hours_before_show = show["show_datetime"] - timedelta(hours=5)
        if datetime.utcnow() >= five_hours_before_show and user_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cancellation is only allowed up to 5 hours before the showtime."
            )
        
        # Update booking status
        await db.bookings.update_one(
            {"_id": booking_id_obj},
            {
                "$set": {
                    "status": "cancelled",
                    "updated_at": datetime.utcnow()
                }
            }
        )
        
        # Update ShowSeat statuses: Mark all seats from this booking as 'available'
        show_seat_doc = await db.show_seats.find_one({"show_id": booking["show_id"]})
        if show_seat_doc:
            seat_numbers = [seat["seat_number"] for seat in booking["seats_booked"]]
            for seat in show_seat_doc["seats"]:
                if seat["seat_number"] in seat_numbers:
                    seat["status"] = "available"
                    seat["booking_id"] = None
            
            await db.show_seats.update_one(
                {"_id": show_seat_doc["_id"]},
                {"$set": {"seats": show_seat_doc["seats"]}}
            )
        
        # Log seat operation (in real app, you might want to create a SeatOperation record)
        print(f"Booking {booking_id} cancelled by user {user_id}. Seats freed: {seat_numbers}")
        
        return {"message": "Booking cancelled successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in cancel_booking: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.put("/{booking_id}/cancel-seats")
async def partial_cancel_booking(
    booking_id: str,
    seat_cancel_request: dict,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Partial cancellation of seats within a booking (equivalent to Node.js partialCancelBooking)"""
    try:
        booking_id_obj = ObjectId(booking_id)
        user_id = current_user.id
        user_role = current_user.role
        
        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found"
            )
        
        # Authorization: Only booking owner or admin can cancel
        if str(booking["user_id"]) != user_id and user_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to modify this booking"
            )
        
        # Check if booking is in a cancellable state
        if booking["status"] in ["cancelled", "refunded"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot modify a cancelled or refunded booking."
            )
        
        # Get associated show details for time check
        show = await db.shows.find_one({"_id": booking["show_id"]})
        if not show:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated show not found."
            )
        
        # 5-hour cancellation window check
        five_hours_before_show = show["show_datetime"] - timedelta(hours=5)
        if datetime.utcnow() >= five_hours_before_show and user_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Partial cancellation is only allowed up to 5 hours before the showtime."
            )
        
        seat_numbers_to_cancel = seat_cancel_request.get("seat_numbers", [])
        if not seat_numbers_to_cancel:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No seat numbers specified for cancellation."
            )
        
        # Validate that the seats to cancel belong to this booking
        booked_seat_numbers = [seat["seat_number"] for seat in booking["seats_booked"]]
        invalid_seats = [seat for seat in seat_numbers_to_cancel if seat not in booked_seat_numbers]
        if invalid_seats:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"The following seats are not part of this booking: {', '.join(invalid_seats)}"
            )
        
        # Ensure at least one seat remains after cancellation
        if len(seat_numbers_to_cancel) >= len(booking["seats_booked"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot cancel all seats. Use full cancellation instead."
            )
        
        # Calculate refund amount for cancelled seats
        cancelled_seats_data = [seat for seat in booking["seats_booked"] if seat["seat_number"] in seat_numbers_to_cancel]
        refund_amount = sum(seat["price_at_booking"] for seat in cancelled_seats_data)
        
        # Update booking: Remove cancelled seats and adjust amounts
        remaining_seats = [seat for seat in booking["seats_booked"] if seat["seat_number"] not in seat_numbers_to_cancel]
        new_base_amount = sum(seat["price_at_booking"] for seat in remaining_seats)
        new_convenience_fee = max(30, round(new_base_amount * 0.05))
        new_final_amount = new_base_amount + new_convenience_fee + booking.get("parking_charges", 0)
        
        # Add snacks total if present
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
                    "updated_at": datetime.utcnow()
                }
            }
        )
        
        # Update ShowSeat statuses: Mark cancelled seats as 'available'
        show_seat_doc = await db.show_seats.find_one({"show_id": booking["show_id"]})
        if show_seat_doc:
            for seat in show_seat_doc["seats"]:
                if seat["seat_number"] in seat_numbers_to_cancel:
                    seat["status"] = "available"
                    seat["booking_id"] = None
            
            await db.show_seats.update_one(
                {"_id": show_seat_doc["_id"]},
                {"$set": {"seats": show_seat_doc["seats"]}}
            )
        
        # Log seat operation
        print(f"Partial cancellation for booking {booking_id} by user {user_id}. Seats cancelled: {seat_numbers_to_cancel}, Refund: {refund_amount}")
        
        return {
            "message": f"Successfully cancelled {len(seat_numbers_to_cancel)} seats",
            "cancelled_seats": seat_numbers_to_cancel,
            "refund_amount": refund_amount,
            "new_total": new_final_amount
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in partial_cancel_booking: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.get("/{booking_id}/qr-code")
async def get_booking_qr_code(
    booking_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get booking QR code (equivalent to Node.js getBookingQrCode)"""
    try:
        booking_id_obj = ObjectId(booking_id)
        booking = await db.bookings.find_one({"_id": booking_id_obj})
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found"
            )
        
        # Check if user owns the booking or is admin
        if str(booking["user_id"]) != current_user.id and current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this booking"
            )
        
        # Generate QR code if not exists
        qr_code = booking.get("qr_code")
        if not qr_code:
            qr_data = f"BOOKING:{booking_id}:USER:{current_user.id}:SHOW:{str(booking['show_id'])}"
            qr_code = generate_qr_code(qr_data)
            
            # Update booking with QR code
            await db.bookings.update_one(
                {"_id": booking_id_obj},
                {"$set": {"qr_code": qr_code}}
            )
        
        return {"qrCode": qr_code}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in get_booking_qr_code: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

def generate_qr_code(data: str) -> str:
    """Generate QR code as base64 string (equivalent to Node.js generate_qr_code)"""
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    
    img_base64 = base64.b64encode(buffer.getvalue()).decode()
    return f"data:image/png;base64,{img_base64}"
