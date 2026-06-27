/* Leaflet + Nominatim helpers for FindRide */

const BANGALORE_CENTER = [12.9716, 77.5946];
const NOMINATIM_SEARCH = '/api/geocode?q=';

function initMap(containerId, center = BANGALORE_CENTER, zoom = 12) {
    const map = L.map(containerId).setView(center, zoom);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    return map;
}

function addMarker(map, lat, lng, label, color = 'blue') {
    const marker = L.marker([lat, lng]).addTo(map);
    if (label) marker.bindPopup(label);
    return marker;
}

function drawRoute(map, polyline, color = '#2563eb') {
    if (!polyline || polyline.length < 2) return null;
    return L.polyline(polyline, { color, weight: 5, opacity: 0.8 }).addTo(map);
}

function fitMapToPoints(map, points) {
    if (!points || points.length === 0) return;
    const bounds = L.latLngBounds(points.map(p => [p[0], p[1]]));
    map.fitBounds(bounds, { padding: [40, 40] });
}

async function geocodeAddress(query) {
    const res = await fetch(NOMINATIM_SEARCH + encodeURIComponent(query));
    if (!res.ok) throw new Error('Location not found');
    return res.json();
}

async function fetchRoute(startLat, startLng, endLat, endLng) {
    const url = `/api/route?start_lat=${startLat}&start_lng=${startLng}&end_lat=${endLat}&end_lng=${endLng}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Route not found');
    return res.json();
}

function setupLocationAutocomplete(inputEl, latField, lngField, onSelect) {
    let timer;
    let dropdown;

    inputEl.addEventListener('input', () => {
        clearTimeout(timer);
        timer = setTimeout(async () => {
            const q = inputEl.value.trim();
            if (q.length < 3) {
                removeDropdown();
                return;
            }
            try {
                const result = await geocodeAddress(q);
                showSuggestions([result]);
            } catch {
                removeDropdown();
            }
        }, 400);
    });

    function removeDropdown() {
        if (dropdown) {
            dropdown.remove();
            dropdown = null;
        }
    }

    function showSuggestions(items) {
        removeDropdown();
        dropdown = document.createElement('div');
        dropdown.className = 'location-suggestions';
        items.forEach(item => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'suggestion-item';
            btn.textContent = item.display_name;
            btn.addEventListener('click', () => {
                inputEl.value = item.display_name.split(',').slice(0, 2).join(', ');
                latField.value = item.lat;
                lngField.value = item.lng;
                removeDropdown();
                if (onSelect) onSelect(item);
            });
            dropdown.appendChild(btn);
        });
        inputEl.parentElement.appendChild(dropdown);
    }

    document.addEventListener('click', e => {
        if (!inputEl.parentElement.contains(e.target)) removeDropdown();
    });
}

function setupRouteMapForm(formId, mapId) {
    const form = document.getElementById(formId);
    if (!form) return;

    const pickupInput = form.querySelector('[name="pickup_location"]');
    const destInput = form.querySelector('[name="destination"]');
    const pickupLat = form.querySelector('[name="pickup_lat"]');
    const pickupLng = form.querySelector('[name="pickup_lng"]');
    const destLat = form.querySelector('[name="dest_lat"]');
    const destLng = form.querySelector('[name="dest_lng"]');

    const map = initMap(mapId);
    let routeLayer = null;
    let markers = [];

    function clearMap() {
        markers.forEach(m => map.removeLayer(m));
        markers = [];
        if (routeLayer) {
            map.removeLayer(routeLayer);
            routeLayer = null;
        }
    }

    async function updateRoute() {
        if (!pickupLat.value || !destLat.value) return;
        clearMap();
        const slat = parseFloat(pickupLat.value);
        const slng = parseFloat(pickupLng.value);
        const elat = parseFloat(destLat.value);
        const elng = parseFloat(destLng.value);

        markers.push(addMarker(map, slat, slng, 'P', 'green'));
        markers.push(addMarker(map, elat, elng, 'D', 'red'));

        try {
            const route = await fetchRoute(slat, slng, elat, elng);
            routeLayer = drawRoute(map, route.polyline);
            fitMapToPoints(map, route.polyline);
            const distEl = document.getElementById('route-distance');
            if (distEl) {
                distEl.textContent = `${route.distance_km} km · ~${route.duration_min} min`;
            }
        } catch {
            fitMapToPoints(map, [[slat, slng], [elat, elng]]);
        }
    }

    setupLocationAutocomplete(pickupInput, pickupLat, pickupLng, updateRoute);
    setupLocationAutocomplete(destInput, destLat, destLng, updateRoute);
}

function renderResultsMap(mapId, searchPolyline, rides, pickupLat, pickupLng, destLat, destLng) {
    const map = initMap(mapId);
    addMarker(map, pickupLat, pickupLng, 'You', 'green');
    addMarker(map, destLat, destLng, 'Drop', 'red');
    if (searchPolyline.length) drawRoute(map, searchPolyline, '#16a34a');

    const allPoints = [[pickupLat, pickupLng], [destLat, destLng], ...searchPolyline];
    rides.forEach((ride, i) => {
        if (ride.polyline && ride.polyline.length) {
            drawRoute(map, ride.polyline, i % 2 ? '#9333ea' : '#2563eb');
            allPoints.push(...ride.polyline);
        }
    });
    fitMapToPoints(map, allPoints);
}

function renderRideDetailMap(mapId, polyline, pickupLat, pickupLng, destLat, destLng) {
    const map = initMap(mapId);
    addMarker(map, pickupLat, pickupLng, 'P', 'green');
    addMarker(map, destLat, destLng, 'D', 'red');
    if (polyline.length) drawRoute(map, polyline);
    fitMapToPoints(map, polyline.length ? polyline : [[pickupLat, pickupLng], [destLat, destLng]]);
}
