-- Booking Service Database Schema
-- Initial migration for booking table

-- Create booking table
CREATE TABLE booking (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    flight_id BIGINT NOT NULL,
    passenger_name VARCHAR(255) NOT NULL,
    passenger_email VARCHAR(255) NOT NULL,
    seat_count INTEGER NOT NULL,
    total_price DECIMAL(10, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED',
    booking_reference VARCHAR(10) NOT NULL UNIQUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    cancelled_at TIMESTAMP WITH TIME ZONE NULL,
    
    -- Constraints
    CONSTRAINT check_seat_count_positive CHECK (seat_count > 0),
    CONSTRAINT check_total_price_positive CHECK (total_price > 0),
    CONSTRAINT check_status_valid CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    CONSTRAINT check_email_format CHECK (passenger_email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')
);

-- Create indexes for performance
CREATE INDEX idx_booking_user ON booking(user_id);
CREATE INDEX idx_booking_flight ON booking(flight_id);
CREATE UNIQUE INDEX idx_booking_reference ON booking(booking_reference);
CREATE INDEX idx_booking_status ON booking(status);
CREATE INDEX idx_booking_created ON booking(created_at);

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger to automatically update updated_at
CREATE TRIGGER update_booking_updated_at
    BEFORE UPDATE ON booking
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Add comments for documentation
COMMENT ON TABLE booking IS 'Booking records with price snapshot and passenger details';
COMMENT ON COLUMN booking.id IS 'Primary key';
COMMENT ON COLUMN booking.user_id IS 'Reference to User Service or local user table';
COMMENT ON COLUMN booking.flight_id IS 'Reference to Flight Service flight.id';
COMMENT ON COLUMN booking.passenger_name IS 'Passenger full name';
COMMENT ON COLUMN booking.passenger_email IS 'Passenger email address';
COMMENT ON COLUMN booking.seat_count IS 'Number of seats booked';
COMMENT ON COLUMN booking.total_price IS 'Price snapshot at booking time (immutable)';
COMMENT ON COLUMN booking.status IS 'Booking status: CONFIRMED or CANCELLED';
COMMENT ON COLUMN booking.booking_reference IS 'Human-readable booking code (e.g., ABC123XY)';
COMMENT ON COLUMN booking.created_at IS 'Timestamp when booking was created';
COMMENT ON COLUMN booking.updated_at IS 'Timestamp when booking was last updated';
COMMENT ON COLUMN booking.cancelled_at IS 'Timestamp when booking was cancelled (NULL if not cancelled)';
