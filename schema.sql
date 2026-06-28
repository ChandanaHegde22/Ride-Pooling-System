DROP TABLE IF EXISTS ride_requests;
DROP TABLE IF EXISTS bookings;
DROP TABLE IF EXISTS rides;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('driver', 'passenger', 'admin'))
);

CREATE TABLE rides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_id INTEGER NOT NULL,
    pickup_location TEXT NOT NULL,
    destination TEXT NOT NULL,
    pickup_lat REAL,
    pickup_lng REAL,
    dest_lat REAL,
    dest_lng REAL,
    route_polyline TEXT,
    distance_km REAL,
    ride_date TEXT NOT NULL,
    ride_time TEXT NOT NULL,
    vehicle_number TEXT NOT NULL,
    total_seats INTEGER NOT NULL,
    available_seats INTEGER NOT NULL,
    total_fare REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed', 'cancelled')),
    FOREIGN KEY (driver_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ride_id INTEGER NOT NULL,
    passenger_id INTEGER NOT NULL,
    pickup_location TEXT,
    destination TEXT,
    pickup_lat REAL,
    pickup_lng REAL,
    dest_lat REAL,
    dest_lng REAL,
    seats_booked INTEGER NOT NULL DEFAULT 1,
    fare_share REAL NOT NULL DEFAULT 0,
    booking_status TEXT NOT NULL DEFAULT 'confirmed' CHECK(booking_status IN ('confirmed', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ride_id) REFERENCES rides(id) ON DELETE CASCADE,
    FOREIGN KEY (passenger_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE(ride_id, passenger_id)
);

CREATE TABLE ride_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    passenger_id INTEGER NOT NULL,
    pickup_location TEXT NOT NULL,
    destination TEXT NOT NULL,
    pickup_lat REAL,
    pickup_lng REAL,
    dest_lat REAL,
    dest_lng REAL,
    preferred_date TEXT,
    seats_needed INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'matched', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (passenger_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Password for all sample users: 123456
INSERT INTO users (name, email, phone, password, role) VALUES
('Admin', 'admin@findride.com', '9999999999', '123456', 'admin'),
('Ravi Driver', 'driver@findride.com', '9876543210', '123456', 'driver'),
('Anu Passenger', 'passenger@findride.com', '9123456780', '123456', 'passenger');

INSERT INTO rides (
    driver_id, pickup_location, destination,
    pickup_lat, pickup_lng, dest_lat, dest_lng,
    route_polyline, distance_km,
    ride_date, ride_time, vehicle_number, total_seats, available_seats, total_fare, status
) VALUES
(
    2, 'Rajajinagar, Bangalore', 'Electronic City, Bangalore',
    13.0104, 77.5546, 12.8456, 77.6603,
    '[[13.0104,77.5546],[12.998,77.551],[12.9716,77.5946],[12.9352,77.6245],[12.8456,77.6603]]',
    18.5, '2026-07-01', '09:00', 'KA01AB1234', 4, 4, 800, 'active'
),
(
    2, 'Majestic, Bangalore', 'Whitefield, Bangalore',
    12.9767, 77.5713, 12.9698, 77.7500,
    '[[12.9767,77.5713],[12.9716,77.5946],[12.9698,77.620],[12.9698,77.7500]]',
    22.0, '2026-07-02', '10:30', 'KA02CD5678', 3, 3, 600, 'active'
);
