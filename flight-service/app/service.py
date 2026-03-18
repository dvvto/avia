"""gRPC service implementation for Flight Service."""

import logging
from datetime import datetime
from typing import Optional

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from app.database import get_db_session
from app.repository import FlightRepository, ReservationRepository
from app.redis_client import (
    redis_client,
    get_flight_cache_key,
    get_search_cache_key,
    invalidate_flight_cache
)
from app.config import config
from app.models import Flight as FlightModel, SeatReservation as SeatReservationModel

# Import generated protobuf code (will be generated from proto file)
try:
    import flight_service_pb2
    import flight_service_pb2_grpc
except ImportError:
    # Fallback for development - these will be generated
    flight_service_pb2 = None
    flight_service_pb2_grpc = None

logger = logging.getLogger(__name__)


class FlightServiceServicer:
    """Implementation of FlightService gRPC service."""
    
    def SearchFlights(self, request, context):
        """
        Search for flights by origin, destination, and optional date.
        
        Implements caching with Redis (TTL: 10 minutes).
        """
        logger.info(
            f"SearchFlights: origin={request.origin}, "
            f"destination={request.destination}, date={request.date}"
        )
        
        # Validate required fields
        if not request.origin or not request.destination:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "origin and destination are required"
            )
        
        # Check cache first
        cache_key = get_search_cache_key(
            request.origin,
            request.destination,
            request.date or "any"
        )
        cached_result = redis_client.get(cache_key)
        
        if cached_result:
            logger.info(f"Cache HIT for search: {cache_key}")
            # Return cached result (would need to deserialize properly)
            # For now, proceed to database query
        
        # Query database
        page_size = min(request.page_size or 50, 100)
        offset = 0  # Simple pagination - could parse page_token for offset
        
        try:
            with get_db_session() as session:
                repo = FlightRepository(session)
                flights, total_count = repo.search_flights(
                    origin=request.origin,
                    destination=request.destination,
                    date=request.date if request.date else None,
                    page_size=page_size,
                    offset=offset
                )
                
                # Convert to protobuf messages
                flight_messages = [
                    self._flight_to_proto(flight) for flight in flights
                ]
                
                # Cache the result
                cache_data = {
                    "flights": [self._flight_to_dict(f) for f in flights],
                    "total_count": total_count
                }
                redis_client.set(cache_key, cache_data, config.CACHE_TTL_SEARCH)
                
                response = flight_service_pb2.SearchFlightsResponse(
                    flights=flight_messages,
                    total_count=total_count,
                    next_page_token=""  # Simple implementation
                )
                
                logger.info(f"SearchFlights: returned {len(flights)} flights")
                return response
                
        except Exception as e:
            logger.error(f"SearchFlights error: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Internal error: {str(e)}")
    
    def GetFlight(self, request, context):
        """
        Get flight by ID.
        
        Implements caching with Redis (TTL: 5 minutes).
        """
        logger.info(f"GetFlight: flight_id={request.flight_id}")
        
        if not request.flight_id:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "flight_id is required"
            )
        
        # Check cache first
        cache_key = get_flight_cache_key(request.flight_id)
        cached_flight = redis_client.get(cache_key)
        
        if cached_flight:
            logger.info(f"Cache HIT for flight: {request.flight_id}")
            # Return cached result (would need to deserialize properly)
        
        # Query database
        try:
            with get_db_session() as session:
                repo = FlightRepository(session)
                flight = repo.get_flight_by_id(request.flight_id)
                
                if not flight:
                    context.abort(
                        grpc.StatusCode.NOT_FOUND,
                        f"Flight {request.flight_id} not found"
                    )
                
                # Cache the result
                flight_dict = self._flight_to_dict(flight)
                redis_client.set(cache_key, flight_dict, config.CACHE_TTL_FLIGHT)
                
                return self._flight_to_proto(flight)
                
        except Exception as e:
            logger.error(f"GetFlight error: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Internal error: {str(e)}")
    
    def ReserveSeats(self, request, context):
        """
        Reserve seats atomically with SELECT FOR UPDATE.
        
        This is the CRITICAL operation that prevents race conditions.
        """
        logger.info(
            f"ReserveSeats: flight_id={request.flight_id}, "
            f"booking_id={request.booking_id}, seat_count={request.seat_count}"
        )
        
        # Validate input
        if not request.flight_id or not request.booking_id:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "flight_id and booking_id are required"
            )
        
        if request.seat_count <= 0:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "seat_count must be greater than 0"
            )
        
        try:
            with get_db_session() as session:
                flight_repo = FlightRepository(session)
                reservation_repo = ReservationRepository(session)
                
                # Check for idempotency - if booking_id already has a reservation
                existing_reservation = reservation_repo.get_reservation_by_booking_id(
                    request.booking_id
                )
                
                if existing_reservation:
                    logger.info(
                        f"Idempotent request: booking {request.booking_id} "
                        f"already has reservation {existing_reservation.id}"
                    )
                    
                    # Return existing reservation
                    flight = flight_repo.get_flight_by_id(existing_reservation.flight_id)
                    
                    return flight_service_pb2.ReserveSeatsResponse(
                        reservation_id=existing_reservation.id,
                        status=self._reservation_status_to_proto(existing_reservation.status),
                        reserved_at=self._datetime_to_timestamp(existing_reservation.reserved_at),
                        expires_at=self._datetime_to_timestamp(existing_reservation.expires_at),
                        remaining_seats=flight.available_seats if flight else 0
                    )
                
                # CRITICAL: Lock the flight row with SELECT FOR UPDATE
                flight = flight_repo.get_flight_by_id_for_update(request.flight_id)
                
                if not flight:
                    context.abort(
                        grpc.StatusCode.NOT_FOUND,
                        f"Flight {request.flight_id} not found"
                    )
                
                # Check flight status
                if flight.status != "SCHEDULED":
                    context.abort(
                        grpc.StatusCode.FAILED_PRECONDITION,
                        f"Flight is not in SCHEDULED status: {flight.status}"
                    )
                
                # Check seat availability
                if flight.available_seats < request.seat_count:
                    logger.warning(
                        f"Insufficient seats for flight {request.flight_id}: "
                        f"requested={request.seat_count}, available={flight.available_seats}"
                    )
                    context.abort(
                        grpc.StatusCode.RESOURCE_EXHAUSTED,
                        f"Insufficient seats available: {flight.available_seats} < {request.seat_count}"
                    )
                
                # Update flight availability
                flight.available_seats -= request.seat_count
                flight.updated_at = datetime.utcnow()
                
                # Create reservation
                reservation = reservation_repo.create_reservation(
                    flight_id=request.flight_id,
                    booking_id=request.booking_id,
                    seat_count=request.seat_count,
                    hold_duration_seconds=request.hold_duration_seconds
                )
                
                # Commit happens automatically via context manager
                session.flush()  # Ensure IDs are generated
                
                logger.info(
                    f"Reserved {request.seat_count} seats on flight {request.flight_id} "
                    f"for booking {request.booking_id}, "
                    f"remaining seats: {flight.available_seats}"
                )
                
                # Invalidate cache
                invalidate_flight_cache(request.flight_id)
                
                return flight_service_pb2.ReserveSeatsResponse(
                    reservation_id=reservation.id,
                    status=flight_service_pb2.RESERVATION_STATUS_ACTIVE,
                    reserved_at=self._datetime_to_timestamp(reservation.reserved_at),
                    expires_at=self._datetime_to_timestamp(reservation.expires_at),
                    remaining_seats=flight.available_seats
                )
                
        except grpc.RpcError:
            raise
        except Exception as e:
            logger.error(f"ReserveSeats error: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Internal error: {str(e)}")
    
    def ReleaseReservation(self, request, context):
        """
        Release a seat reservation and return seats to availability.
        
        Idempotent operation.
        """
        logger.info(f"ReleaseReservation: booking_id={request.booking_id}")
        
        if not request.booking_id:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "booking_id is required"
            )
        
        try:
            with get_db_session() as session:
                flight_repo = FlightRepository(session)
                reservation_repo = ReservationRepository(session)
                
                # CRITICAL: Lock the reservation with SELECT FOR UPDATE
                reservation = reservation_repo.get_reservation_by_booking_id_for_update(
                    request.booking_id
                )
                
                if not reservation:
                    context.abort(
                        grpc.StatusCode.NOT_FOUND,
                        f"Reservation for booking {request.booking_id} not found"
                    )
                
                # Check if already released (idempotency)
                if reservation.status == "RELEASED":
                    logger.info(
                        f"Idempotent request: reservation for booking {request.booking_id} "
                        f"already released"
                    )
                    
                    flight = flight_repo.get_flight_by_id(reservation.flight_id)
                    
                    return flight_service_pb2.ReleaseReservationResponse(
                        success=True,
                        seats_released=0,
                        new_available_seats=flight.available_seats if flight else 0
                    )
                
                # Check if reservation is active
                if reservation.status != "ACTIVE":
                    context.abort(
                        grpc.StatusCode.FAILED_PRECONDITION,
                        f"Reservation status is {reservation.status}, cannot release"
                    )
                
                # Lock the flight
                flight = flight_repo.get_flight_by_id_for_update(reservation.flight_id)
                
                if not flight:
                    logger.error(f"Flight {reservation.flight_id} not found for reservation release")
                    context.abort(
                        grpc.StatusCode.INTERNAL,
                        "Flight not found for reservation"
                    )
                
                # Return seats to availability
                seat_count = reservation.seat_count
                flight.available_seats += seat_count
                flight.updated_at = datetime.utcnow()
                
                # Mark reservation as released
                reservation.status = "RELEASED"
                reservation.released_at = datetime.utcnow()
                
                logger.info(
                    f"Released {seat_count} seats for booking {request.booking_id}, "
                    f"new availability: {flight.available_seats}"
                )
                
                # Invalidate cache
                invalidate_flight_cache(reservation.flight_id)
                
                return flight_service_pb2.ReleaseReservationResponse(
                    success=True,
                    seats_released=seat_count,
                    new_available_seats=flight.available_seats
                )
                
        except grpc.RpcError:
            raise
        except Exception as e:
            logger.error(f"ReleaseReservation error: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Internal error: {str(e)}")
    
    def GetReservation(self, request, context):
        """Get reservation details by booking_id."""
        logger.info(f"GetReservation: booking_id={request.booking_id}")
        
        if not request.booking_id:
            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "booking_id is required"
            )
        
        try:
            with get_db_session() as session:
                repo = ReservationRepository(session)
                reservation = repo.get_reservation_by_booking_id(request.booking_id)
                
                if not reservation:
                    context.abort(
                        grpc.StatusCode.NOT_FOUND,
                        f"Reservation for booking {request.booking_id} not found"
                    )
                
                return self._reservation_to_proto(reservation)
                
        except grpc.RpcError:
            raise
        except Exception as e:
            logger.error(f"GetReservation error: {e}", exc_info=True)
            context.abort(grpc.StatusCode.INTERNAL, f"Internal error: {str(e)}")
    
    # Helper methods for conversion
    
    def _flight_to_proto(self, flight: FlightModel):
        """Convert Flight model to protobuf message."""
        return flight_service_pb2.Flight(
            id=flight.id,
            flight_number=flight.flight_number,
            airline=flight.airline,
            origin=flight.origin,
            destination=flight.destination,
            departure_time=self._datetime_to_timestamp(flight.departure_time),
            arrival_time=self._datetime_to_timestamp(flight.arrival_time),
            total_seats=flight.total_seats,
            available_seats=flight.available_seats,
            price=float(flight.price),
            status=self._flight_status_to_proto(flight.status),
            created_at=self._datetime_to_timestamp(flight.created_at),
            updated_at=self._datetime_to_timestamp(flight.updated_at)
        )
    
    def _reservation_to_proto(self, reservation: SeatReservationModel):
        """Convert SeatReservation model to protobuf message."""
        return flight_service_pb2.SeatReservation(
            id=reservation.id,
            flight_id=reservation.flight_id,
            booking_id=reservation.booking_id,
            seat_count=reservation.seat_count,
            status=self._reservation_status_to_proto(reservation.status),
            reserved_at=self._datetime_to_timestamp(reservation.reserved_at),
            expires_at=self._datetime_to_timestamp(reservation.expires_at),
            released_at=self._datetime_to_timestamp(reservation.released_at)
        )
    
    def _flight_to_dict(self, flight: FlightModel) -> dict:
        """Convert Flight model to dictionary for caching."""
        return {
            "id": flight.id,
            "flight_number": flight.flight_number,
            "airline": flight.airline,
            "origin": flight.origin,
            "destination": flight.destination,
            "departure_time": flight.departure_time.isoformat(),
            "arrival_time": flight.arrival_time.isoformat(),
            "total_seats": flight.total_seats,
            "available_seats": flight.available_seats,
            "price": float(flight.price),
            "status": flight.status
        }
    
    def _datetime_to_timestamp(self, dt: Optional[datetime]) -> Optional[Timestamp]:
        """Convert datetime to protobuf Timestamp."""
        if dt is None:
            return None
        
        timestamp = Timestamp()
        timestamp.FromDatetime(dt)
        return timestamp
    
    def _flight_status_to_proto(self, status: str):
        """Convert flight status string to protobuf enum."""
        status_map = {
            "SCHEDULED": flight_service_pb2.FLIGHT_STATUS_SCHEDULED,
            "DEPARTED": flight_service_pb2.FLIGHT_STATUS_DEPARTED,
            "CANCELLED": flight_service_pb2.FLIGHT_STATUS_CANCELLED,
            "COMPLETED": flight_service_pb2.FLIGHT_STATUS_COMPLETED
        }
        return status_map.get(status, flight_service_pb2.FLIGHT_STATUS_UNSPECIFIED)
    
    def _reservation_status_to_proto(self, status: str):
        """Convert reservation status string to protobuf enum."""
        status_map = {
            "ACTIVE": flight_service_pb2.RESERVATION_STATUS_ACTIVE,
            "RELEASED": flight_service_pb2.RESERVATION_STATUS_RELEASED,
            "EXPIRED": flight_service_pb2.RESERVATION_STATUS_EXPIRED
        }
        return status_map.get(status, flight_service_pb2.RESERVATION_STATUS_UNSPECIFIED)
