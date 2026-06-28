from functools import wraps
from pathlib import Path

from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import setup_database, get_db_connection
from maps import (
    decode_polyline,
    encode_polyline,
    geocode,
    get_route,
    route_matches,
)

app = Flask(__name__)
app.secret_key = "findride-change-this-secret-key"


@app.before_request
def before_request():
    setup_database()


def login_required(role=None):
    """Protect routes and optionally restrict by role."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login first.", "warning")
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You are not allowed to access that page.", "danger")
                return redirect(url_for("home"))
            return func(*args, **kwargs)

        return wrapper

    return decorator


def verify_password(stored_password, entered_password):
    """Verify hashed passwords. Plain-text fallback is only for old sample data."""
    try:
        return check_password_hash(stored_password, entered_password)
    except Exception:
        return stored_password == entered_password


def recalculate_fare_share(conn, ride_id):
    """Update fare share for all confirmed bookings of a ride."""
    ride = conn.execute("SELECT total_fare FROM rides WHERE id = ?", (ride_id,)).fetchone()
    total_booked_seats = conn.execute(
        """
        SELECT COALESCE(SUM(seats_booked), 0) AS total
        FROM bookings WHERE ride_id = ? AND booking_status = 'confirmed'
        """,
        (ride_id,),
    ).fetchone()["total"]

    if ride and total_booked_seats > 0:
        fare_per_seat = round(ride["total_fare"] / total_booked_seats, 2)
        conn.execute(
            """
            UPDATE bookings SET fare_share = seats_booked * ?
            WHERE ride_id = ? AND booking_status = 'confirmed'
            """,
            (fare_per_seat, ride_id),
        )


def resolve_locations(pickup, destination):
    """Geocode pickup and destination; return coords or None on failure."""
    pickup_geo = geocode(pickup)
    dest_geo = geocode(destination)
    if not pickup_geo or not dest_geo:
        return None
    route = get_route(pickup_geo["lat"], pickup_geo["lng"], dest_geo["lat"], dest_geo["lng"])
    return {
        "pickup_location": pickup_geo["display_name"],
        "destination": dest_geo["display_name"],
        "pickup_lat": pickup_geo["lat"],
        "pickup_lng": pickup_geo["lng"],
        "dest_lat": dest_geo["lat"],
        "dest_lng": dest_geo["lng"],
        "route_polyline": encode_polyline(route["polyline"]) if route else None,
        "distance_km": route["distance_km"] if route else None,
        "polyline": route["polyline"] if route else [],
    }


def find_matching_rides(conn, pickup_lat, pickup_lng, dest_lat, dest_lng, exact_only=False):
    """Find active rides matching passenger route (exact or corridor-based)."""
    rides = conn.execute(
        """
        SELECT r.*, u.name AS driver_name, u.phone AS driver_phone
        FROM rides r
        JOIN users u ON r.driver_id = u.id
        WHERE r.status = 'active' AND r.available_seats > 0
        ORDER BY r.ride_date, r.ride_time
        """
    ).fetchall()

    matched = []
    for ride in rides:
        polyline = decode_polyline(ride["route_polyline"])
        is_exact = (
            ride["pickup_lat"]
            and ride["dest_lat"]
            and abs(ride["pickup_lat"] - pickup_lat) < 0.05
            and abs(ride["dest_lat"] - dest_lat) < 0.05
        )

        if is_exact:
            matched.append({**dict(ride), "match_type": "exact", "match_info": {}})
            continue

        if exact_only or not polyline:
            continue

        ok, info = route_matches(polyline, pickup_lat, pickup_lng, dest_lat, dest_lng)
        if ok:
            matched.append({**dict(ride), "match_type": "route", "match_info": info})

    return matched


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        phone = request.form["phone"].strip()
        password = request.form["password"]
        role = request.form["role"]

        if role not in ["driver", "passenger"]:
            flash("Invalid role selected.", "danger")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO users (name, email, phone, password, role) VALUES (?, ?, ?, ?, ?)",
                (name, email, phone, hashed_password, role),
            )
            conn.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))
        except Exception:
            flash("Email already exists. Try another email.", "danger")
        finally:
            conn.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and verify_password(user["password"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            flash("Login successful.", "success")
            if user["role"] == "driver":
                return redirect(url_for("driver_dashboard"))
            if user["role"] == "passenger":
                return redirect(url_for("passenger_dashboard"))
            return redirect(url_for("admin_dashboard"))

        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("home"))


@app.route("/api/geocode")
def api_geocode():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"error": "Query required"}), 400
    try:
        result = geocode(query)
        if not result:
            return jsonify({"error": "Location not found"}), 404
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.route("/api/route")
def api_route():
    try:
        start_lat = float(request.args["start_lat"])
        start_lng = float(request.args["start_lng"])
        end_lat = float(request.args["end_lat"])
        end_lng = float(request.args["end_lng"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid coordinates"}), 400

    try:
        route = get_route(start_lat, start_lng, end_lat, end_lng)
        if not route:
            return jsonify({"error": "Route not found"}), 404
        return jsonify(route)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.route("/driver/dashboard")
@login_required("driver")
def driver_dashboard():
    conn = get_db_connection()
    pending_requests = conn.execute(
        """
        SELECT rr.*, u.name AS passenger_name, u.phone AS passenger_phone
        FROM ride_requests rr
        JOIN users u ON rr.passenger_id = u.id
        WHERE rr.status = 'pending'
        ORDER BY rr.created_at DESC
        LIMIT 10
        """
    ).fetchall()
    conn.close()
    return render_template("driver_dashboard.html", pending_requests=pending_requests)


@app.route("/driver/post-ride", methods=["GET", "POST"])
@login_required("driver")
def post_ride():
    if request.method == "POST":
        pickup = request.form["pickup_location"].strip()
        destination = request.form["destination"].strip()
        ride_date = request.form["ride_date"]
        ride_time = request.form["ride_time"]
        vehicle_number = request.form["vehicle_number"].strip().upper()
        total_seats = int(request.form["total_seats"])
        total_fare = float(request.form["total_fare"])

        pickup_lat = request.form.get("pickup_lat") or None
        pickup_lng = request.form.get("pickup_lng") or None
        dest_lat = request.form.get("dest_lat") or None
        dest_lng = request.form.get("dest_lng") or None

        if total_seats <= 0 or total_fare <= 0:
            flash("Seats and fare must be greater than zero.", "danger")
            return redirect(url_for("post_ride"))

        route_polyline = None
        distance_km = None

        if pickup_lat and pickup_lng and dest_lat and dest_lng:
            pickup_lat, pickup_lng = float(pickup_lat), float(pickup_lng)
            dest_lat, dest_lng = float(dest_lat), float(dest_lng)
            route = get_route(pickup_lat, pickup_lng, dest_lat, dest_lng)
            if route:
                route_polyline = encode_polyline(route["polyline"])
                distance_km = route["distance_km"]
        else:
            resolved = resolve_locations(pickup, destination)
            if resolved:
                pickup = resolved["pickup_location"]
                destination = resolved["destination"]
                pickup_lat = resolved["pickup_lat"]
                pickup_lng = resolved["pickup_lng"]
                dest_lat = resolved["dest_lat"]
                dest_lng = resolved["dest_lng"]
                route_polyline = resolved["route_polyline"]
                distance_km = resolved["distance_km"]
            else:
                flash("Could not locate addresses on map. Try more specific names.", "warning")

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO rides (
                driver_id, pickup_location, destination,
                pickup_lat, pickup_lng, dest_lat, dest_lng,
                route_polyline, distance_km,
                ride_date, ride_time, vehicle_number,
                total_seats, available_seats, total_fare, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
            """,
            (
                session["user_id"],
                pickup,
                destination,
                pickup_lat,
                pickup_lng,
                dest_lat,
                dest_lng,
                route_polyline,
                distance_km,
                ride_date,
                ride_time,
                vehicle_number,
                total_seats,
                total_seats,
                total_fare,
            ),
        )
        conn.commit()
        conn.close()
        flash("Ride posted successfully with route mapping.", "success")
        return redirect(url_for("my_rides"))

    return render_template("post_ride.html")


