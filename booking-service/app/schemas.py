"""Pydantic schemas for request/response validation."""

from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List
from datetime import datetime
from enum import Enum


# Enums
class BookingStatus(str, Enum):
    """Booking status enum."""
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class FlightStatus(str, Enum):
    """Flight status enum."""
    SCHEDULED = "SCHEDULED"
    DEPARTED = "DEPARTED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


# Flight Schemas
class FlightSearchRequest(BaseModel):
    """Request schema for flight search."""
    origin: str = Field(..., min_length=3, max_length=3, description="Origin IATA code")
    destination: str = Field(..., min_length=3, max_length=3, description="Destination IATA code")
    date: Optional[str] = Field(None, description="Date in YYYY-MM-DD format")
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(50, ge=1, le=100, description="Results per page")
    
    @field_validator('origin', 'destination')
    @classmethod
    def validate_iata_code(cls, v: str) -> str:
        """Validate IATA code format."""
        if not v.isupper():
            raise ValueError("IATA code must be uppercase")
        if not v.isalpha():
            raise ValueError("IATA code must contain only letters")
        return v


class FlightResponse(BaseModel):
    """Response schema for flight details."""
    id: int
    flight_number: str
    airline: str
    origin: str
    destination: str
    departure_time: datetime
    arrival_time: datetime
    total_seats: int
    available_seats: int
    price: float
    status: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class FlightSearchResponse(BaseModel):
    """Response schema for flight search results."""
    flights: List[FlightResponse]
    pagination: dict


# Booking Schemas
class CreateBookingRequest(BaseModel):
    """Request schema for creating a booking."""
    user_id: int = Field(..., gt=0, description="User ID making the booking")
    flight_id: int = Field(..., gt=0, description="Flight ID to book")
    passenger_name: str = Field(..., min_length=1, max_length=255, description="Passenger full name")
    passenger_email: EmailStr = Field(..., description="Passenger email address")
    seat_count: int = Field(..., gt=0, description="Number of seats to book")
    
    @field_validator('passenger_name')
    @classmethod
    def validate_passenger_name(cls, v: str) -> str:
        """Validate passenger name."""
        if not v.strip():
            raise ValueError("Passenger name cannot be empty")
        return v.strip()


class FlightSummary(BaseModel):
    """Summary of flight information for booking response."""
    flight_number: str
    airline: str
    origin: str
    destination: str
    departure_time: datetime
    arrival_time: datetime


class BookingResponse(BaseModel):
    """Response schema for booking details."""
    id: int
    user_id: int
    flight_id: int
    passenger_name: str
    passenger_email: str
    seat_count: int
    total_price: float
    status: str
    booking_reference: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: Optional[datetime] = None
    flight: Optional[FlightSummary] = None
    
    class Config:
        from_attributes = True


class BookingListResponse(BaseModel):
    """Response schema for booking list."""
    bookings: List[BookingResponse]
    pagination: dict


# Error Schemas
class ErrorDetail(BaseModel):
    """Error detail schema."""
    field: Optional[str] = None
    message: str


class ErrorResponse(BaseModel):
    """Error response schema."""
    error: str
    message: str
    details: Optional[dict] = None


# Pagination Schema
class PaginationParams(BaseModel):
    """Pagination parameters."""
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Results per page")
