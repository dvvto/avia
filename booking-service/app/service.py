"""Business logic layer for Booking Service."""

import grpc
import logging
import uuid
from typing import Optional, List
from datetime import datetime
from fastapi import HTTPException, status

from app.models import Booking
from app.repository import BookingRepository
from app.grpc_client import FlightServiceClient
from app.schemas import (
    CreateBookingRequest,
    BookingResponse,
    FlightResponse,
    FlightSummary
)

logger = logging.getLogger(__name__)


class BookingService:
    """Service layer for booking operations."""
    
    def __init__(
        self,
        repository: BookingRepository,
        flight_client: FlightServiceClient
    ):
        """
        Initialize booking service.
        
        Args:
            repository: BookingRepository instance
            flight_client: FlightServiceClient instance
        """
        self.repository = repository
        self.flight_client = flight_client
    
    def _generate_booking_reference(self) -> str:
        """
        Generate unique booking reference code.
        
        Returns:
            str: 8-character alphanumeric booking reference
        """
        # Generate UUID and take first 8 characters (uppercase)
        return uuid.uuid4().hex[:8].upper()
    
    async def create_booking(self, request: CreateBookingRequest) -> BookingResponse:
        """
        Create a new booking with seat reservation.
        
        This is the CRITICAL booking flow:
        1. Get flight info (price)
        2. Reserve seats via gRPC
        3. Calculate total price
        4. Create booking in database
        
        Args:
            request: CreateBookingRequest
        
        Returns:
            BookingResponse: Created booking details
        
        Raises:
            HTTPException: Various error conditions
        """
        logger.info(
            f"Creating booking for user {request.user_id}, "
            f"flight {request.flight_id}, seats {request.seat_count}"
        )
        
        # Step 1: Get flight info (price)
        try:
            flight = self.flight_client.get_flight(request.flight_id)
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAUTHENTICATED:
                logger.error("Flight Service authentication failed")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "FLIGHT_SERVICE_UNAVAILABLE",
                        "message": "Flight service authentication failed",
                        "details": {}
                    }
                )
            elif e.code() == grpc.StatusCode.UNAVAILABLE:
                logger.error("Flight Service unavailable")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "FLIGHT_SERVICE_UNAVAILABLE",
                        "message": "Flight service is temporarily unavailable",
                        "details": {}
                    }
                )
            else:
                logger.error(f"Flight Service error: {e.code()} - {e.details()}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "FLIGHT_SERVICE_ERROR",
                        "message": "Failed to communicate with flight service",
                        "details": {"grpc_code": e.code().name}
                    }
                )
        
        if not flight:
            logger.warning(f"Flight {request.flight_id} not found")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "FLIGHT_NOT_FOUND",
                    "message": f"Flight with ID {request.flight_id} not found",
                    "details": {}
                }
            )
        
        # Check if flight is bookable (handle both DB format and protobuf enum format)
        if flight.status not in ("SCHEDULED", "FLIGHT_STATUS_SCHEDULED"):
            logger.warning(f"Flight {request.flight_id} is not bookable (status: {flight.status})")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "FLIGHT_NOT_BOOKABLE",
                    "message": "Flight is not available for booking",
                    "details": {"flight_status": flight.status}
                }
            )
        
        # Step 2: Create booking record first to get booking_id
        booking_reference = self._generate_booking_reference()
        total_price = request.seat_count * flight.price
        
        booking = Booking(
            user_id=request.user_id,
            flight_id=request.flight_id,
            passenger_name=request.passenger_name,
            passenger_email=request.passenger_email,
            seat_count=request.seat_count,
            total_price=total_price,
            status="CONFIRMED",
            booking_reference=booking_reference,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        # Create booking to get ID
        try:
            booking = await self.repository.create(booking)
        except Exception as e:
            logger.error(f"Failed to create booking record: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "DATABASE_ERROR",
                    "message": "Failed to create booking",
                    "details": {}
                }
            )
        
        # Step 3: Reserve seats via gRPC (using booking_id)
        try:
            reservation = self.flight_client.reserve_seats(
                flight_id=request.flight_id,
                booking_id=booking.id,
                seat_count=request.seat_count,
                hold_duration_seconds=0  # Permanent reservation
            )
            logger.info(
                f"Reserved {request.seat_count} seats for booking {booking.id}, "
                f"reservation_id: {reservation['reservation_id']}"
            )
        except grpc.RpcError as e:
            # Reservation failed - rollback booking
            logger.error(f"Seat reservation failed: {e.code()} - {e.details()}")
            
            # Delete the booking since reservation failed
            try:
                await self.repository.delete(booking.id)
            except Exception as delete_error:
                logger.error(f"Failed to rollback booking {booking.id}: {delete_error}")
            
            if e.code() == grpc.StatusCode.RESOURCE_EXHAUSTED:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "error": "INSUFFICIENT_SEATS",
                        "message": "Not enough available seats on this flight",
                        "details": {
                            "requested": request.seat_count,
                            "available": flight.available_seats
                        }
                    }
                )
            elif e.code() == grpc.StatusCode.ALREADY_EXISTS:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "error": "RESERVATION_EXISTS",
                        "message": "Reservation already exists for this booking",
                        "details": {}
                    }
                )
            elif e.code() == grpc.StatusCode.FAILED_PRECONDITION:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "error": "FLIGHT_NOT_BOOKABLE",
                        "message": "Flight is not available for booking",
                        "details": {}
                    }
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "error": "RESERVATION_FAILED",
                        "message": "Failed to reserve seats",
                        "details": {"grpc_code": e.code().name}
                    }
                )
        
        # Step 4: Return booking response with flight details
        flight_summary = FlightSummary(
            flight_number=flight.flight_number,
            airline=flight.airline,
            origin=flight.origin,
            destination=flight.destination,
            departure_time=flight.departure_time,
            arrival_time=flight.arrival_time
        )
        
        return BookingResponse(
            id=booking.id,
            user_id=booking.user_id,
            flight_id=booking.flight_id,
            passenger_name=booking.passenger_name,
            passenger_email=booking.passenger_email,
            seat_count=booking.seat_count,
            total_price=float(booking.total_price),
            status=booking.status,
            booking_reference=booking.booking_reference,
            created_at=booking.created_at,
            updated_at=booking.updated_at,
            cancelled_at=booking.cancelled_at,
            flight=flight_summary
        )
    
    async def get_booking(self, booking_id: int) -> BookingResponse:
        """
        Get booking details by ID.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            BookingResponse: Booking details
        
        Raises:
            HTTPException: If booking not found
        """
        booking = await self.repository.get_by_id(booking_id)
        
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "BOOKING_NOT_FOUND",
                    "message": f"Booking with ID {booking_id} not found",
                    "details": {}
                }
            )
        
        # Get flight details
        flight_summary = None
        try:
            flight = self.flight_client.get_flight(booking.flight_id)
            if flight:
                flight_summary = FlightSummary(
                    flight_number=flight.flight_number,
                    airline=flight.airline,
                    origin=flight.origin,
                    destination=flight.destination,
                    departure_time=flight.departure_time,
                    arrival_time=flight.arrival_time
                )
        except Exception as e:
            logger.warning(f"Failed to get flight details for booking {booking_id}: {e}")
        
        return BookingResponse(
            id=booking.id,
            user_id=booking.user_id,
            flight_id=booking.flight_id,
            passenger_name=booking.passenger_name,
            passenger_email=booking.passenger_email,
            seat_count=booking.seat_count,
            total_price=float(booking.total_price),
            status=booking.status,
            booking_reference=booking.booking_reference,
            created_at=booking.created_at,
            updated_at=booking.updated_at,
            cancelled_at=booking.cancelled_at,
            flight=flight_summary
        )
    
    async def cancel_booking(self, booking_id: int) -> BookingResponse:
        """
        Cancel a booking and release seats.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            BookingResponse: Cancelled booking details
        
        Raises:
            HTTPException: Various error conditions
        """
        logger.info(f"Cancelling booking {booking_id}")
        
        # Get booking
        booking = await self.repository.get_by_id(booking_id)
        
        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "BOOKING_NOT_FOUND",
                    "message": f"Booking with ID {booking_id} not found",
                    "details": {}
                }
            )
        
        # Check if already cancelled
        if booking.status == "CANCELLED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "BOOKING_ALREADY_CANCELLED",
                    "message": "This booking has already been cancelled",
                    "details": {"cancelled_at": booking.cancelled_at.isoformat() if booking.cancelled_at else None}
                }
            )
        
        # Update booking status to CANCELLED
        booking = await self.repository.cancel(booking_id)
        
        # Release reservation in Flight Service
        try:
            result = self.flight_client.release_reservation(booking_id)
            logger.info(
                f"Released {result['seats_released']} seats for booking {booking_id}"
            )
        except grpc.RpcError as e:
            # Log error but don't fail the cancellation
            # The booking is already cancelled in our database
            logger.error(f"Failed to release reservation: {e.code()} - {e.details()}")
            # In production, this should trigger a retry mechanism or alert
        
        # Get flight details
        flight_summary = None
        try:
            flight = self.flight_client.get_flight(booking.flight_id)
            if flight:
                flight_summary = FlightSummary(
                    flight_number=flight.flight_number,
                    airline=flight.airline,
                    origin=flight.origin,
                    destination=flight.destination,
                    departure_time=flight.departure_time,
                    arrival_time=flight.arrival_time
                )
        except Exception as e:
            logger.warning(f"Failed to get flight details: {e}")
        
        return BookingResponse(
            id=booking.id,
            user_id=booking.user_id,
            flight_id=booking.flight_id,
            passenger_name=booking.passenger_name,
            passenger_email=booking.passenger_email,
            seat_count=booking.seat_count,
            total_price=float(booking.total_price),
            status=booking.status,
            booking_reference=booking.booking_reference,
            created_at=booking.created_at,
            updated_at=booking.updated_at,
            cancelled_at=booking.cancelled_at,
            flight=flight_summary
        )
    
    async def list_user_bookings(
        self,
        user_id: int,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> tuple[List[BookingResponse], dict]:
        """
        List bookings for a user with pagination.
        
        Args:
            user_id: User ID
            status: Optional status filter
            page: Page number
            page_size: Results per page
        
        Returns:
            Tuple of (bookings list, pagination dict)
        """
        bookings, total_count = await self.repository.get_by_user(
            user_id=user_id,
            status=status,
            page=page,
            page_size=page_size
        )
        
        # Convert to response models
        booking_responses = []
        for booking in bookings:
            # Get flight details
            flight_summary = None
            try:
                flight = self.flight_client.get_flight(booking.flight_id)
                if flight:
                    flight_summary = FlightSummary(
                        flight_number=flight.flight_number,
                        airline=flight.airline,
                        origin=flight.origin,
                        destination=flight.destination,
                        departure_time=flight.departure_time,
                        arrival_time=flight.arrival_time
                    )
            except Exception as e:
                logger.warning(f"Failed to get flight details for booking {booking.id}: {e}")
            
            booking_responses.append(BookingResponse(
                id=booking.id,
                user_id=booking.user_id,
                flight_id=booking.flight_id,
                passenger_name=booking.passenger_name,
                passenger_email=booking.passenger_email,
                seat_count=booking.seat_count,
                total_price=float(booking.total_price),
                status=booking.status,
                booking_reference=booking.booking_reference,
                created_at=booking.created_at,
                updated_at=booking.updated_at,
                cancelled_at=booking.cancelled_at,
                flight=flight_summary
            ))
        
        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size
        pagination = {
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages
        }
        
        return booking_responses, pagination
