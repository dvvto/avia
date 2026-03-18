"""SQLAlchemy models for Flight Service."""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, String, Integer, Numeric, DateTime, Date, CheckConstraint,
    Index, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


class Flight(Base):
    """Flight model representing flight information and seat availability."""
    
    __tablename__ = "flight"
    
    # Primary Key
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    
    # Flight Information
    flight_number: Mapped[str] = mapped_column(String(10), nullable=False)
    airline: Mapped[str] = mapped_column(String(100), nullable=False)
    origin: Mapped[str] = mapped_column(String(3), nullable=False, comment="IATA code")
    destination: Mapped[str] = mapped_column(String(3), nullable=False, comment="IATA code")
    
    # Timing
    departure_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    arrival_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    departure_date: Mapped[datetime] = mapped_column(Date, nullable=False, comment="Extracted from departure_time for indexing")
    
    # Seat Management
    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    available_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    
    # Pricing
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    
    # Status
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="SCHEDULED",
        comment="SCHEDULED, DEPARTED, CANCELLED, COMPLETED"
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    
    # Relationships
    reservations: Mapped[list["SeatReservation"]] = relationship(
        "SeatReservation",
        back_populates="flight",
        cascade="all, delete-orphan"
    )
    
    # Constraints
    __table_args__ = (
        # Unique constraint on flight_number and departure_date
        UniqueConstraint("flight_number", "departure_date", name="idx_flight_unique"),
        
        # Search optimization index
        Index("idx_flight_search", "origin", "destination", "departure_date", "status"),
        
        # Status index
        Index("idx_flight_status", "status"),
        
        # Departure time index
        Index("idx_flight_departure", "departure_time"),
        
        # Business rule constraints
        CheckConstraint("total_seats > 0", name="check_total_seats_positive"),
        CheckConstraint("available_seats >= 0", name="check_available_seats_non_negative"),
        CheckConstraint("available_seats <= total_seats", name="check_available_seats_lte_total"),
        CheckConstraint("price > 0", name="check_price_positive"),
        CheckConstraint("arrival_time > departure_time", name="check_arrival_after_departure"),
        CheckConstraint(
            "status IN ('SCHEDULED', 'DEPARTED', 'CANCELLED', 'COMPLETED')",
            name="check_valid_status"
        ),
    )
    
    def __repr__(self) -> str:
        return (
            f"<Flight(id={self.id}, flight_number='{self.flight_number}', "
            f"origin='{self.origin}', destination='{self.destination}', "
            f"available_seats={self.available_seats}/{self.total_seats})>"
        )


class SeatReservation(Base):
    """Seat reservation model linking bookings to flight seat allocations."""
    
    __tablename__ = "seat_reservation"
    
    # Primary Key
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    
    # Foreign Keys
    flight_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("flight.id", ondelete="CASCADE"),
        nullable=False
    )
    booking_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        unique=True,
        comment="Foreign key to Booking Service booking.id"
    )
    
    # Reservation Details
    seat_count: Mapped[int] = mapped_column(Integer, nullable=False)
    
    # Status
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="ACTIVE, RELEASED, EXPIRED"
    )
    
    # Timestamps
    reserved_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True,
        comment="Optional expiration for temporary holds"
    )
    released_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
    )
    
    # Relationships
    flight: Mapped["Flight"] = relationship("Flight", back_populates="reservations")
    
    # Constraints
    __table_args__ = (
        # Indexes
        Index("idx_reservation_flight", "flight_id"),
        Index("idx_reservation_booking", "booking_id", unique=True),
        Index("idx_reservation_status", "status"),
        Index("idx_reservation_expiry", "expires_at"),
        
        # Business rule constraints
        CheckConstraint("seat_count > 0", name="check_seat_count_positive"),
        CheckConstraint(
            "status IN ('ACTIVE', 'RELEASED', 'EXPIRED')",
            name="check_valid_reservation_status"
        ),
    )
    
    def __repr__(self) -> str:
        return (
            f"<SeatReservation(id={self.id}, booking_id={self.booking_id}, "
            f"flight_id={self.flight_id}, seat_count={self.seat_count}, "
            f"status='{self.status}')>"
        )
