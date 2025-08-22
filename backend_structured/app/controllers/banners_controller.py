from datetime import datetime
from typing import Dict, Any, List, Optional
from fastapi import HTTPException, status


def _to_snake_banner(doc: Dict[str, Any]) -> Dict[str, Any]:
    if not doc:
        return {}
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
        "_id": str(doc.get("_id")) if doc.get("_id") is not None else None,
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


class BannersController:
    async def get_all_banners(self, skip: int, limit: int, is_active: bool, db):
        filter_query: Dict[str, Any] = {}
        if is_active:
            filter_query["$or"] = [{"isActive": True}, {"is_active": True}]
        cursor = db.banners.find(filter_query).skip(skip).limit(limit).sort("displayOrder", 1)
        banners = await cursor.to_list(length=limit)
        return [_to_snake_banner(b) for b in banners]

    async def get_banner_by_id(self, banner_id: str, db):
        banner = await db.banners.find_one({"$or": [{"_id": banner_id}]})
        if not banner:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found")
        return banner

    async def create_banner(self, payload: Dict[str, Any], db):
        import uuid
        doc = _from_snake_banner(payload)
        if not doc.get("_id"):
            doc["_id"] = str(uuid.uuid4())
        existing = await db.banners.find_one({"_id": doc["_id"]})
        if existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Banner ID already exists")
        doc = {k: v for k, v in doc.items() if v is not None}
        doc["createdAt"] = doc["updatedAt"] = datetime.utcnow()
        await db.banners.insert_one(doc)
        return _to_snake_banner(doc)

    async def update_banner(self, banner_id: str, payload: Dict[str, Any], db):
        existing = await db.banners.find_one({"_id": banner_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found")
        update_doc = _from_snake_banner(payload)
        update_data = {k: v for k, v in update_doc.items() if v is not None}
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.banners.update_one({"_id": banner_id}, {"$set": update_data})
        updated = await db.banners.find_one({"_id": banner_id})
        return _to_snake_banner(updated)

    async def delete_banner(self, banner_id: str, db):
        existing = await db.banners.find_one({"_id": banner_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found")
        await db.banners.delete_one({"_id": banner_id})
        return {"message": "Banner deleted successfully"}

    async def toggle_banner_status(self, banner_id: str, db):
        existing = await db.banners.find_one({"_id": banner_id})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found")
        new_status = not existing.get("isActive", True)
        await db.banners.update_one({"_id": banner_id}, {"$set": {"isActive": new_status, "updatedAt": datetime.utcnow()}})
        return {"message": f"Banner {'activated' if new_status else 'deactivated'} successfully"}
