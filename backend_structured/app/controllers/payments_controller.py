from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import HTTPException, status

from app.schemas.common_schema import PaymentCreate, PaymentUpdate  # type: ignore
from app.utils.serialization import to_serializable  # type: ignore
from app.schemas.user_schema import UserInDB  # type: ignore


class PaymentsController:
    async def get_all_payments(self, skip: int, limit: int, user_id: Optional[str], status_f: Optional[str], db):
        filter_query: Dict[str, Any] = {}
        if user_id:
            filter_query["userId"] = user_id
        if status_f:
            filter_query["status"] = status_f
        cursor = db.payments.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
        payments = await cursor.to_list(length=limit)
        return to_serializable(payments)

    async def get_my_payments(self, skip: int, limit: int, status_f: Optional[str], db, current_user: UserInDB):
        filter_query: Dict[str, Any] = {"userId": current_user.id}
        if status_f:
            filter_query["status"] = status_f
        cursor = db.payments.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
        payments = await cursor.to_list(length=limit)
        return to_serializable(payments)

    async def get_payment_by_id(self, payment_id: str, db, current_user: UserInDB):
        payment = await db.payments.find_one({"_id": payment_id})
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if payment["userId"] != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this payment")
        return to_serializable(payment)

    async def create_payment(self, payment: PaymentCreate, db, current_user: UserInDB):
        booking = await db.bookings.find_one({"_id": payment.bookingId})
        if not booking:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Booking not found")
        if booking["userId"] != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to create payment for this booking")
        payment_count = await db.payments.count_documents({}) + 1
        payment_id = f"P{str(payment_count).zfill(3)}"
        payment_dict = payment.dict()
        payment_dict["_id"] = payment_id
        payment_dict["userId"] = current_user.id
        payment_dict["createdAt"] = payment_dict["updatedAt"] = datetime.utcnow()
        await db.payments.insert_one(payment_dict)
        return to_serializable(payment_dict)

    async def update_payment(self, payment_id: str, payment_update: PaymentUpdate, db):
        existing_payment = await db.payments.find_one({"_id": payment_id})
        if not existing_payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        update_data = payment_update.dict(exclude_unset=True)
        if update_data:
            update_data["updatedAt"] = datetime.utcnow()
            await db.payments.update_one({"_id": payment_id}, {"$set": update_data})
            if "status" in update_data:
                await db.bookings.update_one({"_id": existing_payment["bookingId"]}, {"$set": {"paymentStatus": update_data["status"]}})
        updated_payment = await db.payments.find_one({"_id": payment_id})
        return to_serializable(updated_payment)

    async def process_payment(self, payment_id: str, db, current_user: UserInDB):
        payment = await db.payments.find_one({"_id": payment_id})
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if payment["userId"] != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to process this payment")
        if payment["status"] != "pending":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payment is not in pending status")
        import uuid
        transaction_id = str(uuid.uuid4())
        await db.payments.update_one(
            {"_id": payment_id},
            {"$set": {
                "status": "completed",
                "transactionId": transaction_id,
                "gatewayResponse": {"transactionId": transaction_id, "status": "success", "processedAt": datetime.utcnow().isoformat()},
                "updatedAt": datetime.utcnow(),
            }}
        )
        await db.bookings.update_one({"_id": payment["bookingId"]}, {"$set": {"paymentStatus": "completed"}})
        return to_serializable({"message": "Payment processed successfully", "transactionId": transaction_id})

    async def get_payment_stats(self, db):
        pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}, "totalAmount": {"$sum": "$amount"}}}]
        status_stats = await db.payments.aggregate(pipeline).to_list(length=None)
        total_payments = await db.payments.count_documents({})
        completed_payments = await db.payments.count_documents({"status": "completed"})
        revenue_pipeline = [{"$match": {"status": "completed"}}, {"$group": {"_id": None, "totalRevenue": {"$sum": "$amount"}}}]
        revenue_result = await db.payments.aggregate(revenue_pipeline).to_list(length=1)
        total_revenue = revenue_result[0]["totalRevenue"] if revenue_result else 0
        return to_serializable({
            "totalPayments": total_payments,
            "completedPayments": completed_payments,
            "totalRevenue": total_revenue,
            "statusBreakdown": status_stats,
        })
