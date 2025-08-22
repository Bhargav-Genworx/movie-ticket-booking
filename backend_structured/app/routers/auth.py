from fastapi import APIRouter, Depends, HTTPException, status
from datetime import timedelta, datetime
from typing import Any
import random
import os

from ..database import get_database
from ..auth import (
    create_access_token, get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES
)
from ..schemas.user_schema import (
    UserCreate, UserUpdate, OTPRequest, OTPVerify, Token, UserResponse, UserInDB
)
from bson import ObjectId

router = APIRouter()

def generate_otp() -> str:
    """Generate a 6-digit OTP"""
    return str(random.randint(100000, 999999))

@router.post("/send-otp")
async def send_otp(otp_request: OTPRequest, db = Depends(get_database)):
    """Send OTP to phone number"""
    phone = otp_request.phone
    
    try:
        if not phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Phone number is required"
            )
        
        # Find existing user or create new one
        user = await db.users.find_one({"phone": phone})
        otp = generate_otp()
        otp_expiry = datetime.utcnow() + timedelta(minutes=5)  # 5 minutes validity
        
        if user:
            # Update existing user
            await db.users.update_one(
                {"_id": user["_id"]},
                {
                    "$set": {
                        "otp": otp,
                        "otp_expiry": otp_expiry,
                        "is_verified": False,
                        "updatedAt": datetime.utcnow()
                    }
                }
            )
            print(f"OTP for existing user {phone}: {otp}")  # Log OTP to console
        else:
            # Create new user
            new_user = {
                "phone": phone,
                "otp": otp,
                "otp_expiry": otp_expiry,
                "role": "user",
                "is_verified": False,
                "createdAt": datetime.utcnow(),
                "updatedAt": datetime.utcnow()
            }
            await db.users.insert_one(new_user)
            print(f"OTP for new user {phone}: {otp}")  # Log OTP to console
        
        # In production, send SMS via Twilio here
        # For development, return OTP in response
        return {
            "msg": "OTP sent successfully. Please check your phone.",
            "otp": otp  # Remove this in production
        }
    
    except Exception as err:
        print(f"Error in send_otp: {str(err)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.post("/verify-otp", response_model=Token)
async def verify_otp(otp_verify: OTPVerify, db = Depends(get_database)):
    """Verify OTP and login user"""
    phone = otp_verify.phone
    otp = otp_verify.otp
    
    try:
        if not phone or not otp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Phone number and OTP are required"
            )
        
        user = await db.users.find_one({"phone": phone})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid credentials or user not found"
            )
        
        # Check OTP validity
        if user.get("otp") != otp or datetime.utcnow() > user.get("otp_expiry", datetime.utcnow()):
            # Clear OTP on failed attempt
            await db.users.update_one(
                {"_id": user["_id"]},
                {
                    "$unset": {"otp": "", "otp_expiry": ""},
                    "$set": {"updatedAt": datetime.utcnow()}
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired OTP"
            )
        
        # Clear OTP on successful verification
        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$unset": {"otp": "", "otp_expiry": ""},
                "$set": {
                    "is_verified": True,
                    "updatedAt": datetime.utcnow()
                }
            }
        )
        
        # Generate JWT (ensure subject is a string)
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        user_id_str = str(user["_id"]) if not isinstance(user["_id"], str) else user["_id"]
        access_token = create_access_token(
            data={"sub": user_id_str}, expires_delta=access_token_expires
        )
        
        # Get updated user
        updated_user = await db.users.find_one({"_id": user["_id"]})
        # Coerce _id to string for response model
        if updated_user and not isinstance(updated_user.get("_id"), str):
            updated_user["_id"] = str(updated_user["_id"])
        user_response = UserResponse(**updated_user)
        
        return Token(
            token=access_token,
            user=user_response
        )
    
    except HTTPException:
        raise
    except Exception as err:
        print(f"Error in verify_otp: {str(err)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: UserInDB = Depends(get_current_user)):
    """Get current user information"""
    return UserResponse(**current_user.dict())

@router.put("/profile", response_model=UserResponse)
async def update_profile(
    profile_update: UserUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Update user profile"""
    try:
        # current_user.id is a string; DB stores _id as ObjectId
        user_id_obj = ObjectId(current_user.id)
        user = await db.users.find_one({"_id": user_id_obj})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        update_data = profile_update.dict(exclude_unset=True)
        
        # Check if email is being updated and if it's already in use
        if "email" in update_data and update_data["email"]:
            existing_user = await db.users.find_one({
                "email": {"$regex": f"^{update_data['email']}$", "$options": "i"},
                "_id": {"$ne": user_id_obj}
            })
            if existing_user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already in use by another account"
                )
        
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.users.update_one(
                {"_id": user_id_obj},
                {"$set": update_data}
            )
        
        # Return updated user
        updated_user = await db.users.find_one({"_id": user_id_obj})
        # Convert ObjectId to string for response model
        if updated_user and not isinstance(updated_user.get("_id"), str):
            updated_user["_id"] = str(updated_user["_id"])
        return UserResponse(**updated_user)
    
    except HTTPException:
        raise
    except Exception as err:
        print(f"Error in update_profile: {str(err)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server Error"
        )

@router.post("/refresh", response_model=Token)
async def refresh_token(current_user: UserInDB = Depends(get_current_user)):
    """Refresh access token"""
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": current_user.id}, expires_delta=access_token_expires
    )
    
    user_response = UserResponse(**current_user.dict())
    return Token(
        token=access_token,
        user=user_response
    )
