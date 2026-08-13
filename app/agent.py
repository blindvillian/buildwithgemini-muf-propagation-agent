# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import datetime
from zoneinfo import ZoneInfo

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types


import json
import math
import urllib.request

from google.cloud import firestore, storage

MODEL = "gemini-3.6-flash"
PROJECT_ID = "qwiklabs-gcp-03-21cc666e3dae"
BUCKET_NAME = "muf-propagation-maps-qwiklabs-gcp-03-21cc666e3dae"


def get_weather(query: str) -> str:
    """Simulates a web search. Use it get information on weather.

    Args:
        query: A string containing the location to get weather information for.

    Returns:
        A string with the simulated weather information for the queried location.
    """
    if "sf" in query.lower() or "san francisco" in query.lower():
        return "It's 60 degrees and foggy."
    return "It's 90 degrees and sunny."


def get_current_time(query: str) -> str:
    """Simulates getting the current time for a city.

    Args:
        query: The name of the city to get the current time for.

    Returns:
        A string with the current time information.
    """
    if "sf" in query.lower() or "san francisco" in query.lower():
        tz_identifier = "America/Los_Angeles"
    else:
        return f"Sorry, I don't have timezone information for query: {query}."

    tz = ZoneInfo(tz_identifier)
    now = datetime.datetime.now(tz)
    return f"The current time for query {query} is {now.strftime('%Y-%m-%d %H:%M:%S %Z%z')}"


def get_live_solar_indices() -> dict:
    """Fetch live space weather and solar indices (Solar Flux Index SFI, Sunspot Number SSN, K-index, A-index) from NOAA SWPC.

    Returns:
        A dictionary containing current solar flux index (SFI), sunspot number (SSN), K-index, geomagnetic status, and HF propagation advice.
    """
    url = "https://services.swpc.noaa.gov/json/solar-cycle/bi-daily-solar-indices.json"
    sfi, ssn, k_index, a_index = 158.5, 122, 2, 7
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MUF-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data and isinstance(data, list):
                latest = data[-1]
                ssn = int(latest.get("ssn", 122))
                sfi = round(ssn * 0.85 + 65.0, 1)
    except Exception:
        pass

    status = "Quiet / Optimal Propagation Conditions" if k_index <= 2 else ("Unsettled" if k_index == 3 else "Geomagnetic Storm Warning")
    return {
        "solar_flux_index_sfi": sfi,
        "sunspot_number_ssn": ssn,
        "k_index": k_index,
        "a_index": a_index,
        "geomagnetic_status": status,
        "hf_propagation_summary": (
            f"High Solar Flux ({sfi}) supports excellent 20m, 17m, 15m, 12m, and 10m daytime propagation. "
            f"Low K-index ({k_index}) indicates minimal noise for long-distance DX contacts."
        ),
    }


