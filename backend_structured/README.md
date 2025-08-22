# FastAPI Movie Ticket Booking Backend

This is the FastAPI backend replacement for the original Node.js/Express backend, maintaining full API compatibility with the Angular frontend.

## 🚀 Features

- **FastAPI Framework**: Modern, fast, and automatic API documentation
- **MongoDB Integration**: Using Motor (async MongoDB driver)
- **JWT Authentication**: Secure user authentication with role-based access
- **Pydantic Models**: Type-safe data validation and serialization
- **Async/Await**: High-performance asynchronous operations
- **Auto-generated Documentation**: Swagger UI and ReDoc
- **CORS Support**: Cross-origin requests for Angular frontend

## 📁 Project Structure

```
backend_fastapi/
├── app/
│   ├── __init__.py
│   ├── auth.py              # JWT authentication utilities
│   ├── database.py          # MongoDB connection
│   ├── models/              # Pydantic models
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── movie.py
│   │   ├── show.py
│   │   ├── booking.py
│   │   ├── seat.py
│   │   ├── theatre.py
│   │   └── common.py        # Banner, Category, Offer, Payment models
│   └── routers/             # API route handlers
│       ├── __init__.py
│       ├── auth.py
│       ├── movies.py
│       ├── shows.py
│       ├── bookings.py
│       ├── seats.py
│       ├── theatres.py
│       ├── users.py
│       ├── payments.py
│       ├── banners.py
│       ├── categories.py
│       └── offers.py
├── main.py                  # FastAPI application
├── start.py                 # Startup script
├── requirements.txt         # Python dependencies
├── .env                     # Environment variables
└── README.md               # This file
```

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.8+
- MongoDB (running on localhost:27017)
- pip (Python package manager)

### 1. Create Virtual Environment
```bash
cd backend_fastapi
python -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Environment Configuration
The `.env` file is already configured with:
```
MONGO_URI=mongodb://localhost:27017/movie_booking_db
JWT_SECRET=42e3d366efe010d50215204c289ff052e5544eef065729cc637a3f69ad84b5bd
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

### 4. Start the Server
```bash
# Option 1: Using the startup script
python start.py

# Option 2: Using uvicorn directly
uvicorn main:app --host 0.0.0.0 --port 3000 --reload

# Option 3: Using Python module
python -m uvicorn main:app --host 0.0.0.0 --port 3000 --reload
```

The server will start on `http://localhost:3000`

## 📚 API Documentation

Once the server is running, you can access:
- **Swagger UI**: http://localhost:3000/docs
- **ReDoc**: http://localhost:3000/redoc
- **OpenAPI JSON**: http://localhost:3000/openapi.json

## 🔗 API Endpoints

All endpoints maintain compatibility with the original Node.js backend:

### Authentication (`/api/auth`)
- `POST /api/auth/register` - Register new user
- `POST /api/auth/login` - User login
- `GET /api/auth/me` - Get current user info
- `POST /api/auth/refresh` - Refresh access token

### Movies (`/api/movies`)
- `GET /api/movies/` - Get all movies (with filtering)
- `GET /api/movies/{movie_id}` - Get movie by ID
- `POST /api/movies/` - Create movie (Admin)
- `PUT /api/movies/{movie_id}` - Update movie (Admin)
- `DELETE /api/movies/{movie_id}` - Delete movie (Admin)
- `GET /api/movies/search/{query}` - Search movies

### Shows (`/api/shows`)
- `GET /api/shows/` - Get all shows (with filtering)
- `GET /api/shows/{show_id}` - Get show by ID
- `POST /api/shows/` - Create show (Admin)
- `PUT /api/shows/{show_id}` - Update show (Admin)
- `DELETE /api/shows/{show_id}` - Delete show (Admin)
- `GET /api/shows/movie/{movie_id}/theatres` - Get theatres by movie

### Bookings (`/api/bookings`)
- `GET /api/bookings/` - Get all bookings (Admin)
- `GET /api/bookings/my-bookings` - Get user's bookings
- `GET /api/bookings/{booking_id}` - Get booking by ID
- `POST /api/bookings/` - Create booking
- `PUT /api/bookings/{booking_id}` - Update booking
- `POST /api/bookings/{booking_id}/cancel` - Cancel booking
- `GET /api/bookings/{booking_id}/qr-code` - Get QR code

### Seats (`/api/seats`)
- `GET /api/seats/show/{show_id}` - Get show seats
- `GET /api/seats/screen/{screen_id}` - Get screen seats (Admin)
- `POST /api/seats/` - Create seat (Admin)
- `PUT /api/seats/{seat_id}` - Update seat (Admin)
- `POST /api/seats/block` - Block seats (Admin)
- `POST /api/seats/unblock` - Unblock seats (Admin)
- `GET /api/seats/availability/{show_id}` - Get seat availability

### Theatres (`/api/theatres`)
- `GET /api/theatres/` - Get all theatres
- `GET /api/theatres/{theatre_id}` - Get theatre by ID
- `POST /api/theatres/` - Create theatre (Admin)
- `PUT /api/theatres/{theatre_id}` - Update theatre (Admin)
- `DELETE /api/theatres/{theatre_id}` - Delete theatre (Admin)
- `GET /api/theatres/{theatre_id}/screens` - Get theatre screens
- `POST /api/theatres/{theatre_id}/screens` - Create screen (Admin)
- `GET /api/theatres/cities` - Get cities with theatres

