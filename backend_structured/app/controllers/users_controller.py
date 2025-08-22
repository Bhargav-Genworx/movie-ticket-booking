from datetime import datetime
from typing import List, Optional
from fastapi import HTTPException, status

from app.schemas.user_schema import (
    UserCreate, UserUpdate, UserResponse, UserInDB  # type: ignore
)


class UsersController:
    async def get_all_users(self, skip: int, limit: int, role: Optional[str], db):
        filter_query = {}
        if role:
            filter_query["role"] = role
        cursor = db.users.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
        users = await cursor.to_list(length=limit)
        return [UserResponse(**user) for user in users]

    async def get_my_profile(self, current_user: UserInDB):
        return UserResponse(**current_user.dict())

    async def update_my_profile(self, user_update: UserUpdate, db, current_user: UserInDB):
        update_data = user_update.dict(exclude_unset=True)
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.users.update_one({"_id": current_user.id}, {"$set": update_data})
        updated_user = await db.users.find_one({"_id": current_user.id})
        return UserResponse(**updated_user)

    async def get_user_by_id(self, user_id: str, db):
        user = await db.users.find_one({"_id": user_id})
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return UserResponse(**user)

    async def update_user(self, user_id: str, user_update: UserUpdate, db):
        existing_user = await db.users.find_one({"_id": user_id})
        if not existing_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        update_data = user_update.dict(exclude_unset=True)
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.users.update_one({"_id": user_id}, {"$set": update_data})
        updated_user = await db.users.find_one({"_id": user_id})
        return UserResponse(**updated_user)

    async def delete_user(self, user_id: str, db, current_user: UserInDB):
        existing_user = await db.users.find_one({"_id": user_id})
        if not existing_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if user_id == current_user.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")
        await db.users.delete_one({"_id": user_id})
        return {"message": "User deleted successfully"}

    async def get_user_bookings(self, user_id: str, skip: int, limit: int, db, current_user: UserInDB):
        if user_id != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view these bookings")
        cursor = db.bookings.find({"userId": user_id}).skip(skip).limit(limit).sort("bookingDate", -1)
        bookings = await cursor.to_list(length=limit)
        return bookings

    async def get_user_stats(self, db):
        pipeline = [{"$group": {"_id": "$role", "count": {"$sum": 1}}}]
        role_stats = await db.users.aggregate(pipeline).to_list(length=None)
        total_users = await db.users.count_documents({})
        active_users = await db.users.count_documents({"role": "user"})
        admin_users = await db.users.count_documents({"role": "admin"})
        return {
            "totalUsers": total_users,
            "activeUsers": active_users,
            "adminUsers": admin_users,
            "roleBreakdown": role_stats,
        }