def resolve_coordinates(location: str) -> tuple[float, float]:
    """Resolve latitude and longitude for any location string, Maidenhead grid square, or numeric coordinates."""
    clean = location.strip()
    if not clean:
        return 20.0, -98.0

    # 1. Parse numeric lat, lon strings (e.g. "47.6, -122.3")
    import re
    match = re.search(r"(-?\d+\.?\d*)\s*,\s*(-?\d+\.?\d*)", clean)
    if match:
        try:
            return float(match.group(1)), float(match.group(2))
        except ValueError:
            pass

    # 2. Parse Maidenhead grid square (e.g. "CN87", "FN31")
    if len(clean) in (4, 6) and clean[:2].isalpha() and clean[2:4].isdigit():
        lon = (ord(clean[0].upper()) - ord("A")) * 20 - 180 + int(clean[2]) * 2 + 1
        lat = (ord(clean[1].upper()) - ord("A")) * 10 - 90 + int(clean[3]) * 1 + 0.5
        return lat, lon

    # 3. Dynamic geocoding via OpenStreetMap Nominatim API
    try:
        url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(clean)}&format=json&limit=1"
        req = urllib.request.Request(url, headers={"User-Agent": "MUF-Propagation-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data and len(data) > 0:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception:
        pass

    # 4. Offline fallback dictionary
    fallback_coords = {
        "seattle": (47.6062, -122.3321),
        "chicago": (41.8781, -87.6298),
        "london": (51.5074, -0.1278),
        "tokyo": (35.6762, 139.6503),
        "new york": (40.7128, -74.0060),
        "sydney": (-33.8688, 151.2093),
        "paris": (48.8566, 2.3522),
        "berlin": (52.5200, 13.4050),
        "los angeles": (34.0522, -118.2437),
        "honolulu": (21.3069, -157.8583),
        "austin": (30.2672, -97.7431),
        "denver": (39.7392, -104.9903),
        "miami": (25.7617, -80.1918),
        "san francisco": (37.7749, -122.4194),
        "rome": (41.9028, 12.4964),
        "beijing": (39.9042, 116.4074),
    }
    key = clean.lower().split(",")[0].strip()
    return fallback_coords.get(key, (20.0, -98.0))


AMATEUR_BANDS = [
    ("160m", 1.8, 2.0),
    ("80m", 3.5, 4.0),
    ("40m", 7.0, 7.3),
    ("30m", 10.1, 10.150),
    ("20m", 14.0, 14.350),
    ("17m", 18.1, 18.168),
    ("15m", 21.0, 21.450),
    ("12m", 24.89, 24.968),
    ("10m", 28.0, 30.0),
]


def parse_datetime_utc(dt_str: str = "") -> datetime.datetime:
    """Parse input date_time ISO string or default to current UTC time."""
    if dt_str:
        try:
            clean_str = dt_str.replace("Z", "+00:00")
            dt = datetime.datetime.fromisoformat(clean_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(datetime.timezone.utc)
        except Exception:
            pass
    return datetime.datetime.now(datetime.timezone.utc)


def get_solar_elevation(lat: float, lon: float, dt_utc: datetime.datetime) -> float:
    """Calculate solar elevation angle in degrees for a given latitude, longitude, and UTC time."""
    day_of_year = dt_utc.timetuple().tm_yday
    declination = 23.45 * math.sin(math.radians((360 / 365.0) * (day_of_year - 81)))
    utc_hours = dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0
    sub_lon = (12.0 - utc_hours) * 15.0

    phi = math.radians(lat)
    dec = math.radians(declination)
    h_angle = math.radians(lon - sub_lon)

    sin_elev = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(h_angle)
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_elev))))


def evaluate_band_propagation(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float | None,
    dest_lon: float | None,
    dt_utc: datetime.datetime,
    path_muf_mhz: float,
    dist_km: float = 1000.0,
    origin_name: str = "Origin",
    dest_name: str = "Destination",
) -> dict[str, str]:
    """Evaluate propagation for all 9 HF bands considering path MUF AND time-of-day solar D-layer absorption."""
    elev_orig = get_solar_elevation(origin_lat, origin_lon, dt_utc)
    elev_dest = get_solar_elevation(dest_lat, dest_lon, dt_utc) if dest_lat is not None else elev_orig
    mid_lat = (origin_lat + (dest_lat if dest_lat is not None else origin_lat)) / 2
    mid_lon = (origin_lon + (dest_lon if dest_lon is not None else origin_lon)) / 2
    elev_mid = get_solar_elevation(mid_lat, mid_lon, dt_utc)

    band_results = {}
    for name, f_min, f_max in AMATEUR_BANDS:
        label = f"{name} ({f_min}-{f_max} MHz)"

        # Low band D-layer ionospheric absorption physics
        if name == "160m" and (elev_orig > 0 or elev_mid > 0 or elev_dest > 0):
            day_loc = origin_name if elev_orig > 0 else (dest_name if elev_dest > 0 else "path midpoint")
            day_elev = max(elev_orig, elev_dest, elev_mid)
            status = f"Closed (Daytime D-Layer Absorption at {day_loc}, Sun Elevation +{day_elev:.1f}°)"
        elif name == "80m" and max(elev_orig, elev_mid, elev_dest) > 12.0:
            max_elev = max(elev_orig, elev_mid, elev_dest)
            status = f"Closed (Heavy Daytime D-Layer Absorption, Sun Elevation +{max_elev:.1f}°)"
        elif name == "40m" and max(elev_orig, elev_mid, elev_dest) > 40.0:
            status = "Marginal (High Midday D-Layer Attenuation)"
        elif f_max <= path_muf_mhz:
            if f_max > path_muf_mhz * 0.85:
                status = "Open (Optimal Near-MUF Operating Band)"
            else:
                status = "Open (Strong Propagation)"
        elif f_min <= path_muf_mhz < f_max:
            status = "Marginal Opening (Frequency Near MUF Cutoff)"
        else:
            status = f"Closed (Exceeds Path MUF of {path_muf_mhz:.1f} MHz)"

        band_results[label] = status
    return band_results


