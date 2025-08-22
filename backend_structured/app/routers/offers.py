from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None  # fallback when bson is unavailable
import uuid

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.common_schema import (
    OfferCreate, OfferUpdate, OfferResponse
)
from ..schemas.user_schema import UserInDB

router = APIRouter()

# ---------------------------------
# Helpers to map snake_case <-> camelCase
# ---------------------------------
def _id_query(id_str: str) -> Dict[str, Any]:
    ors = [{"_id": id_str}]
    if ObjectId is not None:
        try:
            ors.append({"_id": ObjectId(id_str)})
        except Exception:
            pass
    return {"$or": ors}
def _parse_dt(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    try:
        s = str(v)
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None

def _to_snake_offer(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Map an internal offer document (camelCase) to the Angular snake_case shape."""
    if not doc:
        return {}
    # Read values from either camelCase or snake_case
    discount_type = doc.get("discountType", doc.get("discount_type"))
    discount_value = doc.get("discountValue", doc.get("discount_value"))
    min_amount = doc.get("minOrderAmount", doc.get("min_amount", 0.0))
    max_discount = doc.get("maxDiscountAmount", doc.get("max_discount"))
    valid_from_dt = _parse_dt(doc.get("validFrom", doc.get("valid_from")))
    valid_to_dt = _parse_dt(doc.get("validTo", doc.get("valid_to")))
    is_active = doc.get("isActive", doc.get("is_active", True))
    created_at_dt = _parse_dt(doc.get("createdAt", doc.get("created_at")))
    _id_val = doc.get("_id")
    return {
        "_id": str(_id_val) if _id_val is not None else None,
        "code": doc.get("code"),
        "title": doc.get("title"),
        "discount_type": discount_type,
        "discount_value": discount_value,
        "min_amount": min_amount,
        "max_discount": max_discount,
        "valid_from": valid_from_dt.isoformat() if valid_from_dt else None,
        "valid_to": valid_to_dt.isoformat() if valid_to_dt else None,
        "is_active": is_active,
        "created_at": created_at_dt.isoformat() if created_at_dt else None,
    }

def _from_snake_offer(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Map an Angular snake_case payload to internal camelCase offer document."""
    if not payload:
        return {}
    # Parse dates if provided as strings
    def parse_dt(v):
        if v is None:
            return None
        if isinstance(v, datetime):
            return v
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except Exception:
            return None

    return {
        "_id": payload.get("_id") or payload.get("id"),
        "code": payload.get("code"),
        "title": payload.get("title"),
        "discountType": payload.get("discount_type"),
        "discountValue": payload.get("discount_value"),
        "minOrderAmount": payload.get("min_amount", 0.0),
        "maxDiscountAmount": payload.get("max_discount"),
        "validFrom": parse_dt(payload.get("valid_from")),
        "validTo": parse_dt(payload.get("valid_to")),
        "usageLimit": payload.get("usage_limit"),
        "usedCount": payload.get("used_count", 0),
        "isActive": payload.get("is_active", True),
        # Optional filters sent by other UIs; keep if present
        "applicableMovies": payload.get("applicable_movies", []) or [],
        "applicableTheatres": payload.get("applicable_theatres", []) or [],
    }

@router.get("/")
@router.get("")
async def get_all_offers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    is_active: bool = True,
    db = Depends(get_database)
):
    """Get all offers"""
    # Support both schemas for active flag
    filter_query: Dict[str, Any] = {}
    if is_active:
        filter_query["$or"] = [{"isActive": True}, {"is_active": True}]

    # Fetch and then apply date window filtering in Python to handle string dates too
    cursor = db.offers.find(filter_query).skip(skip).limit(limit)
    offers = await cursor.to_list(length=limit)

    if is_active:
        now = datetime.now(timezone.utc)
        def within_dates(doc):
            vf = _parse_dt(doc.get("validFrom", doc.get("valid_from")))
            vt = _parse_dt(doc.get("validTo", doc.get("valid_to")))
            # If dates are missing or unparsable, include (matches Node's leniency)
            if not vf or not vt:
                return True
            # normalize to aware UTC for comparison
            if vf.tzinfo is None:
                vf = vf.replace(tzinfo=timezone.utc)
            if vt.tzinfo is None:
                vt = vt.replace(tzinfo=timezone.utc)
            return vf <= now <= vt
        offers = [o for o in offers if within_dates(o)]

    # Return in snake_case shape expected by Angular admin UI
    return [_to_snake_offer(offer) for offer in offers]

@router.get("/{offer_id}", response_model=OfferResponse)
async def get_offer_by_id(offer_id: str, db = Depends(get_database)):
    """Get offer by ID"""
    offer = await db.offers.find_one(_id_query(offer_id))
    if not offer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )
    
    return OfferResponse(**offer)

@router.get("/code/{offer_code}", response_model=OfferResponse)
async def get_offer_by_code(offer_code: str, db = Depends(get_database)):
    """Get offer by code"""
    offer = await db.offers.find_one({"code": offer_code, "isActive": True})
    if not offer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found or expired"
        )
    
    # Check if offer is within valid date range
    current_time = datetime.utcnow()
    if offer["validFrom"] > current_time or offer["validTo"] < current_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer is not currently valid"
        )
    
    # Check usage limit
    if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer usage limit exceeded"
        )
    
    return OfferResponse(**offer)

