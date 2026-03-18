"""SQLAlchemy models for Booking Service."""

from sqlalchemy import (
    BigInteger,
    String,
    Integer,
    Numeric,
    DateTime,
    CheckConstraint,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional

from app.database import Base


class Booking(Base):
    """Booking model representing a flight booking."""
    
    __tablename__ = "booking"
    
    # Primary key
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    
    # Foreign keys
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    flight_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    
    # Passenger information
    passenger_name: Mapped[str] = mapped_column(String(255), nullable=False)
    passenger_email: Mapped[str] = mapped_column(String(255), nullable=False)
    
    # Booking details
    seat_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="CONFIRMED",
        index=True
    )
    booking_reference: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        unique=True,
        index=True
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    
    # Constraints
    __table_args__ = (
        CheckConstraint("seat_count > 0", name="check_seat_count_positive"),
        CheckConstraint("total_price > 0", name="check_total_price_positive"),
        CheckConstraint(
            "status IN ('CONFIRMED', 'CANCELLED')",
            name="check_status_valid"
        ),
        CheckConstraint(
            "passenger_email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$'",
            name="check_email_format"
        ),
        Index("idx_booking_user", "user_id"),
        Index("idx_booking_flight", "flight_id"),
        Index("idx_booking_reference", "booking_reference", unique=True),
        Index("idx_booking_status", "status"),
        Index("idx_booking_created", "created_at"),
    )
    
    def __repr__(self) -> str:
        """String representation of Booking."""
        return (
            f"<Booking(id={self.id}, "
            f"booking_reference={self.booking_reference}, "
            f"status={self.status})>"
        )