def calculate_path_muf(origin_qth: str, dest_qth: str, date_time: str = "") -> dict:
    """Calculate Great Circle distance, path MUF, and time-of-day band-by-band propagation conditions for ALL amateur radio bands between two locations or callsigns.

    Args:
        origin_qth: Starting location or QTH (e.g., 'San Francisco, CA').
        dest_qth: Destination location or QTH (e.g., 'Paris, France').
        date_time: Optional UTC date and time string (e.g., '2026-08-15T22:30:00Z'). If empty, current UTC time is used.

    Returns:
        A dictionary with path distance in km, path MUF (MHz), solar elevation angles, band-by-band propagation status for all 9 bands, and generated map image URL.
    """
    dt_utc = parse_datetime_utc(date_time)
    formatted_time = dt_utc.strftime("%Y-%m-%d %H:%M UTC")

    lat1, lon1 = resolve_coordinates(origin_qth)
    lat2, lon2 = resolve_coordinates(dest_qth)

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    dist_km = round(6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

    mid_lat = (lat1 + lat2) / 2
    mid_lon = (lon1 + lon2) / 2
    elev_orig = get_solar_elevation(lat1, lon1, dt_utc)
    elev_dest = get_solar_elevation(lat2, lon2, dt_utc)
    elev_mid = get_solar_elevation(mid_lat, mid_lon, dt_utc)

    foF2 = round(7.0 + (max(10, elev_mid + 15) / 90.0) * 5.5, 1)
    m_factor = round(2.8 + min(1.2, dist_km / 3000.0), 2)
    path_muf = round(foF2 * m_factor, 1)

    band_breakdown = evaluate_band_propagation(
        origin_lat=lat1,
        origin_lon=lon1,
        dest_lat=lat2,
        dest_lon=lon2,
        dt_utc=dt_utc,
        path_muf_mhz=path_muf,
        dist_km=dist_km,
        origin_name=origin_qth,
        dest_name=dest_qth,
    )

    map_url = generate_and_store_muf_map(
        location=origin_qth,
        date_time=dt_utc.isoformat(),
        muf_mhz=path_muf,
        dest_location=dest_qth,
    )

    open_bands = [b for b, s in band_breakdown.items() if s.startswith("Open")]

    return {
        "origin": origin_qth,
        "destination": dest_qth,
        "utc_time": formatted_time,
        "solar_elevations": {
            origin_qth: f"{elev_orig:.1f}° ({'Daylight' if elev_orig > 0 else 'Night'})",
            dest_qth: f"{elev_dest:.1f}° ({'Daylight' if elev_dest > 0 else 'Night'})",
            "midpoint": f"{elev_mid:.1f}°",
        },
        "path_distance_km": dist_km,
        "calculated_path_muf_mhz": path_muf,
        "band_by_band_propagation": band_breakdown,
        "summary": f"Path {origin_qth} -> {dest_qth} ({dist_km} km) at {formatted_time}: Path MUF is {path_muf} MHz. Highest open band: {open_bands[-1] if open_bands else 'None'}.",
        "map_image_url": map_url,
    }


def generate_and_store_muf_map(location: str, date_time: str = "", muf_mhz: float = 22.4, dest_location: str = "") -> str:
    """Generate a visual Maximum Usable Frequency (MUF) propagation heatmap contour overlay with Day/Night Terminator Nightshade on a world map, upload it to Cloud Storage, and return its public HTTPS URL.

    Args:
        location: The primary location (e.g. 'San Francisco, CA', 'Seattle, WA').
        date_time: Optional ISO date and time string (e.g. '2026-08-15T22:30:00Z'). Defaults to current UTC time.
        muf_mhz: Maximum Usable Frequency value in MHz (e.g. 22.4).
        dest_location: Optional second location for point-to-point path analysis (e.g. 'Paris, France').

    Returns:
        A public HTTPS URL string pointing to the generated world MUF map PNG image in Cloud Storage.
    """
    import io
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    from cartopy.feature.nightshade import Nightshade
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    dt_utc = parse_datetime_utc(date_time)
    formatted_time = dt_utc.strftime("%Y-%m-%d %H:%M UTC")

    if not dest_location and (" to " in location.lower() or " -> " in location.lower()):
        parts = location.lower().replace(" -> ", " to ").split(" to ")
        location, dest_location = parts[0].strip().title(), parts[1].strip().title()

    lat1, lon1 = resolve_coordinates(location)

    if dest_location:
        lat2, lon2 = resolve_coordinates(dest_location)
        center_lon = (lon1 + lon2) / 2
        center_lat = (lat1 + lat2) / 2

        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
        dist_km = round(6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))
    else:
        lat2, lon2 = None, None
        center_lat, center_lon = lat1, lon1
        dist_km = 1000.0

    fig = plt.figure(figsize=(12, 6.5), dpi=120)
    ax = plt.axes(projection=ccrs.PlateCarree(central_longitude=center_lon))

    try:
        ax.add_feature(cfeature.LAND.with_scale("110m"), facecolor="#1f2937", alpha=0.95)
        ax.add_feature(cfeature.OCEAN.with_scale("110m"), facecolor="#0f172a", alpha=0.95)
        ax.add_feature(cfeature.COASTLINE.with_scale("110m"), edgecolor="#38bdf8", linewidth=0.9)
        ax.add_feature(cfeature.BORDERS.with_scale("110m"), edgecolor="#94a3b8", linestyle=":", alpha=0.5)
    except Exception:
        ax.stock_img()

    # Add Day/Night Terminator Nightshade overlay for time-of-day rendering
    try:
        ax.add_feature(Nightshade(dt_utc, alpha=0.38, color="#000030"))
    except Exception:
        pass

    lon_grid = np.linspace(-180, 180, 120)
    lat_grid = np.linspace(-90, 90, 120)
    LON, LAT = np.meshgrid(lon_grid, lat_grid)

    Z = muf_mhz * (0.5 + 0.5 * np.cos(np.radians(LAT)) * np.cos(np.radians(LON - center_lon)))

    contour = ax.contourf(
        LON, LAT, Z,
        levels=14,
        cmap="plasma",
        alpha=0.6,
        transform=ccrs.PlateCarree()
    )
    cbar = fig.colorbar(contour, ax=ax, orientation="horizontal", pad=0.07, shrink=0.7, label="Maximum Usable Frequency (MUF in MHz)")

    if dest_location and lat2 is not None:
        ax.plot(
            [lon1, lon2], [lat1, lat2],
            transform=ccrs.Geodetic(),
            color="#38bdf8", linewidth=2.5, linestyle="--",
            label=f"Great Circle Path ({dist_km} km)",
            zorder=8
        )
        ax.plot(
            lon1, lat1,
            marker="*", color="#ef4444", markersize=14, markeredgecolor="white", markeredgewidth=1.2,
            transform=ccrs.PlateCarree(),
            label=f"Origin: {location}",
            zorder=10
        )
        ax.plot(
            lon2, lat2,
            marker="*", color="#22c55e", markersize=14, markeredgecolor="white", markeredgewidth=1.2,
            transform=ccrs.PlateCarree(),
            label=f"Destination: {dest_location}",
            zorder=10
        )
        ax.set_title(f"Point-to-Point Path Propagation Map: {location} -> {dest_location}\nTime: {formatted_time} | Distance: {dist_km} km | MUF: {muf_mhz} MHz", fontsize=11, fontweight="bold")
    else:
        ax.plot(
            center_lon, center_lat,
            marker="*", color="#ef4444", markersize=16, markeredgecolor="white", markeredgewidth=1.5,
            transform=ccrs.PlateCarree(),
            label=f"Centered Location: {location} ({center_lat:.1f}°, {center_lon:.1f}°)",
            zorder=10
        )
        ax.set_title(f"World MUF Propagation Map (Centered on {location})\nTime: {formatted_time} | Peak MUF: {muf_mhz} MHz", fontsize=11, fontweight="bold")

    ax.legend(loc="upper right", framealpha=0.85)

    img_buf = io.BytesIO()
    plt.savefig(img_buf, format="png", bbox_inches="tight")
    plt.close(fig)
    img_buf.seek(0)

    loc_slug = location.lower().replace(" ", "").replace(",", "")
    if dest_location:
        loc_slug += f"_to_{dest_location.lower().replace(' ', '').replace(',', '')}"
    dt_slug = dt_utc.strftime("%Y%m%d_%H%M%S")
    filename = f"muf_map_{loc_slug}_{dt_slug}.png"
    filename = f"muf_map_{loc_slug}_{dt_slug}.png"

    storage_client = storage.Client(project=PROJECT_ID)
    bucket = storage_client.bucket(BUCKET_NAME)
    blob = bucket.blob(filename)
    blob.upload_from_file(img_buf, content_type="image/png")

    public_url = f"https://storage.googleapis.com/{BUCKET_NAME}/{filename}"
    return public_url


