"""Free maps integration using OpenStreetMap, Nominatim, and OSRM."""

import json
import math
import urllib.parse
import urllib.request

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
USER_AGENT = "FindRide/1.0 (ride-pooling-edu-project)"
MATCH_CORRIDOR_KM = 3.0
DEFAULT_CITY = "Bangalore, Karnataka, India"


def _fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode())


def geocode(address, city_hint=DEFAULT_CITY):
    """Convert address text to lat/lng using Nominatim."""
    query = address.strip()
    if city_hint and city_hint.lower() not in query.lower():
        query = f"{query}, {city_hint}"

    params = urllib.parse.urlencode(
        {"q": query, "format": "json", "limit": 1, "countrycodes": "in"}
    )
    url = f"{NOMINATIM_URL}?{params}"
    results = _fetch_json(url, {"User-Agent": USER_AGENT})
    if not results:
        return None
    return {
        "lat": float(results[0]["lat"]),
        "lng": float(results[0]["lon"]),
        "display_name": results[0]["display_name"],
    }


def get_route(start_lat, start_lng, end_lat, end_lng):
    """Fetch driving route from OSRM. Returns polyline coords and distance."""
    coords = f"{start_lng},{start_lat};{end_lng},{end_lat}"
    params = urllib.parse.urlencode({"overview": "full", "geometries": "geojson"})
    url = f"{OSRM_URL}/{coords}?{params}"
    data = _fetch_json(url, {"User-Agent": USER_AGENT})

    if data.get("code") != "Ok" or not data.get("routes"):
        return None

    route = data["routes"][0]
    geometry = route["geometry"]["coordinates"]
    polyline = [[pt[1], pt[0]] for pt in geometry]
    return {
        "polyline": polyline,
        "distance_km": round(route["distance"] / 1000, 2),
        "duration_min": round(route["duration"] / 60, 1),
    }


def haversine_km(lat1, lng1, lat2, lng2):
    """Distance between two points in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _point_to_segment_km(lat, lng, lat1, lng1, lat2, lng2):
    """Approximate shortest distance from point to line segment."""
    dx, dy = lat2 - lat1, lng2 - lng1
    if dx == 0 and dy == 0:
        return haversine_km(lat, lng, lat1, lng1), 0.0

    t = ((lat - lat1) * dx + (lng - lng1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_lat = lat1 + t * dx
    proj_lng = lng1 + t * dy
    return haversine_km(lat, lng, proj_lat, proj_lng), t


def closest_point_on_route(lat, lng, polyline):
    """Find closest distance to route and cumulative distance along route."""
    if not polyline or len(polyline) < 2:
        return None

    min_dist = float("inf")
    best_progress = 0.0
    traveled = 0.0

    for i in range(len(polyline) - 1):
        lat1, lng1 = polyline[i]
        lat2, lng2 = polyline[i + 1]
        seg_len = haversine_km(lat1, lng1, lat2, lng2)
        dist, t = _point_to_segment_km(lat, lng, lat1, lng1, lat2, lng2)
        progress = traveled + seg_len * t

        if dist < min_dist:
            min_dist = dist
            best_progress = progress
        traveled += seg_len

    return {"distance_km": min_dist, "progress_km": best_progress}


def route_matches(polyline, pickup_lat, pickup_lng, dest_lat, dest_lng, corridor_km=MATCH_CORRIDOR_KM):
    """
    Check if passenger pickup and drop fall along the driver route
    in the correct direction within the corridor tolerance.
    """
    if not polyline:
        return False, {}

    pickup = closest_point_on_route(pickup_lat, pickup_lng, polyline)
    dest = closest_point_on_route(dest_lat, dest_lng, polyline)

    if not pickup or not dest:
        return False, {}

    matched = (
        pickup["distance_km"] <= corridor_km
        and dest["distance_km"] <= corridor_km
        and pickup["progress_km"] < dest["progress_km"]
    )
    return matched, {
        "pickup_offset_km": round(pickup["distance_km"], 2),
        "dest_offset_km": round(dest["distance_km"], 2),
        "segment_km": round(dest["progress_km"] - pickup["progress_km"], 2),
    }


def encode_polyline(polyline):
    return json.dumps(polyline)


def decode_polyline(raw):
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
