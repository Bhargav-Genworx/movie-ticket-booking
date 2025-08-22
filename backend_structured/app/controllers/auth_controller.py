from datetime import datetime, timedelta
import random
from fastapi import HTTPException, status

from app.schemas.user_schema import (
    OTPRequest,
    OTPVerify,
    Token,
    UserResponse,
    UserUpdate,
    UserInDB,
)
from app.auth import create_access_token, ACCESS_TOKEN_EXPIRE_MINUTES  # type: ignore
from bson import ObjectId


def generate_otp() -> str:
    return str(random.randint(100000, 999999))


class AuthController:
    async def send_otp(self, otp_request: OTPRequest, db):
        phone = otp_request.phone
        try:
            if not phone:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Phone number is required",
                )
            user = await db.users.find_one({"phone": phone})
            otp = generate_otp()
            otp_expiry = datetime.utcnow() + timedelta(minutes=5)
            if user:
                await db.users.update_one(
                    {"_id": user["_id"]},
                    {
                        "$set": {
                            "otp": otp,
                            "otp_expiry": otp_expiry,
                            "is_verified": False,
                            "updatedAt": datetime.utcnow(),
                        }
                    },
                )
            else:
                new_user = {
                    "phone": phone,
                    "otp": otp,
                    "otp_expiry": otp_expiry,
                    "role": "user",
                    "is_verified": False,
                    "createdAt": datetime.utcnow(),
                    "updatedAt": datetime.utcnow(),
                }
                await db.users.insert_one(new_user)
            return {"msg": "OTP sent successfully. Please check your phone.", "otp": otp}
        except HTTPException:
            raise
        except Exception as err:
            print(f"Error in send_otp: {str(err)}")
            raise HTTPException(status_code=500, detail="Server Error")

    async def verify_otp(self, otp_verify: OTPVerify, db) -> Token:
        phone = otp_verify.phone
        otp = otp_verify.otp
        try:
            if not phone or not otp:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Phone number and OTP are required",
                )
            user = await db.users.find_one({"phone": phone})
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid credentials or user not found",
                )
            if user.get("otp") != otp or datetime.utcnow() > user.get("otp_expiry", datetime.utcnow()):
                await db.users.update_one(
                    {"_id": user["_id"]},
                    {"$unset": {"otp": "", "otp_expiry": ""}, "$set": {"updatedAt": datetime.utcnow()}},
                )
                raise HTTPException(status_code=400, detail="Invalid or expired OTP")

            await db.users.update_one(
                {"_id": user["_id"]},
                {"$unset": {"otp": "", "otp_expiry": ""}, "$set": {"is_verified": True, "updatedAt": datetime.utcnow()}},
            )
            access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
            user_id_str = str(user["_id"]) if not isinstance(user["_id"], str) else user["_id"]
            access_token = create_access_token(data={"sub": user_id_str}, expires_delta=access_token_expires)

            updated_user = await db.users.find_one({"_id": user["_id"]})
            if updated_user and not isinstance(updated_user.get("_id"), str):
                updated_user["_id"] = str(updated_user["_id"])
            user_response = UserResponse(**updated_user)
            return Token(token=access_token, user=user_response)
        except HTTPException:
            raise
        except Exception as err:
            print(f"Error in verify_otp: {str(err)}")
            raise HTTPException(status_code=500, detail="Server Error")

    async def get_me(self, current_user: UserInDB) -> UserResponse:
        return UserResponse(**current_user.dict())

    async def update_profile(self, profile_update: UserUpdate, db, current_user: UserInDB) -> UserResponse:
        try:
            user_id_obj = ObjectId(current_user.id)
            user = await db.users.find_one({"_id": user_id_obj})
            if not user:
                raise HTTPException(status_code=404, detail="User not found")
            update_data = profile_update.dict(exclude_unset=True)
            if "email" in update_data and update_data["email"]:
                existing_user = await db.users.find_one(
                    {"email": {"$regex": f"^{update_data['email']}$", "$options": "i"}, "_id": {"$ne": user_id_obj}}
                )
                if existing_user:
                    raise HTTPException(status_code=400, detail="Email already in use by another account")
            if update_data:
                update_data["updatedAt"] = datetime.utcnow()
                await db.users.update_one({"_id": user_id_obj}, {"$set": update_data})
            updated_user = await db.users.find_one({"_id": user_id_obj})
            if updated_user and not isinstance(updated_user.get("_id"), str):
                updated_user["_id"] = str(updated_user["_id"])
            return UserResponse(**updated_user)
        except HTTPException:
            raise
        except Exception as err:
            print(f"Error in update_profile: {str(err)}")
            raise HTTPException(status_code=500, detail="Server Error")

    async def refresh(self, current_user: UserInDB) -> Token:
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(data={"sub": current_user.id}, expires_delta=access_token_expires)
        user_response = UserResponse(**current_user.dict())
        return Token(token=access_token, user=user_response)
