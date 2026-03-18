"""gRPC client for Flight Service communication."""

import grpc
import jwt
import logging
from typing import Optional, List
from datetime import datetime, timedelta

from app.config import settings
from app.schemas import FlightResponse

# Import generated protobuf classes (will be generated from proto file)
try:
    from proto import flight_service_pb2, flight_service_pb2_grpc
except ImportError:
    # Fallback for when proto files are not yet generated
    flight_service_pb2 = None
    flight_service_pb2_grpc = None

logger = logging.getLogger(__name__)


class FlightServiceClient:
    """Client for communicating with Flight Service via gRPC."""
    
    def __init__(self):
        """Initialize gRPC client."""
        self.channel: Optional[grpc.Channel] = None
        self.stub: Optional[any] = None
        self._connect()
    
    def _connect(self) -> None:
        """Establish gRPC connection to Flight Service."""
        try:
            self.channel = grpc.insecure_channel(settings.flight_service_url)
            if flight_service_pb2_grpc:
                self.stub = flight_service_pb2_grpc.FlightServiceStub(self.channel)
            logger.info(f"Connected to Flight Service at {settings.flight_service_url}")
        except Exception as e:
            logger.error(f"Failed to connect to Flight Service: {e}")
            raise
    
    def _generate_service_jwt(self) -> str:
        """
        Generate JWT token for service-to-service authentication.
        
        Returns:
            str: JWT token
        """
        payload = {
            "sub": "booking-service",
            "service_name": "booking-service",
            "roles": ["internal_service"],
            "permissions": ["flight:search", "flight:reserve", "flight:release"],
            "iat": datetime.utcnow(),
            "exp": datetime.utcnow() + timedelta(seconds=settings.jwt_expiration_seconds)
        }
        
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        return token
    
    def _get_metadata(self) -> List[tuple]:
        """
        Get gRPC metadata with authentication token.
        
        Returns:
            List[tuple]: Metadata tuples
        """
        token = self._generate_service_jwt()
        return [('authorization', f'Bearer {token}')]
    
    def search_flights(
        self,
        origin: str,
        destination: str,
        date: Optional[str] = None,
        page_size: int = 50,
        page_token: str = ""
    ) -> tuple[List[FlightResponse], str, int]:
        """
        Search for flights matching criteria.
        
        Args:
            origin: Origin IATA code
            destination: Destination IATA code
            date: Optional date in YYYY-MM-DD format
            page_size: Maximum results per page
            page_token: Token for pagination
        
        Returns:
            Tuple of (flights list, next_page_token, total_count)
        
        Raises:
            grpc.RpcError: If gRPC call fails
        """
        if not flight_service_pb2:
            raise RuntimeError("Proto files not generated. Run generate_proto.sh first.")
        
        try:
            request = flight_service_pb2.SearchFlightsRequest(
                origin=origin,
                destination=destination,
                date=date or "",
                page_size=page_size,
                page_token=page_token
            )
            
            metadata = self._get_metadata()
            response = self.stub.SearchFlights(request, metadata=metadata)
            
            flights = []
            for flight in response.flights:
                flights.append(FlightResponse(
                    id=flight.id,
                    flight_number=flight.flight_number,
                    airline=flight.airline,
                    origin=flight.origin,
                    destination=flight.destination,
                    departure_time=flight.departure_time.ToDatetime(),
                    arrival_time=flight.arrival_time.ToDatetime(),
                    total_seats=flight.total_seats,
                    available_seats=flight.available_seats,
                    price=flight.price,
                    status=flight_service_pb2.FlightStatus.Name(flight.status),
                    created_at=flight.created_at.ToDatetime() if flight.HasField('created_at') else None,
                    updated_at=flight.updated_at.ToDatetime() if flight.HasField('updated_at') else None
                ))
            
            return flights, response.next_page_token, response.total_count
            
        except grpc.RpcError as e:
            logger.error(f"SearchFlights gRPC error: {e.code()} - {e.details()}")
            raise
    
    def get_flight(self, flight_id: int) -> Optional[FlightResponse]:
        """
        Get flight details by ID.
        
        Args:
            flight_id: Flight ID
        
        Returns:
            FlightResponse or None if not found
        
        Raises:
            grpc.RpcError: If gRPC call fails
        """
        if not flight_service_pb2:
            raise RuntimeError("Proto files not generated. Run generate_proto.sh first.")
        
        try:
            request = flight_service_pb2.GetFlightRequest(flight_id=flight_id)
            metadata = self._get_metadata()
            flight = self.stub.GetFlight(request, metadata=metadata)
            
            return FlightResponse(
                id=flight.id,
                flight_number=flight.flight_number,
                airline=flight.airline,
                origin=flight.origin,
                destination=flight.destination,
                departure_time=flight.departure_time.ToDatetime(),
                arrival_time=flight.arrival_time.ToDatetime(),
                total_seats=flight.total_seats,
                available_seats=flight.available_seats,
                price=flight.price,
                status=flight_service_pb2.FlightStatus.Name(flight.status),
                created_at=flight.created_at.ToDatetime() if flight.HasField('created_at') else None,
                updated_at=flight.updated_at.ToDatetime() if flight.HasField('updated_at') else None
            )
            
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.NOT_FOUND:
                logger.warning(f"Flight {flight_id} not found")
                return None
            logger.error(f"GetFlight gRPC error: {e.code()} - {e.details()}")
            raise
    
    def reserve_seats(
        self,
        flight_id: int,
        booking_id: int,
        seat_count: int,
        hold_duration_seconds: int = 0
    ) -> dict:
        """
        Reserve seats for a booking.
        
        Args:
            flight_id: Flight ID
            booking_id: Booking ID
            seat_count: Number of seats to reserve
            hold_duration_seconds: Optional hold duration (0 = permanent)
        
        Returns:
            dict: Reservation details
        
        Raises:
            grpc.RpcError: If reservation fails
        """
        if not flight_service_pb2:
            raise RuntimeError("Proto files not generated. Run generate_proto.sh first.")
        
        try:
            request = flight_service_pb2.ReserveSeatsRequest(
                flight_id=flight_id,
                booking_id=booking_id,
                seat_count=seat_count,
                hold_duration_seconds=hold_duration_seconds
            )
            
            metadata = self._get_metadata()
            response = self.stub.ReserveSeats(request, metadata=metadata)
            
            return {
                "reservation_id": response.reservation_id,
                "status": flight_service_pb2.ReservationStatus.Name(response.status),
                "reserved_at": response.reserved_at.ToDatetime(),
                "expires_at": response.expires_at.ToDatetime() if response.HasField('expires_at') else None,
                "remaining_seats": response.remaining_seats
            }
            
        except grpc.RpcError as e:
            logger.error(f"ReserveSeats gRPC error: {e.code()} - {e.details()}")
            raise
    
    def release_reservation(self, booking_id: int) -> dict:
        """
        Release a seat reservation.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            dict: Release result
        
        Raises:
            grpc.RpcError: If release fails
        """
        if not flight_service_pb2:
            raise RuntimeError("Proto files not generated. Run generate_proto.sh first.")
        
        try:
            request = flight_service_pb2.ReleaseReservationRequest(booking_id=booking_id)
            metadata = self._get_metadata()
            response = self.stub.ReleaseReservation(request, metadata=metadata)
            
            return {
                "success": response.success,
                "seats_released": response.seats_released,
                "new_available_seats": response.new_available_seats
            }
            
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.NOT_FOUND:
                logger.warning(f"Reservation for booking {booking_id} not found")
                return {"success": False, "seats_released": 0, "new_available_seats": 0}
            logger.error(f"ReleaseReservation gRPC error: {e.code()} - {e.details()}")
            raise
    
    def close(self) -> None:
        """Close gRPC channel."""
        if self.channel:
            self.channel.close()
            logger.info("Flight Service gRPC channel closed")


# Global client instance
_client: Optional[FlightServiceClient] = None


def get_flight_service_client() -> FlightServiceClient:
    """
    Get or create Flight Service client instance.
    
    Returns:
        FlightServiceClient: Client instance
    """
    global _client
    if _client is None:
        _client = FlightServiceClient()
    return _client


def close_flight_service_client() -> None:
    """Close Flight Service client."""
    global _client
    if _client:
        _client.close()
        _client = None
