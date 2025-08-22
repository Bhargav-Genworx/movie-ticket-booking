from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from datetime import datetime

from ..database import get_database
from ..auth import get_current_user, get_admin_user
from ..schemas.common_schema import (
    PaymentCreate, PaymentUpdate, PaymentResponse
)
from ..schemas.user_schema import UserInDB
from ..utils.serialization import to_serializable

router = APIRouter()

@router.get("", response_model=List[dict], include_in_schema=False)
@router.get("/", response_model=List[dict])
async def get_all_payments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    user_id: Optional[str] = None,
    status: Optional[str] = None,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get all payments (Admin only)"""
    filter_query = {}
    
    if user_id:
        filter_query["userId"] = user_id
    if status:
        filter_query["status"] = status
    
    cursor = db.payments.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
    payments = await cursor.to_list(length=limit)
    return to_serializable(payments)

@router.get("/my-payments", response_model=List[dict])
async def get_my_payments(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: Optional[str] = None,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get current user's payments"""
    filter_query = {"userId": current_user.id}
    
    if status:
        filter_query["status"] = status
    
    cursor = db.payments.find(filter_query).skip(skip).limit(limit).sort("createdAt", -1)
    payments = await cursor.to_list(length=limit)
    return to_serializable(payments)

@router.get("/{payment_id}", response_model=dict)
async def get_payment_by_id(
    payment_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Get payment by ID"""
    payment = await db.payments.find_one({"_id": payment_id})
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found"
        )
    
    # Check if user owns the payment or is admin
    if payment["userId"] != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this payment"
        )
    
    return to_serializable(payment)

@router.post("/", response_model=dict)
async def create_payment(
    payment: PaymentCreate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Create a new payment"""
    # Verify booking exists and belongs to user
    booking = await db.bookings.find_one({"_id": payment.bookingId})
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking not found"
        )
    
    if booking["userId"] != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to create payment for this booking"
        )
    
    # Generate payment ID
    payment_count = await db.payments.count_documents({}) + 1
    payment_id = f"P{str(payment_count).zfill(3)}"
    
    # Create payment document
    payment_dict = payment.dict()
    payment_dict["_id"] = payment_id
    payment_dict["userId"] = current_user.id
    payment_dict["createdAt"] = payment_dict["updatedAt"] = datetime.utcnow()
    
    # Insert payment
    await db.payments.insert_one(payment_dict)
    
    return to_serializable(payment_dict)

@router.put("/{payment_id}", response_model=dict)
async def update_payment(
    payment_id: str,
    payment_update: PaymentUpdate,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Update payment (Admin only)"""
    # Check if payment exists
    existing_payment = await db.payments.find_one({"_id": payment_id})
    if not existing_payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found"
        )
    
    # Update payment
    update_data = payment_update.dict(exclude_unset=True)
    if update_data:
        update_data["updatedAt"] = datetime.utcnow()
        await db.payments.update_one(
            {"_id": payment_id},
            {"$set": update_data}
        )
        
        # Update booking payment status if payment status changed
        if "status" in update_data:
            await db.bookings.update_one(
                {"_id": existing_payment["bookingId"]},
                {"$set": {"paymentStatus": update_data["status"]}}
            )
    
    # Return updated payment
    updated_payment = await db.payments.find_one({"_id": payment_id})
    return to_serializable(updated_payment)

@router.post("/{payment_id}/process")
async def process_payment(
    payment_id: str,
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_current_user)
):
    """Process payment (simulate payment gateway)"""
    # Check if payment exists
    payment = await db.payments.find_one({"_id": payment_id})
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found"
        )
    
    # Check if user owns the payment or is admin
    if payment["userId"] != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to process this payment"
        )
    
    if payment["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment is not in pending status"
        )
    
    # Simulate payment processing
    import uuid
    transaction_id = str(uuid.uuid4())
    
    # Update payment status
    await db.payments.update_one(
        {"_id": payment_id},
        {
            "$set": {
                "status": "completed",
                "transactionId": transaction_id,
                "gatewayResponse": {
                    "transactionId": transaction_id,
                    "status": "success",
                    "processedAt": datetime.utcnow().isoformat()
                },
                "updatedAt": datetime.utcnow()
            }
        }
    )
    
    # Update booking payment status
    await db.bookings.update_one(
        {"_id": payment["bookingId"]},
        {"$set": {"paymentStatus": "completed"}}
    )
    
    return to_serializable({"message": "Payment processed successfully", "transactionId": transaction_id})

@router.get("/stats/summary")
async def get_payment_stats(
    db = Depends(get_database),
    current_user: UserInDB = Depends(get_admin_user)
):
    """Get payment statistics (Admin only)"""
    pipeline = [
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1},
            "totalAmount": {"$sum": "$amount"}
        }}
    ]
    
    status_stats = await db.payments.aggregate(pipeline).to_list(length=None)
    
    total_payments = await db.payments.count_documents({})
    completed_payments = await db.payments.count_documents({"status": "completed"})
    
    # Calculate total revenue
    revenue_pipeline = [
        {"$match": {"status": "completed"}},
        {"$group": {"_id": None, "totalRevenue": {"$sum": "$amount"}}}
    ]
    revenue_result = await db.payments.aggregate(revenue_pipeline).to_list(length=1)
    total_revenue = revenue_result[0]["totalRevenue"] if revenue_result else 0
    
    return to_serializable({
        "totalPayments": total_payments,
        "completedPayments": completed_payments,
        "totalRevenue": total_revenue,
        "statusBreakdown": status_stats
    })