@app.route("/driver/my-rides")
@login_required("driver")
def my_rides():
    conn = get_db_connection()
    rides = conn.execute(
        "SELECT * FROM rides WHERE driver_id = ? ORDER BY ride_date, ride_time",
        (session["user_id"],),
    ).fetchall()
    bookings = conn.execute(
        """
        SELECT b.*, u.name AS passenger_name, u.phone AS passenger_phone,
               r.pickup_location, r.destination
        FROM bookings b
        JOIN users u ON b.passenger_id = u.id
        JOIN rides r ON b.ride_id = r.id
        WHERE r.driver_id = ?
        ORDER BY b.created_at DESC
        """,
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return render_template("my_rides.html", rides=rides, bookings=bookings)


@app.route("/driver/ride/<int:ride_id>")
@login_required("driver")
def view_ride(ride_id):
    conn = get_db_connection()
    ride = conn.execute(
        "SELECT * FROM rides WHERE id = ? AND driver_id = ?",
        (ride_id, session["user_id"]),
    ).fetchone()
    conn.close()
    if not ride:
        flash("Ride not found.", "danger")
        return redirect(url_for("my_rides"))
    polyline = decode_polyline(ride["route_polyline"])
    return render_template("ride_detail.html", ride=ride, polyline=polyline, back_url=url_for("my_rides"))


@app.route("/passenger/dashboard")
@login_required("passenger")
def passenger_dashboard():
    conn = get_db_connection()
    pending = conn.execute(
        "SELECT COUNT(*) AS cnt FROM ride_requests WHERE passenger_id = ? AND status = 'pending'",
        (session["user_id"],),
    ).fetchone()["cnt"]
    conn.close()
    return render_template("passenger_dashboard.html", pending_requests=pending)


@app.route("/passenger/search", methods=["GET", "POST"])
@login_required("passenger")
def search_rides():
    if request.method == "POST":
        pickup = request.form["pickup_location"].strip()
        destination = request.form["destination"].strip()
        match_mode = request.form.get("match_mode", "route")
        params = {
            "pickup": pickup,
            "destination": destination,
            "match_mode": match_mode,
            "pickup_lat": request.form.get("pickup_lat", ""),
            "pickup_lng": request.form.get("pickup_lng", ""),
            "dest_lat": request.form.get("dest_lat", ""),
            "dest_lng": request.form.get("dest_lng", ""),
        }
        return redirect(url_for("results", **params))
    return render_template("search_rides.html")


@app.route("/passenger/results")
@login_required("passenger")
def results():
    pickup = request.args.get("pickup", "").strip()
    destination = request.args.get("destination", "").strip()
    match_mode = request.args.get("match_mode", "route")

    pickup_lat = request.args.get("pickup_lat")
    pickup_lng = request.args.get("pickup_lng")
    dest_lat = request.args.get("dest_lat")
    dest_lng = request.args.get("dest_lng")

    search_polyline = []
    conn = get_db_connection()

    if pickup_lat and pickup_lng and dest_lat and dest_lng:
        pickup_lat, pickup_lng = float(pickup_lat), float(pickup_lng)
        dest_lat, dest_lng = float(dest_lat), float(dest_lng)
        route = get_route(pickup_lat, pickup_lng, dest_lat, dest_lng)
        if route:
            search_polyline = route["polyline"]
    else:
        resolved = resolve_locations(pickup, destination)
        if resolved:
            pickup = resolved["pickup_location"]
            destination = resolved["destination"]
            pickup_lat = resolved["pickup_lat"]
            pickup_lng = resolved["pickup_lng"]
            dest_lat = resolved["dest_lat"]
            dest_lng = resolved["dest_lng"]
            search_polyline = resolved["polyline"]
        else:
            conn.close()
            flash("Could not find locations on map. Try more specific addresses.", "danger")
            return redirect(url_for("search_rides"))

    exact_only = match_mode == "exact"
    rides = find_matching_rides(conn, pickup_lat, pickup_lng, dest_lat, dest_lng, exact_only=exact_only)
    conn.close()

    for ride in rides:
        ride["polyline"] = decode_polyline(ride.get("route_polyline"))

    return render_template(
        "results.html",
        rides=rides,
        pickup=pickup,
        destination=destination,
        match_mode=match_mode,
        search_polyline=search_polyline,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
    )


@app.route("/passenger/request-ride", methods=["GET", "POST"])
@login_required("passenger")
def request_ride():
    if request.method == "POST":
        pickup = request.form["pickup_location"].strip()
        destination = request.form["destination"].strip()
        preferred_date = request.form.get("preferred_date") or None
        seats_needed = int(request.form.get("seats_needed", 1))

        pickup_lat = request.form.get("pickup_lat")
        pickup_lng = request.form.get("pickup_lng")
        dest_lat = request.form.get("dest_lat")
        dest_lng = request.form.get("dest_lng")

        if pickup_lat and dest_lat:
            pickup_lat, pickup_lng = float(pickup_lat), float(pickup_lng)
            dest_lat, dest_lng = float(dest_lat), float(dest_lng)
        else:
            resolved = resolve_locations(pickup, destination)
            if not resolved:
                flash("Could not locate addresses. Please pick from map suggestions.", "danger")
                return redirect(url_for("request_ride"))
            pickup = resolved["pickup_location"]
            destination = resolved["destination"]
            pickup_lat = resolved["pickup_lat"]
            pickup_lng = resolved["pickup_lng"]
            dest_lat = resolved["dest_lat"]
            dest_lng = resolved["dest_lng"]

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO ride_requests (
                passenger_id, pickup_location, destination,
                pickup_lat, pickup_lng, dest_lat, dest_lng,
                preferred_date, seats_needed, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                session["user_id"],
                pickup,
                destination,
                pickup_lat,
                pickup_lng,
                dest_lat,
                dest_lng,
                preferred_date,
                seats_needed,
            ),
        )
        conn.commit()
        conn.close()
        flash("Ride request posted. Drivers on matching routes will see it.", "success")
        return redirect(url_for("my_requests"))

    return render_template("request_ride.html")