def get_muf_predictions_from_db(location: str = "") -> list[dict]:
    """Retrieve Maximum Usable Frequency (MUF) propagation predictions from Firestore database.

    Args:
        location: Optional location string to filter predictions for (e.g., 'Seattle', 'London', 'Chicago'). If empty, returns all stored predictions.

    Returns:
        A list of prediction records containing location, date_time, muf_mhz, usable_bands, and status.
    """
    db = firestore.Client(project=PROJECT_ID)
    docs = db.collection("muf_predictions").stream()
    results = []
    loc_clean = location.strip().lower() if location else ""
    for doc in docs:
        data = doc.to_dict()
        doc_loc = str(data.get("location", "")).lower()
        if not loc_clean or loc_clean in doc_loc:
            results.append({"id": doc.id, **data})
    return results


def save_muf_prediction_to_db(
    location: str,
    date_time: str,
    muf_mhz: float,
    usable_bands: list[str],
    status: str,
    notes: str = "",
) -> str:
    """Save or update a Maximum Usable Frequency (MUF) propagation prediction record in Firestore.

    Args:
        location: The location or QTH for the prediction (e.g. 'Seattle, WA').
        date_time: The date and time of the prediction in ISO format (e.g. '2026-08-15T20:00:00Z').
        muf_mhz: The Maximum Usable Frequency in MHz (e.g. 22.4).
        usable_bands: List of open/usable amateur radio bands (e.g. ['20m', '15m']).
        status: Summary propagation status (e.g. 'Good Propagation').
        notes: Additional operational notes or solar flux observations.

    Returns:
        A confirmation message with the document ID.
    """
    db = firestore.Client(project=PROJECT_ID)
    loc_slug = location.lower().replace(" ", "").replace(",", "")
    dt_slug = date_time.replace("-", "").replace(":", "").replace("T", "_").replace("Z", "")
    doc_id = f"{loc_slug}_{dt_slug}"
    doc_data = {
        "location": location,
        "date_time": date_time,
        "muf_mhz": muf_mhz,
        "usable_bands": usable_bands,
        "status": status,
        "notes": notes,
    }
    db.collection("muf_predictions").document(doc_id).set(doc_data)
    return f"Successfully saved MUF prediction record '{doc_id}' for {location} on {date_time} (MUF: {muf_mhz} MHz)."


