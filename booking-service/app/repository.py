"""Repository layer for database operations."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from typing import Optional, List
import logging

from app.models import Booking

logger = logging.getLogger(__name__)


class BookingRepository:
    """Repository for booking database operations."""
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.
        
        Args:
            session: AsyncSession instance
        """
        self.session = session
    
    async def create(self, booking: Booking) -> Booking:
        """
        Create a new booking.
        
        Args:
            booking: Booking instance to create
        
        Returns:
            Booking: Created booking with ID
        """
        try:
            self.session.add(booking)
            await self.session.commit()
            await self.session.refresh(booking)
            logger.info(f"Created booking {booking.id} with reference {booking.booking_reference}")
            return booking
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create booking: {e}")
            raise
    
    async def get_by_id(self, booking_id: int) -> Optional[Booking]:
        """
        Get booking by ID.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Booking or None if not found
        """
        try:
            result = await self.session.execute(
                select(Booking).where(Booking.id == booking_id)
            )
            booking = result.scalar_one_or_none()
            return booking
        except Exception as e:
            logger.error(f"Failed to get booking {booking_id}: {e}")
            raise
    
    async def get_by_reference(self, booking_reference: str) -> Optional[Booking]:
        """
        Get booking by booking reference.
        
        Args:
            booking_reference: Booking reference code
        
        Returns:
            Booking or None if not found
        """
        try:
            result = await self.session.execute(
                select(Booking).where(Booking.booking_reference == booking_reference)
            )
            booking = result.scalar_one_or_none()
            return booking
        except Exception as e:
            logger.error(f"Failed to get booking by reference {booking_reference}: {e}")
            raise
    
    async def get_by_user(
        self,
        user_id: int,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> tuple[List[Booking], int]:
        """
        Get bookings for a user with pagination.
        
        Args:
            user_id: User ID
            status: Optional status filter
            page: Page number (1-indexed)
            page_size: Results per page
        
        Returns:
            Tuple of (bookings list, total count)
        """
        try:
            # Build query
            query = select(Booking).where(Booking.user_id == user_id)
            
            if status:
                query = query.where(Booking.status == status)
            
            # Get total count
            count_query = select(func.count()).select_from(Booking).where(Booking.user_id == user_id)
            if status:
                count_query = count_query.where(Booking.status == status)
            
            total_result = await self.session.execute(count_query)
            total_count = total_result.scalar()
            
            # Apply pagination and ordering
            query = query.order_by(Booking.created_at.desc())
            query = query.offset((page - 1) * page_size).limit(page_size)
            
            # Execute query
            result = await self.session.execute(query)
            bookings = result.scalars().all()
            
            return list(bookings), total_count
            
        except Exception as e:
            logger.error(f"Failed to get bookings for user {user_id}: {e}")
            raise
    
    async def update(self, booking: Booking) -> Booking:
        """
        Update an existing booking.
        
        Args:
            booking: Booking instance with updated fields
        
        Returns:
            Booking: Updated booking
        """
        try:
            await self.session.commit()
            await self.session.refresh(booking)
            logger.info(f"Updated booking {booking.id}")
            return booking
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to update booking {booking.id}: {e}")
            raise
    
    async def cancel(self, booking_id: int) -> Optional[Booking]:
        """
        Cancel a booking by ID.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Booking or None if not found
        """
        try:
            booking = await self.get_by_id(booking_id)
            if not booking:
                return None
            
            if booking.status != "CONFIRMED":
                logger.warning(f"Booking {booking_id} is already {booking.status}")
                return booking
            
            booking.status = "CANCELLED"
            from datetime import datetime
            booking.cancelled_at = datetime.utcnow()
            
            await self.session.commit()
            await self.session.refresh(booking)
            logger.info(f"Cancelled booking {booking_id}")
            return booking
            
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to cancel booking {booking_id}: {e}")
            raise
    
    async def delete(self, booking_id: int) -> bool:
        """
        Delete a booking by ID.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            bool: True if deleted, False if not found
        """
        try:
            booking = await self.get_by_id(booking_id)
            if not booking:
                return False
            
            await self.session.delete(booking)
            await self.session.commit()
            logger.info(f"Deleted booking {booking_id}")
            return True
            
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to delete booking {booking_id}: {e}")
            raise
