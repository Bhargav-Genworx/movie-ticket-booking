from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from datetime import datetime

from ..database import get_database
from ..auth import get_current_user, get_admin_user, get_password_hash
from ..schemas.user_schema import (
    UserCreate, UserUpdate, UserResponse, UserInDB
)

router = APIRouter()

@router.get("", response_model=List[UserResponse], include_in_schema=False)
@router.get("/", response_model=List[UserResponse])
async def get_all_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    role: Optional[str] = None,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get all users (Admin only)"""
    filter_query = {}
    
    if role:
        filter_query["role"] = role
    
    cursor = db.users.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
    users = await cursor.to_list(length=limit)
    
    return [UserResponse(**user) for user in users]

@router.get("/me", response_model=UserResponse)
async def get_my_profile(current_user: UserInDB = Depends(get_current_user)):
    """Get current user's profile"""
    return UserResponse(**current_user.dict())

@router.put("/me", response_model=UserResponse)
async def update_my_profile(
    user_update: UserUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Update current user's profile"""
    # Update user
    update_data = user_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.users.update_one(
            {"_id": current_user.id},
            {"$set": update_data}
        )
    
    # Return updated user
    updated_user = await db.users.find_one({"_id": current_user.id})
    return UserResponse(**updated_user)

@router.get("/{user_id}", response_model=UserResponse)
async def get_user_by_id(
    user_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get user by ID (Admin only)"""
    user = await db.users.find_one({"_id": user_id})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return UserResponse(**user)

@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    user_update: UserUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update user (Admin only)"""
    # Check if user exists
    existing_user = await db.users.find_one({"_id": user_id})
    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Update user
    update_data = user_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.users.update_one(
            {"_id": user_id},
            {"$set": update_data}
        )
    
    # Return updated user
    updated_user = await db.users.find_one({"_id": user_id})
    return UserResponse(**updated_user)

@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Delete user (Admin only)"""
    # Check if user exists
    existing_user = await db.users.find_one({"_id": user_id})
    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Prevent admin from deleting themselves
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account"
        )
    
    # Delete user
    await db.users.delete_one({"_id": user_id})
    
    return {"message": "User deleted successfully"}

@router.get("/{user_id}/bookings")
async def get_user_bookings(
    user_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get user's bookings"""
    # Check if user is accessing their own bookings or is admin
    if user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view these bookings"
        )
    
    cursor = db.bookings.find({"userId": user_id}).skip(skip).limit(limit).sort("bookingDate", -1)
    bookings = await cursor.to_list(length=limit)
    
    return bookings

@router.get("/stats/summary")
async def get_user_stats(
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get user statistics (Admin only)"""
    pipeline = [
        {"$group": {
            "_id": "$role",
            "count": {"$sum": 1}
        }}
    ]
    
    role_stats = await db.users.aggregate(pipeline).to_list(length=None)
    
    total_users = await db.users.count_documents({})
    active_users = await db.users.count_documents({"role": "user"})
    admin_users = await db.users.count_documents({"role": "admin"})
    
    return {
        "totalUsers": total_users,
        "activeUsers": active_users,
        "adminUsers": admin_users,
        "roleBreakdown": role_stats
    }
