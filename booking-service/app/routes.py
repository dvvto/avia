"""FastAPI routes for Booking Service."""

import grpc
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.database import get_db
from app.repository import BookingRepository
from app.grpc_client import get_flight_service_client, FlightServiceClient
from app.service import BookingService
from app.schemas import (
    CreateBookingRequest,
    BookingResponse,
    BookingListResponse,
    FlightSearchResponse,
    FlightResponse,
    ErrorResponse
)

logger = logging.getLogger(__name__)

router = APIRouter()


def get_booking_service(
    db: AsyncSession = Depends(get_db),
    flight_client: FlightServiceClient = Depends(get_flight_service_client)
) -> BookingService:
    """
    Dependency for getting BookingService instance.
    
    Args:
        db: Database session
        flight_client: Flight service client
    
    Returns:
        BookingService: Service instance
    """
    repository = BookingRepository(db)
    return BookingService(repository, flight_client)


@router.get(
    "/flights",
    response_model=FlightSearchResponse,
    summary="Search flights",
    description="Search for available flights by route and date (proxied to Flight Service)"
)
async def search_flights(
    origin: str = Query(..., min_length=3, max_length=3, description="Origin IATA code"),
    destination: str = Query(..., min_length=3, max_length=3, description="Destination IATA code"),
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Results per page"),
    flight_client: FlightServiceClient = Depends(get_flight_service_client)
):
    """
    Search for flights matching criteria.
    
    This endpoint proxies the request to Flight Service via gRPC.
    """
    try:
        # Validate IATA codes
        if not origin.isupper() or not origin.isalpha():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "INVALID_PARAMETER",
                    "message": "Invalid IATA code format for origin",
                    "details": {"field": "origin", "value": origin}
                }
            )
        
        if not destination.isupper() or not destination.isalpha():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "INVALID_PARAMETER",
                    "message": "Invalid IATA code format for destination",
                    "details": {"field": "destination", "value": destination}
                }
            )
        
        # Call Flight Service
        flights, next_page_token, total_count = flight_client.search_flights(
            origin=origin,
            destination=destination,
            date=date,
            page_size=page_size,
            page_token=""
        )
        
        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size
        pagination = {
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages
        }
        
        return FlightSearchResponse(flights=flights, pagination=pagination)
        
    except grpc.RpcError as e:
        logger.error(f"Flight search gRPC error: {e.code()} - {e.details()}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "FLIGHT_SERVICE_UNAVAILABLE",
                "message": "Flight service is temporarily unavailable",
                "details": {}
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Flight search error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )


@router.get(
    "/flights/{flight_id}",
    response_model=FlightResponse,
    summary="Get flight details",
    description="Retrieve detailed information about a specific flight (proxied to Flight Service)"
)
async def get_flight(
    flight_id: int,
    flight_client: FlightServiceClient = Depends(get_flight_service_client)
):
    """
    Get flight details by ID.
    
    This endpoint proxies the request to Flight Service via gRPC.
    """
    try:
        flight = flight_client.get_flight(flight_id)
        
        if not flight:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "FLIGHT_NOT_FOUND",
                    "message": f"Flight with ID {flight_id} not found",
                    "details": {}
                }
            )
        
        return flight
        
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "FLIGHT_NOT_FOUND",
                    "message": f"Flight with ID {flight_id} not found",
                    "details": {}
                }
            )
        logger.error(f"Get flight gRPC error: {e.code()} - {e.details()}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "FLIGHT_SERVICE_UNAVAILABLE",
                "message": "Flight service is temporarily unavailable",
                "details": {}
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get flight error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )


@router.post(
    "/bookings",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create booking",
    description="Create a new flight booking with seat reservation"
)
async def create_booking(
    request: CreateBookingRequest,
    service: BookingService = Depends(get_booking_service)
):
    """
    Create a new booking.
    
    This is the main booking flow:
    1. Get flight info (price)
    2. Reserve seats via gRPC
    3. Calculate total price
    4. Create booking in database
    """
    try:
        booking = await service.create_booking(request)
        return booking
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create booking error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )


@router.get(
    "/bookings/{booking_id}",
    response_model=BookingResponse,
    summary="Get booking details",
    description="Retrieve details of a specific booking"
)
async def get_booking(
    booking_id: int,
    service: BookingService = Depends(get_booking_service)
):
    """Get booking details by ID."""
    try:
        booking = await service.get_booking(booking_id)
        return booking
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get booking error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingResponse,
    summary="Cancel booking",
    description="Cancel an existing booking and release reserved seats"
)
async def cancel_booking(
    booking_id: int,
    service: BookingService = Depends(get_booking_service)
):
    """
    Cancel a booking.
    
    This will:
    1. Update booking status to CANCELLED
    2. Release seat reservation in Flight Service
    """
    try:
        booking = await service.cancel_booking(booking_id)
        return booking
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Cancel booking error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )


@router.get(
    "/bookings",
    response_model=BookingListResponse,
    summary="List user bookings",
    description="Retrieve all bookings for a specific user with pagination"
)
async def list_bookings(
    user_id: int = Query(..., description="User ID to filter bookings"),
    status: Optional[str] = Query(None, description="Filter by status (CONFIRMED, CANCELLED)"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Results per page"),
    service: BookingService = Depends(get_booking_service)
):
    """List bookings for a user with optional status filter."""
    try:
        # Validate status if provided
        if status and status not in ["CONFIRMED", "CANCELLED"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "INVALID_PARAMETER",
                    "message": "Invalid status value",
                    "details": {"field": "status", "value": status}
                }
            )
        
        bookings, pagination = await service.list_user_bookings(
            user_id=user_id,
            status=status,
            page=page,
            page_size=page_size
        )
        
        return BookingListResponse(bookings=bookings, pagination=pagination)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"List bookings error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        )
