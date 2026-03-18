"""Database repository for flight and reservation operations."""

import logging
from datetime import datetime, timedelta
from typing import Optional, List, Tuple

from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from app.models import Flight, SeatReservation

logger = logging.getLogger(__name__)


class FlightRepository:
    """Repository for flight-related database operations."""
    
    def __init__(self, session: Session):
        """
        Initialize repository with database session.
        
        Args:
            session: SQLAlchemy database session
        """
        self.session = session
    
    def search_flights(
        self,
        origin: str,
        destination: str,
        date: Optional[str] = None,
        page_size: int = 50,
        offset: int = 0
    ) -> Tuple[List[Flight], int]:
        """
        Search for flights by origin, destination, and optional date.
        
        Args:
            origin: Origin IATA code
            destination: Destination IATA code
            date: Optional date in YYYY-MM-DD format
            page_size: Maximum number of results
            offset: Offset for pagination
            
        Returns:
            Tuple of (list of flights, total count)
        """
        query = select(Flight).where(
            and_(
                Flight.origin == origin,
                Flight.destination == destination,
                Flight.status == "SCHEDULED"
            )
        )
        
        # Add date filter if provided
        if date:
            query = query.where(Flight.departure_date == date)
        
        # Order by departure time
        query = query.order_by(Flight.departure_time)
        
        # Get total count
        count_query = select(Flight).where(
            and_(
                Flight.origin == origin,
                Flight.destination == destination,
                Flight.status == "SCHEDULED"
            )
        )
        if date:
            count_query = count_query.where(Flight.departure_date == date)
        
        total_count = len(self.session.execute(count_query).scalars().all())
        
        # Apply pagination
        query = query.limit(page_size).offset(offset)
        
        flights = self.session.execute(query).scalars().all()
        
        logger.info(
            f"Search flights: {origin}->{destination} date={date}, "
            f"found {len(flights)}/{total_count}"
        )
        
        return list(flights), total_count
    
    def get_flight_by_id(self, flight_id: int) -> Optional[Flight]:
        """
        Get flight by ID.
        
        Args:
            flight_id: Flight ID
            
        Returns:
            Flight object or None if not found
        """
        flight = self.session.get(Flight, flight_id)
        
        if flight:
            logger.debug(f"Retrieved flight {flight_id}")
        else:
            logger.warning(f"Flight {flight_id} not found")
        
        return flight
    
    def get_flight_by_id_for_update(self, flight_id: int) -> Optional[Flight]:
        """
        Get flight by ID with row-level lock (SELECT FOR UPDATE).
        
        This is CRITICAL for preventing race conditions during seat reservations.
        
        Args:
            flight_id: Flight ID
            
        Returns:
            Flight object or None if not found
        """
        query = select(Flight).where(Flight.id == flight_id).with_for_update()
        flight = self.session.execute(query).scalar_one_or_none()
        
        if flight:
            logger.debug(f"Locked flight {flight_id} for update")
        else:
            logger.warning(f"Flight {flight_id} not found for update")
        
        return flight
    
    def update_flight_availability(
        self,
        flight_id: int,
        seat_delta: int
    ) -> bool:
        """
        Update flight available seats.
        
        Args:
            flight_id: Flight ID
            seat_delta: Change in available seats (negative for reservation, positive for release)
            
        Returns:
            True if successful, False otherwise
        """
        flight = self.session.get(Flight, flight_id)
        
        if not flight:
            logger.error(f"Cannot update availability: flight {flight_id} not found")
            return False
        
        new_availability = flight.available_seats + seat_delta
        
        if new_availability < 0 or new_availability > flight.total_seats:
            logger.error(
                f"Invalid seat update for flight {flight_id}: "
                f"{flight.available_seats} + {seat_delta} = {new_availability}"
            )
            return False
        
        flight.available_seats = new_availability
        flight.updated_at = datetime.utcnow()
        
        logger.info(
            f"Updated flight {flight_id} availability: "
            f"{flight.available_seats - seat_delta} -> {flight.available_seats}"
        )
        
        return True


class ReservationRepository:
    """Repository for seat reservation operations."""
    
    def __init__(self, session: Session):
        """
        Initialize repository with database session.
        
        Args:
            session: SQLAlchemy database session
        """
        self.session = session
    
    def get_reservation_by_booking_id(
        self,
        booking_id: int
    ) -> Optional[SeatReservation]:
        """
        Get reservation by booking ID.
        
        Args:
            booking_id: Booking ID
            
        Returns:
            SeatReservation object or None if not found
        """
        query = select(SeatReservation).where(
            SeatReservation.booking_id == booking_id
        )
        reservation = self.session.execute(query).scalar_one_or_none()
        
        if reservation:
            logger.debug(f"Retrieved reservation for booking {booking_id}")
        else:
            logger.debug(f"No reservation found for booking {booking_id}")
        
        return reservation
    
    def get_reservation_by_booking_id_for_update(
        self,
        booking_id: int
    ) -> Optional[SeatReservation]:
        """
        Get reservation by booking ID with row-level lock (SELECT FOR UPDATE).
        
        Args:
            booking_id: Booking ID
            
        Returns:
            SeatReservation object or None if not found
        """
        query = select(SeatReservation).where(
            SeatReservation.booking_id == booking_id
        ).with_for_update()
        
        reservation = self.session.execute(query).scalar_one_or_none()
        
        if reservation:
            logger.debug(f"Locked reservation for booking {booking_id}")
        else:
            logger.debug(f"No reservation found for booking {booking_id}")
        
        return reservation
    
    def create_reservation(
        self,
        flight_id: int,
        booking_id: int,
        seat_count: int,
        hold_duration_seconds: int = 0
    ) -> SeatReservation:
        """
        Create a new seat reservation.
        
        Args:
            flight_id: Flight ID
            booking_id: Booking ID
            seat_count: Number of seats to reserve
            hold_duration_seconds: Optional hold duration (0 = permanent)
            
        Returns:
            Created SeatReservation object
        """
        now = datetime.utcnow()
        expires_at = None
        
        if hold_duration_seconds > 0:
            expires_at = now + timedelta(seconds=hold_duration_seconds)
        
        reservation = SeatReservation(
            flight_id=flight_id,
            booking_id=booking_id,
            seat_count=seat_count,
            status="ACTIVE",
            reserved_at=now,
            expires_at=expires_at
        )
        
        self.session.add(reservation)
        
        logger.info(
            f"Created reservation: booking_id={booking_id}, "
            f"flight_id={flight_id}, seats={seat_count}, "
            f"expires_at={expires_at}"
        )
        
        return reservation
    
    def release_reservation(
        self,
        reservation: SeatReservation
    ) -> bool:
        """
        Release a seat reservation.
        
        Args:
            reservation: SeatReservation object to release
            
        Returns:
            True if successful, False otherwise
        """
        if reservation.status != "ACTIVE":
            logger.warning(
                f"Cannot release reservation {reservation.id}: "
                f"status is {reservation.status}"
            )
            return False
        
        reservation.status = "RELEASED"
        reservation.released_at = datetime.utcnow()
        
        logger.info(
            f"Released reservation {reservation.id} for booking {reservation.booking_id}"
        )
        
        return True
