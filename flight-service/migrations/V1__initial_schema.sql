-- Flight Service Database Schema
-- Flyway Migration V1: Initial Schema

-- ============================================
-- FLIGHT TABLE
-- ============================================

CREATE TABLE flight (
    id BIGSERIAL PRIMARY KEY,
    flight_number VARCHAR(10) NOT NULL,
    airline VARCHAR(100) NOT NULL,
    origin VARCHAR(3) NOT NULL,  -- IATA code
    destination VARCHAR(3) NOT NULL,  -- IATA code
    departure_time TIMESTAMP NOT NULL,
    arrival_time TIMESTAMP NOT NULL,
    departure_date DATE NOT NULL,  -- Extracted from departure_time for indexing
    total_seats INTEGER NOT NULL,
    available_seats INTEGER NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED',  -- SCHEDULED, DEPARTED, CANCELLED, COMPLETED
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_total_seats_positive CHECK (total_seats > 0),
    CONSTRAINT check_available_seats_non_negative CHECK (available_seats >= 0),
    CONSTRAINT check_available_seats_lte_total CHECK (available_seats <= total_seats),
    CONSTRAINT check_price_positive CHECK (price > 0),
    CONSTRAINT check_arrival_after_departure CHECK (arrival_time > departure_time),
    CONSTRAINT check_valid_status CHECK (status IN ('SCHEDULED', 'DEPARTED', 'CANCELLED', 'COMPLETED'))
);

-- Indexes for flight table
CREATE UNIQUE INDEX idx_flight_unique ON flight (flight_number, departure_date);
CREATE INDEX idx_flight_search ON flight (origin, destination, departure_date, status);
CREATE INDEX idx_flight_status ON flight (status);
CREATE INDEX idx_flight_departure ON flight (departure_time);

-- Comments
COMMENT ON TABLE flight IS 'Core flight information with seat availability tracking';
COMMENT ON COLUMN flight.origin IS 'IATA code, e.g., VKO';
COMMENT ON COLUMN flight.destination IS 'IATA code, e.g., LED';
COMMENT ON COLUMN flight.departure_date IS 'Extracted from departure_time for indexing';
COMMENT ON COLUMN flight.total_seats IS 'Must be > 0';
COMMENT ON COLUMN flight.available_seats IS 'Must be >= 0';
COMMENT ON COLUMN flight.price IS 'Must be > 0';
COMMENT ON COLUMN flight.status IS 'SCHEDULED, DEPARTED, CANCELLED, COMPLETED';

-- ============================================
-- SEAT RESERVATION TABLE
-- ============================================

CREATE TABLE seat_reservation (
    id BIGSERIAL PRIMARY KEY,
    flight_id BIGINT NOT NULL REFERENCES flight(id) ON DELETE CASCADE,
    booking_id BIGINT NOT NULL UNIQUE,  -- Foreign key to Booking Service booking.id
    seat_count INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE, RELEASED, EXPIRED
    reserved_at TIMESTAMP NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP NULL,  -- Optional expiration for temporary holds
    released_at TIMESTAMP NULL,
    
    -- Constraints
    CONSTRAINT check_seat_count_positive CHECK (seat_count > 0),
    CONSTRAINT check_valid_reservation_status CHECK (status IN ('ACTIVE', 'RELEASED', 'EXPIRED'))
);

-- Indexes for seat_reservation table
CREATE INDEX idx_reservation_flight ON seat_reservation (flight_id);
CREATE UNIQUE INDEX idx_reservation_booking ON seat_reservation (booking_id);
CREATE INDEX idx_reservation_status ON seat_reservation (status);
CREATE INDEX idx_reservation_expiry ON seat_reservation (expires_at);

-- Comments
COMMENT ON TABLE seat_reservation IS 'Tracks seat reservations linked to bookings in Booking Service';
COMMENT ON COLUMN seat_reservation.booking_id IS 'Foreign key to Booking Service booking.id';
COMMENT ON COLUMN seat_reservation.seat_count IS 'Number of seats reserved';
COMMENT ON COLUMN seat_reservation.status IS 'ACTIVE, RELEASED, EXPIRED';
COMMENT ON COLUMN seat_reservation.expires_at IS 'Optional expiration for temporary holds';

-- ============================================
-- SAMPLE DATA FOR TESTING
-- ============================================

-- Insert sample flights
INSERT INTO flight (
    flight_number, airline, origin, destination,
    departure_time, arrival_time, departure_date,
    total_seats, available_seats, price, status
) VALUES
    -- Flight 1: SU1234 SVO -> LED
    (
        'SU1234', 'Aeroflot', 'SVO', 'LED',
        '2026-04-01 10:00:00', '2026-04-01 11:30:00', '2026-04-01',
        180, 180, 5000.00, 'SCHEDULED'
    ),
    -- Flight 2: S7891 VKO -> KZN
    (
        'S7891', 'S7 Airlines', 'VKO', 'KZN',
        '2026-04-01 14:30:00', '2026-04-01 16:00:00', '2026-04-01',
        150, 150, 4500.00, 'SCHEDULED'
    ),
    -- Flight 3: UT456 DME -> AER
    (
        'UT456', 'UTair', 'DME', 'AER',
        '2026-04-02 08:00:00', '2026-04-02 10:30:00', '2026-04-02',
        200, 200, 6000.00, 'SCHEDULED'
    ),
    -- Flight 4: SU5678 SVO -> LED (another flight same route)
    (
        'SU5678', 'Aeroflot', 'SVO', 'LED',
        '2026-04-01 18:00:00', '2026-04-01 19:30:00', '2026-04-01',
        180, 180, 5500.00, 'SCHEDULED'
    ),
    -- Flight 5: S7999 LED -> SVO (return flight)
    (
        'S7999', 'S7 Airlines', 'LED', 'SVO',
        '2026-04-02 12:00:00', '2026-04-02 13:30:00', '2026-04-02',
        150, 150, 4800.00, 'SCHEDULED'
    );

-- ============================================
-- TRIGGER FOR UPDATED_AT
-- ============================================

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger for flight table
CREATE TRIGGER update_flight_updated_at
    BEFORE UPDATE ON flight
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- VERIFICATION QUERIES
-- ============================================

-- Verify flights were inserted
-- SELECT COUNT(*) as flight_count FROM flight;
-- SELECT flight_number, origin, destination, departure_time, available_seats FROM flight ORDER BY departure_time;

-- Verify indexes were created
-- SELECT tablename, indexname FROM pg_indexes WHERE tablename IN ('flight', 'seat_reservation') ORDER BY tablename, indexname;
