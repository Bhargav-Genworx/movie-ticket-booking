from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os
from dotenv import load_dotenv

from app.database import connect_to_mongo, close_mongo_connection
from app.routers import (
    auth, movies, shows, bookings, seats, theatres, 
    users, payments, banners, categories, offers
)

load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_to_mongo()
    yield
    # Shutdown
    await close_mongo_connection()

app = FastAPI(
    title="Movie Ticket Booking API",
    description="FastAPI backend for movie ticket booking system",
    version="1.0.0",
    lifespan=lifespan
)

# Avoid 307 redirect from /api/theatres to /api/theatres/
app.router.redirect_slashes = False

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],  # Angular dev origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(movies.router, prefix="/api/movies", tags=["Movies"])
app.include_router(shows.router, prefix="/api/shows", tags=["Shows"])
app.include_router(bookings.router, prefix="/api/bookings", tags=["Bookings"])
app.include_router(seats.router, prefix="/api/seats", tags=["Seats"])
app.include_router(theatres.router, prefix="/api/theatres", tags=["Theatres"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(payments.router, prefix="/api/payments", tags=["Payments"])
app.include_router(banners.router, prefix="/api/banners", tags=["Banners"])
app.include_router(categories.router, prefix="/api/categories", tags=["Categories"])
app.include_router(offers.router, prefix="/api/offers", tags=["Offers"])

@app.get("/")
async def root():
    return {"message": "Movie Ticket Booking API is running!"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=3000, reload=True)