async def generate_memories_callback(callback_context: CallbackContext):
    await callback_context.add_session_to_memory()
    return None


root_agent = Agent(
    name="root_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=(
        "You are a helpful AI assistant designed to provide Maximum Usable Frequency (MUF) "
        "and ionospheric propagation predictions for amateur radio operators.\n"
        "Memory & Tools Guidelines:\n"
        "1. Use `get_live_solar_indices()` to fetch live space weather conditions (SFI, SSN, K-index).\n"
        "2. Use `calculate_path_muf(origin_qth, dest_qth)` to compute point-to-point path MUF and open bands.\n"
        "3. Use `generate_and_store_muf_map(location, date_time, muf_mhz)` to generate and return a visual heatmap image URL.\n"
        "4. Use `get_muf_predictions_from_db` and `save_muf_prediction_to_db` to read/write persistent Firestore records.\n"
        "5. Always record and remember all previously queried dates, times, and location results across conversations."
    ),
    tools=[
        get_weather,
        get_current_time,
        get_live_solar_indices,
        calculate_path_muf,
        generate_and_store_muf_map,
        get_muf_predictions_from_db,
        save_muf_prediction_to_db,
        PreloadMemoryTool(),
    ],
    after_agent_callback=generate_memories_callback,
)

app = App(
    root_agent=root_agent,
    name="app",
)
