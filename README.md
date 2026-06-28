# FindRide – Ride Pooling System

FindRide is a Python + Flask ride pooling web app (Uber/Rapido style). Drivers post rides with map routes, passengers search with **route-based matching**, book seats, and fare is shared automatically.

## Tech Stack

- **Backend:** Python, Flask, SQLite
- **Frontend:** HTML, Bootstrap, Leaflet.js
- **Free Maps (no API key):**
  - [OpenStreetMap](https://www.openstreetmap.org/) tiles
  - [Nominatim](https://nominatim.org/) — geocoding
  - [OSRM](https://project-osrm.org/) — driving routes

## Features

### Driver
- Post rides with map-based pickup & destination
- Automatic route calculation and distance
- Seat management (total / available seats)
- View passenger bookings with their pickup/drop points
- See pending passenger ride requests
- View ride route on interactive map

### Passenger
- Search rides with **route corridor matching** (within 3 km of driver route)
- Exact match mode also available
- Book seats with real-time availability checks
- Post ride requests when no match is found
- View booking history and dynamic fare share

### Admin
- View users, rides, bookings, and ride requests
- Delete rides

## Route-Based Matching

When a passenger searches:
1. Pickup and destination are geocoded via Nominatim
2. Active driver rides with stored route polylines are checked
3. A ride matches if both passenger points fall within **3 km** of the driver route **and** pickup comes before destination along the route

This allows pooling even when pickup/drop are not identical to the driver's endpoints (e.g. passenger joins mid-route).

## Fare Sharing

```text
fare_per_seat = total_fare / total_booked_seats
passenger_fare_share = seats_booked × fare_per_seat
```

Fare recalculates for **all confirmed passengers** when a new booking is made.

## How to Run

```bash
cd findride
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python app.py
```

Open: http://127.0.0.1:5000

**Fresh database** (after schema changes):

```bash
del findride.db    # Windows
python app.py
```

## Sample Logins

Password for all: `123456`

| Role      | Email                  |
|-----------|------------------------|
| Admin     | admin@findride.com     |
| Driver    | driver@findride.com    |
| Passenger | passenger@findride.com |

## Project Structure

```text
findride/
├── app.py              # Flask routes & business logic
├── maps.py             # Geocoding, routing, route matching
├── database.py         # SQLite + migrations
├── schema.sql
├── templates/
├── static/css/
└── static/js/maps.js   # Leaflet map integration
```

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /api/geocode?q=...` | Geocode address (Nominatim proxy) |
| `GET /api/route?start_lat&start_lng&end_lat&end_lng` | Get driving route (OSRM) |

## Seat & Booking Rules

- Cannot book if no seats available
- Cannot book more seats than available
- Same passenger cannot book the same ride twice
- Available seats decrease on successful booking