@app.route("/passenger/my-requests")
@login_required("passenger")
def my_requests():
    conn = get_db_connection()
    requests_list = conn.execute(
        "SELECT * FROM ride_requests WHERE passenger_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return render_template("my_requests.html", requests=requests_list)


@app.route("/passenger/cancel-request/<int:request_id>", methods=["POST"])
@login_required("passenger")
def cancel_request(request_id):
    conn = get_db_connection()
    conn.execute(
        "UPDATE ride_requests SET status = 'cancelled' WHERE id = ? AND passenger_id = ?",
        (request_id, session["user_id"]),
    )
    conn.commit()
    conn.close()
    flash("Ride request cancelled.", "info")
    return redirect(url_for("my_requests"))


@app.route("/passenger/book/<int:ride_id>", methods=["POST"])
@login_required("passenger")
def book_ride(ride_id):
    seats_booked = int(request.form.get("seats_booked", 1))
    pickup = request.form.get("pickup_location", "").strip()
    destination = request.form.get("destination", "").strip()
    pickup_lat = request.form.get("pickup_lat")
    pickup_lng = request.form.get("pickup_lng")
    dest_lat = request.form.get("dest_lat")
    dest_lng = request.form.get("dest_lng")

    conn = get_db_connection()
    ride = conn.execute("SELECT * FROM rides WHERE id = ? AND status = 'active'", (ride_id,)).fetchone()

    if not ride:
        flash("Ride not found or not active.", "danger")
        conn.close()
        return redirect(url_for("search_rides"))

    existing_booking = conn.execute(
        "SELECT * FROM bookings WHERE ride_id = ? AND passenger_id = ? AND booking_status = 'confirmed'",
        (ride_id, session["user_id"]),
    ).fetchone()

    if existing_booking:
        flash("You already booked this ride.", "warning")
    elif seats_booked <= 0:
        flash("Please book at least 1 seat.", "danger")
    elif ride["available_seats"] <= 0:
        flash("No seats available for this ride.", "danger")
    elif seats_booked > ride["available_seats"]:
        flash("You cannot book more seats than available.", "danger")
    else:
        plats = float(pickup_lat) if pickup_lat else ride["pickup_lat"]
        plngs = float(pickup_lng) if pickup_lng else ride["pickup_lng"]
        dlats = float(dest_lat) if dest_lat else ride["dest_lat"]
        dlngs = float(dest_lng) if dest_lng else ride["dest_lng"]

        conn.execute(
            """
            INSERT INTO bookings (
                ride_id, passenger_id, pickup_location, destination,
                pickup_lat, pickup_lng, dest_lat, dest_lng,
                seats_booked, fare_share, booking_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 'confirmed')
            """,
            (
                ride_id,
                session["user_id"],
                pickup or ride["pickup_location"],
                destination or ride["destination"],
                plats,
                plngs,
                dlats,
                dlngs,
                seats_booked,
            ),
        )
        conn.execute(
            "UPDATE rides SET available_seats = available_seats - ? WHERE id = ?",
            (seats_booked, ride_id),
        )
        recalculate_fare_share(conn, ride_id)
        conn.commit()
        flash("Ride booked successfully. Fare share updated for all passengers.", "success")

    conn.close()
    return redirect(url_for("my_bookings"))


@app.route("/passenger/my-bookings")
@login_required("passenger")
def my_bookings():
    conn = get_db_connection()
    bookings = conn.execute(
        """
        SELECT b.*,
               COALESCE(b.pickup_location, r.pickup_location) AS display_pickup,
               COALESCE(b.destination, r.destination) AS display_destination,
               r.ride_date, r.ride_time, r.vehicle_number, r.total_fare,
               r.available_seats, r.total_seats,
               u.name AS driver_name, u.phone AS driver_phone
        FROM bookings b
        JOIN rides r ON b.ride_id = r.id
        JOIN users u ON r.driver_id = u.id
        WHERE b.passenger_id = ?
        ORDER BY b.created_at DESC
        """,
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return render_template("my_bookings.html", bookings=bookings)


@app.route("/admin/dashboard")
@login_required("admin")
def admin_dashboard():
    conn = get_db_connection()
    users = conn.execute("SELECT id, name, email, phone, role FROM users ORDER BY id DESC").fetchall()
    rides = conn.execute(
        """
        SELECT r.*, u.name AS driver_name
        FROM rides r JOIN users u ON r.driver_id = u.id
        ORDER BY r.id DESC
        """
    ).fetchall()
    bookings = conn.execute(
        """
        SELECT b.*, p.name AS passenger_name, r.pickup_location, r.destination
        FROM bookings b
        JOIN users p ON b.passenger_id = p.id
        JOIN rides r ON b.ride_id = r.id
        ORDER BY b.id DESC
        """
    ).fetchall()
    requests_list = conn.execute(
        """
        SELECT rr.*, u.name AS passenger_name
        FROM ride_requests rr
        JOIN users u ON rr.passenger_id = u.id
        ORDER BY rr.id DESC
        """
    ).fetchall()
    conn.close()
    return render_template(
        "admin_dashboard.html",
        users=users,
        rides=rides,
        bookings=bookings,
        requests=requests_list,
    )


@app.route("/admin/delete-ride/<int:ride_id>", methods=["POST"])
@login_required("admin")
def delete_ride(ride_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM rides WHERE id = ?", (ride_id,))
    conn.commit()
    conn.close()
    flash("Ride deleted successfully.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    setup_database()
    app.run(debug=True)
