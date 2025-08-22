from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
try:
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover
    ObjectId = None
import uuid

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.common_schema import (
    BannerCreate, BannerUpdate, BannerResponse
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
def _to_snake_banner(doc: Dict[str, Any]) -> Dict[str, Any]:
    if not doc:
        return {}
    _id_val = doc.get("_id")
    # Parse dates (support strings or datetimes)
    def parse_dt(v):
        if v is None:
            return None
        if isinstance(v, datetime):
            return v
        try:
            return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except Exception:
            return None
    start_dt = parse_dt(doc.get("startDate", doc.get("start_date")))
    end_dt = parse_dt(doc.get("endDate", doc.get("end_date")))
    created_dt = parse_dt(doc.get("createdAt", doc.get("created_at")))
    created_by_val = doc.get("createdBy", doc.get("created_by"))
    if created_by_val is not None:
        try:
            created_by_val = str(created_by_val)
        except Exception:
            created_by_val = None
    return {
        "_id": str(_id_val) if _id_val is not None else None,
        "position": doc.get("displayOrder", doc.get("position", 0)),
        "title": doc.get("title"),
        "target_url": doc.get("linkUrl", doc.get("target_url")),
        "image_url": doc.get("imageUrl", doc.get("image_url")),
        "is_active": doc.get("isActive", doc.get("is_active", True)),
        "start_date": start_dt.isoformat() if start_dt else None,
        "end_date": end_dt.isoformat() if end_dt else None,
        "created_by": created_by_val,
        "created_at": created_dt.isoformat() if created_dt else None,
    }

def _from_snake_banner(payload: Dict[str, Any]) -> Dict[str, Any]:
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
        "displayOrder": payload.get("position", 0),
        "title": payload.get("title"),
        "linkUrl": payload.get("target_url"),
        "imageUrl": payload.get("image_url"),
        "isActive": payload.get("is_active", True),
        "startDate": parse_dt(payload.get("start_date")),
        "endDate": parse_dt(payload.get("end_date")),
        "createdBy": payload.get("created_by"),
    }

@router.get("/")
@router.get("")
async def get_all_banners(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    is_active: bool = True,
    db = Depends(get_database)
):
    """Get all banners"""
    # Accept both isActive and is_active flags
    filter_query: Dict[str, Any] = {}
    if is_active:
        filter_query["$or"] = [{"isActive": True}, {"is_active": True}]

    cursor = db.banners.find(filter_query).skip(skip).limit(limit).sort("displayOrder", 1)
    banners = await cursor.to_list(length=limit)
    return [_to_snake_banner(b) for b in banners]

@router.get("/{banner_id}", response_model=BannerResponse)
async def get_banner_by_id(banner_id: str, db = Depends(get_database)):
    """Get banner by ID"""
    banner = await db.banners.find_one(_id_query(banner_id))
    if not banner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Banner not found"
        )
    
    return BannerResponse(**banner)

@router.post("/")
@router.post("")
async def create_banner(
    payload: Dict[str, Any] = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Create a new banner (Admin only)"""
    banner_doc = _from_snake_banner(payload)
    if not banner_doc.get("_id"):
        banner_doc["_id"] = str(uuid.uuid4())

    # Check if banner ID already exists
    existing_banner = await db.banners.find_one({"_id": banner_doc["_id"]})
    if existing_banner:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Banner ID already exists"
        )
    
    # Create banner document
    banner_dict = {k: v for k, v in banner_doc.items() if v is not None}
    banner_dict["createdAt"] = banner_dict["updatedAt"] = datetime.utcnow()
    
    # Insert banner
    await db.banners.insert_one(banner_dict)
    
    return _to_snake_banner(banner_dict)

@router.put("/{banner_id}")
async def update_banner(
    banner_id: str,
    payload: Dict[str, Any] = Body(...),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update banner (Admin only)"""
    # Check if banner exists
    existing_banner = await db.banners.find_one(_id_query(banner_id))
    if not existing_banner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Banner not found"
        )
    
    # Update banner
    update_doc = _from_snake_banner(payload)
    update_data = {k: v for k, v in update_doc.items() if v is not None}
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.banners.update_one(
            _id_query(banner_id),
            {"$set": update_data}
        )
    
    # Return updated banner
    updated_banner = await db.banners.find_one(_id_query(banner_id))
    return _to_snake_banner(updated_banner)

@router.delete("/{banner_id}")
async def delete_banner(
    banner_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete banner (Admin only)"""
    # Check if banner exists
    existing_banner = await db.banners.find_one(_id_query(banner_id))
    if not existing_banner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Banner not found"
        )
    
    await db.banners.delete_one(_id_query(banner_id))
    return {"message": "Banner deleted successfully"}

@router.put("/{banner_id}/toggle")
async def toggle_banner_status(
    banner_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Toggle banner active status (Admin only)"""
    # Check if banner exists
    existing_banner = await db.banners.find_one({"_id": banner_id})
    if not existing_banner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Banner not found"
        )
    
    # Toggle status
    new_status = not existing_banner["isActive"]
    await db.banners.update_one(
        {"_id": banner_id},
        {"$set": {"isActive": new_status, "updatedAt": datetime.utcnow()}}
    )
    
    return {"message": f"Banner {'activated' if new_status else 'deactivated'} successfully"}
