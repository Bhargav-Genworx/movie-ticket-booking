from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os
from dotenv import load_dotenv

from app.core.db import connect_to_mongo, close_mongo_connection
from app.routers import (
    auth as auth_route,
    movies as movies_route,
    shows as shows_route,
    bookings as bookings_route,
    seats as seats_route,
    theatres as theatres_route,
    users as users_route,
    payments as payments_route,
    banners as banners_route,
    categories as categories_route,
    offers as offers_route,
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
    allow_origins=[
        "http://localhost:4200",
        "http://127.0.0.1:4200",
    ],  # Angular dev origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_route.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(movies_route.router, prefix="/api/movies", tags=["Movies"])
app.include_router(shows_route.router, prefix="/api/shows", tags=["Shows"])
app.include_router(bookings_route.router, prefix="/api/bookings", tags=["Bookings"])
app.include_router(seats_route.router, prefix="/api/seats", tags=["Seats"])
app.include_router(theatres_route.router, prefix="/api/theatres", tags=["Theatres"])
app.include_router(users_route.router, prefix="/api/users", tags=["Users"])
app.include_router(payments_route.router, prefix="/api/payments", tags=["Payments"])
app.include_router(banners_route.router, prefix="/api/banners", tags=["Banners"])
app.include_router(categories_route.router, prefix="/api/categories", tags=["Categories"])
app.include_router(offers_route.router, prefix="/api/offers", tags=["Offers"])

@app.get("/")
async def root():
    return {"message": "Movie Ticket Booking API is running!"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=3000, reload=True)