### Users (`/api/users`)
- `GET /api/users/` - Get all users (Admin)
- `GET /api/users/me` - Get my profile
- `PUT /api/users/me` - Update my profile
- `GET /api/users/{user_id}` - Get user by ID (Admin)
- `PUT /api/users/{user_id}` - Update user (Admin)
- `DELETE /api/users/{user_id}` - Delete user (Admin)
- `GET /api/users/stats/summary` - Get user statistics (Admin)

### Payments (`/api/payments`)
- `GET /api/payments/` - Get all payments (Admin)
- `GET /api/payments/my-payments` - Get my payments
- `GET /api/payments/{payment_id}` - Get payment by ID
- `POST /api/payments/` - Create payment
- `PUT /api/payments/{payment_id}` - Update payment (Admin)
- `POST /api/payments/{payment_id}/process` - Process payment
- `GET /api/payments/stats/summary` - Get payment statistics (Admin)

### Banners (`/api/banners`)
- `GET /api/banners/` - Get all banners
- `GET /api/banners/{banner_id}` - Get banner by ID
- `POST /api/banners/` - Create banner (Admin)
- `PUT /api/banners/{banner_id}` - Update banner (Admin)
- `DELETE /api/banners/{banner_id}` - Delete banner (Admin)
- `PUT /api/banners/{banner_id}/toggle` - Toggle banner status (Admin)

### Categories (`/api/categories`)
- `GET /api/categories/` - Get all categories
- `GET /api/categories/{category_id}` - Get category by ID
- `POST /api/categories/` - Create category (Admin)
- `PUT /api/categories/{category_id}` - Update category (Admin)
- `DELETE /api/categories/{category_id}` - Delete category (Admin)

### Offers (`/api/offers`)
- `GET /api/offers/` - Get all offers
- `GET /api/offers/{offer_id}` - Get offer by ID
- `GET /api/offers/code/{offer_code}` - Get offer by code
- `POST /api/offers/` - Create offer (Admin)
- `PUT /api/offers/{offer_id}` - Update offer (Admin)
- `DELETE /api/offers/{offer_id}` - Delete offer (Admin)
- `POST /api/offers/{offer_id}/use` - Use offer
- `POST /api/offers/validate` - Validate offer

## 🔐 Authentication

The API uses JWT (JSON Web Tokens) for authentication:

1. **Register/Login**: Get access token
2. **Authorization Header**: Include `Authorization: Bearer <token>` in requests
3. **Token Expiry**: Tokens expire in 30 minutes (configurable)
4. **Roles**: `user` (default) and `admin`

## 🗄️ Database

- **MongoDB**: Document database
- **Collections**: users, movies, shows, bookings, seats, theatres, payments, banners, categories, offers, etc.
- **Connection**: Async using Motor driver

## 🚀 Migration from Node.js Backend

This FastAPI backend is a **drop-in replacement** for the Node.js backend:

1. **Same API endpoints**: All routes match exactly
2. **Same request/response format**: JSON payloads are identical
3. **Same authentication**: JWT tokens work the same way
4. **Same database**: Uses the same MongoDB instance and collections
5. **Same port**: Runs on port 3000 by default

### To migrate:
1. Stop the Node.js backend
2. Start this FastAPI backend
3. Your Angular frontend will work without any changes!

## 🎯 Key Improvements over Node.js Backend

- **Performance**: Async/await throughout, faster response times
- **Type Safety**: Pydantic models ensure data validation
- **Documentation**: Auto-generated API docs
- **Modern Python**: Latest Python features and best practices
- **Better Error Handling**: Structured error responses
- **Validation**: Automatic request/response validation

## 🧪 Testing

Test the API using:
- **Swagger UI**: http://localhost:3000/docs (interactive testing)
- **curl**: Command line testing
- **Postman**: API testing tool
- **Your Angular frontend**: Should work without changes

## 🐛 Troubleshooting

### Common Issues:

1. **MongoDB Connection Error**:
   - Ensure MongoDB is running on localhost:27017
   - Check the MONGO_URI in .env file

2. **Port Already in Use**:
   - Stop the Node.js backend first
   - Or change the port in .env file

3. **Import Errors**:
   - Ensure virtual environment is activated
   - Install dependencies: `pip install -r requirements.txt`

4. **JWT Errors**:
   - Check JWT_SECRET in .env file
   - Ensure tokens are not expired

## 📝 Development

For development:
```bash
# Install development dependencies
pip install pytest pytest-asyncio httpx

# Run with auto-reload
uvicorn main:app --reload --port 3000

# Run tests (when implemented)
pytest
```

## 🤝 Contributing

1. Follow Python PEP 8 style guide
2. Use type hints
3. Add docstrings to functions
4. Test your changes
5. Update documentation

---

**Ready to go! 🎬** Your FastAPI backend is now ready to serve your Angular movie ticket booking frontend!
