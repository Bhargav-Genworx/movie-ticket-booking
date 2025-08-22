from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
import uuid

try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None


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
    if not doc:
        return {}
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
    if not payload:
        return {}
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
        "applicableMovies": payload.get("applicable_movies", []) or [],
        "applicableTheatres": payload.get("applicable_theatres", []) or [],
    }


class OffersController:
    async def list_offers(self, skip: int, limit: int, is_active: bool, db):
        filter_query: Dict[str, Any] = {}
        if is_active:
            filter_query["$or"] = [{"isActive": True}, {"is_active": True}]
        cursor = db.offers.find(filter_query).skip(skip).limit(limit)
        offers = await cursor.to_list(length=limit)
        if is_active:
            now = datetime.now(timezone.utc)
            def within_dates(doc):
                vf = _parse_dt(doc.get("validFrom", doc.get("valid_from")))
                vt = _parse_dt(doc.get("validTo", doc.get("valid_to")))
                if not vf or not vt:
                    return True
                if vf.tzinfo is None:
                    vf = vf.replace(tzinfo=timezone.utc)
                if vt.tzinfo is None:
                    vt = vt.replace(tzinfo=timezone.utc)
                return vf <= now <= vt
            offers = [o for o in offers if within_dates(o)]
        return [_to_snake_offer(o) for o in offers]

    async def get_offer(self, offer_id: str, db):
        offer = await db.offers.find_one({"$or": [{"_id": offer_id}]})
        if not offer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        return _to_snake_offer(offer)

    async def get_offer_by_code(self, offer_code: str, db):
        offer = await db.offers.find_one({"code": offer_code, "isActive": True})
        if not offer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found or expired")
        current_time = datetime.utcnow()
        if offer["validFrom"] > current_time or offer["validTo"] < current_time:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer is not currently valid")
        if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer usage limit exceeded")
        return _to_snake_offer(offer)

    async def create_offer(self, payload: Dict[str, Any], db):
        offer_doc = _from_snake_offer(payload)
        if not offer_doc.get("_id"):
            offer_doc["_id"] = str(uuid.uuid4())
        existing_offer = await db.offers.find_one({"_id": offer_doc["_id"]})
        if existing_offer:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer ID already exists")
        existing_code = await db.offers.find_one({"code": offer_doc.get("code")})
        if existing_code:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer code already exists")
        if not offer_doc.get("validFrom") or not offer_doc.get("validTo"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="valid_from and valid_to are required")
        if offer_doc["validFrom"] >= offer_doc["validTo"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid from date must be before valid to date")
        offer_dict = {k: v for k, v in offer_doc.items() if v is not None}
        offer_dict["createdAt"] = offer_dict["updatedAt"] = datetime.utcnow()
        await db.offers.insert_one(offer_dict)
        return _to_snake_offer(offer_dict)

    async def update_offer(self, offer_id: str, payload: Dict[str, Any], db):
        existing_offer = await db.offers.find_one({"$or": [{"_id": offer_id}]})
        if not existing_offer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        offer_update_doc = _from_snake_offer(payload)
        if offer_update_doc.get("code"):
            existing_code = await db.offers.find_one({"code": offer_update_doc.get("code"), "_id": {"$ne": offer_id}})
            if existing_code:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer code already exists")
        update_data = {k: v for k, v in offer_update_doc.items() if v is not None}
        if "validFrom" in update_data or "validTo" in update_data:
            valid_from = update_data.get("validFrom", existing_offer["validFrom"])
            valid_to = update_data.get("validTo", existing_offer["validTo"])
            if valid_from >= valid_to:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid from date must be before valid to date")
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.offers.update_one({"_id": offer_id}, {"$set": update_data})
        updated_offer = await db.offers.find_one({"_id": offer_id})
        return _to_snake_offer(updated_offer)

    async def delete_offer(self, offer_id: str, db):
        existing_offer = await db.offers.find_one({"$or": [{"_id": offer_id}]})
        if not existing_offer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        await db.offers.delete_one({"_id": offer_id})
        return {"message": "Offer deleted successfully"}

    async def use_offer(self, offer_id: str, db):
        offer = await db.offers.find_one({"_id": offer_id})
        if not offer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
        current_time = datetime.utcnow()
        if not offer.get("isActive", True):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer is not active")
        if offer["validFrom"] > current_time or offer["validTo"] < current_time:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer is not currently valid")
        if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Offer usage limit exceeded")
        await db.offers.update_one({"_id": offer_id}, {"$inc": {"usedCount": 1}, "$set": {"updatedAt": datetime.utcnow()}})
        return {"message": "Offer applied successfully"}

    async def validate_offer(self, offer_code: str, order_amount: float, movie_id: Optional[str], theatre_id: Optional[str], db):
        offer = await db.offers.find_one({"code": offer_code, "isActive": True})
        if not offer:
            return {"valid": False, "message": "Offer not found or expired"}
        current_time = datetime.utcnow()
        if offer["validFrom"] > current_time or offer["validTo"] < current_time:
            return {"valid": False, "message": "Offer is not currently valid"}
        if offer.get("usageLimit") and offer["usedCount"] >= offer["usageLimit"]:
            return {"valid": False, "message": "Offer usage limit exceeded"}
        if order_amount < offer["minOrderAmount"]:
            return {"valid": False, "message": f"Minimum order amount of ₹{offer['minOrderAmount']} required"}
        if movie_id and offer.get("applicableMovies") and movie_id not in offer["applicableMovies"]:
            return {"valid": False, "message": "Offer not applicable to this movie"}
        if theatre_id and offer.get("applicableTheatres") and theatre_id not in offer["applicableTheatres"]:
            return {"valid": False, "message": "Offer not applicable to this theatre"}
        if offer["discountType"] == "percentage":
            discount = (order_amount * offer["discountValue"]) / 100
        else:
            discount = offer["discountValue"]
        if offer.get("maxDiscountAmount") and discount > offer["maxDiscountAmount"]:
            discount = offer["maxDiscountAmount"]
        return {"valid": True, "discount": discount, "finalAmount": order_amount - discount, "message": "Offer is valid"}