@router.post("/")
@router.post("")
async def create_offer(
    payload: Dict[str, Any] = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new offer (Admin only)"""
    offer_doc = _from_snake_offer(payload)
    # Generate an ID if not provided
    if not offer_doc.get("_id"):
        offer_doc["_id"] = str(uuid.uuid4())

    # Check if offer ID already exists
    existing_offer = await db.offers.find_one({"_id": offer_doc["_id"]})
    if existing_offer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer ID already exists"
        )
    
    # Check if offer code already exists
    existing_code = await db.offers.find_one({"code": offer_doc.get("code")})
    if existing_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer code already exists"
        )
    
    # Validate dates
    if not offer_doc.get("validFrom") or not offer_doc.get("validTo"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="valid_from and valid_to are required"
        )
    if offer_doc["validFrom"] >= offer_doc["validTo"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid from date must be before valid to date"
        )
    
    # Create offer document
    offer_dict = {k: v for k, v in offer_doc.items() if v is not None}
    offer_dict["createdAt"] = offer_dict["updatedAt"] = datetime.utcnow()
    
    # Insert offer
    await db.offers.insert_one(offer_dict)
    
    return _to_snake_offer(offer_dict)

@router.put("/{offer_id}")
async def update_offer(
    offer_id: str,
    payload: Dict[str, Any] = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update offer (Admin only)"""
    # Check if offer exists
    existing_offer = await db.offers.find_one(_id_query(offer_id))
    if not existing_offer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )
    
    # Normalize incoming payload
    offer_update_doc = _from_snake_offer(payload)

    # Check if new code conflicts with existing offer
    if offer_update_doc.get("code"):
        code_val = offer_update_doc.get("code")
        current_code = existing_offer.get("code")
        # Only check for conflicts if the code is actually changing
        if code_val != current_code:
            existing_code = await db.offers.find_one({"code": code_val})
            if existing_code:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Offer code already exists"
                )
    
    # Validate dates if provided
    update_data = {k: v for k, v in offer_update_doc.items() if v is not None}
    # Never allow changing immutable identifiers/created fields via update
    update_data.pop("_id", None)
    update_data.pop("id", None)
    # Keep createdAt/created_at immutable
    update_data.pop("createdAt", None)
    update_data.pop("created_at", None)
    if "validFrom" in update_data or "validTo" in update_data:
        # Pull existing values (support both camelCase and snake_case in DB)
        existing_vf = existing_offer.get("validFrom", existing_offer.get("valid_from"))
        existing_vt = existing_offer.get("validTo", existing_offer.get("valid_to"))
        # Use updated values if provided, else fallback to existing
        valid_from = update_data.get("validFrom", existing_vf)
        valid_to = update_data.get("validTo", existing_vt)
        # Normalize/parse strings to datetime if necessary
        vf_dt = _parse_dt(valid_from)
        vt_dt = _parse_dt(valid_to)
        # Only compare when both dates are present and parsed
        if vf_dt and vt_dt and vf_dt >= vt_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Valid from date must be before valid to date"
            )
    
    # Update offer
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.offers.update_one(
            _id_query(offer_id),
            {"$set": update_data}
        )
    
    # Return updated offer in snake_case
    updated_offer = await db.offers.find_one(_id_query(offer_id))
    return _to_snake_offer(updated_offer)

@router.delete("/{offer_id}")
async def delete_offer(
    offer_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete offer (Admin only)"""
    # Check if offer exists
    existing_offer = await db.offers.find_one(_id_query(offer_id))
    if not existing_offer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )
    await db.offers.delete_one(_id_query(offer_id))
    
    return {"message": "Offer deleted successfully"}

@router.post("/{offer_id}/use")
async def use_offer(
    offer_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Use/apply an offer (increment usage count)"""
    # Check if offer exists
    offer = await db.offers.find_one({"_id": offer_id})
    if not offer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer not found"
        )
    
    # Validate offer
    current_time = datetime.utcnow()
    if not offer["isActive"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer is not active"
        )
    
    if offer["validFrom"] > current_time or offer["validTo"] < current_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer is not currently valid"
        )
    
    if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offer usage limit exceeded"
        )
    
    # Increment usage count
    await db.offers.update_one(
        {"_id": offer_id},
        {"$inc": {"usedCount": 1}, "$set": {"updatedAt": datetime.utcnow()}}
    )
    
    return {"message": "Offer applied successfully"}

@router.post("/validate")
async def validate_offer(
    offer_code: str,
    order_amount: float,
    movie_id: Optional[str] = None,
    theatre_id: Optional[str] = None,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Validate if an offer can be applied to an order"""
    # Get offer by code
    offer = await db.offers.find_one({"code": offer_code, "isActive": True})
    if not offer:
        return {"valid": False, "message": "Offer not found or expired"}
    
    # Check date validity
    current_time = datetime.utcnow()
    if offer["validFrom"] > current_time or offer["validTo"] < current_time:
        return {"valid": False, "message": "Offer is not currently valid"}
    
    # Check usage limit
    if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
        return {"valid": False, "message": "Offer usage limit exceeded"}
    
    # Check minimum order amount
    if order_amount < offer["minOrderAmount"]:
        return {
            "valid": False, 
            "message": f"Minimum order amount of ₹{offer['minOrderAmount']} required"
        }
    
    # Check movie/theatre restrictions
    if movie_id and offer["applicableMovies"] and movie_id not in offer["applicableMovies"]:
        return {"valid": False, "message": "Offer not applicable to this movie"}
    
    if theatre_id and offer["applicableTheatres"] and theatre_id not in offer["applicableTheatres"]:
        return {"valid": False, "message": "Offer not applicable to this theatre"}
    
    # Calculate discount
    if offer["discountType"] == "percentage":
        discount = (order_amount * offer["discountValue"]) / 100
    else:  # fixed
        discount = offer["discountValue"]
    
    # Apply max discount limit if set
    if offer.get("maxDiscountAmount") and discount > offer["maxDiscountAmount"]:
        discount = offer["maxDiscountAmount"]
    
    return {
        "valid": True,
        "discount": discount,
        "finalAmount": order_amount - discount,
        "message": "Offer is valid"
    }
