"""
Data models for FindRide (SQLite + raw SQL).

Users: id, name, email, phone, password, role
Rides: id, driver_id, pickup/destination (text + lat/lng), route_polyline,
       distance_km, ride_date, ride_time, vehicle_number, seats, fare, status
Bookings: id, ride_id, passenger_id, pickup/destination coords, seats_booked,
          fare_share, booking_status, created_at
RideRequests: id, passenger_id, pickup/destination, coords, preferred_date,
              seats_needed, status, created_at
"""
