import json
import math
import threading
import time
import urllib.parse
import urllib.request

_OSM_CACHE: dict[tuple[float, float], tuple[float, list[dict]]] = {}
_OSM_LOCK = threading.Lock()
_OSM_TTL_SECONDS = 1800

CITY_COORDS = {
    "New Delhi": (28.6139, 77.2090),
    "Noida": (28.5355, 77.3910),
    "Gurugram": (28.4595, 77.0266),
    "Mumbai": (19.0760, 72.8777),
    "Bengaluru": (12.9716, 77.5946),
    "Pune": (18.5204, 73.8567),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Kolkata": (22.5726, 88.3639),
    "Lucknow": (26.8467, 80.9462),
    "Jaipur": (26.9124, 75.7873),
    "Ahmedabad": (23.0225, 72.5714),
    "Indore": (22.7196, 75.8577),
    "Bhopal": (23.2599, 77.4126),
    "Chandigarh": (30.7333, 76.7794),
}

CURATED_CENTERS = [
    # Delhi NCR
    {
        "id": "del-mrf-1",
        "name": "NDMC Dry Waste MRF & Recycling Hub",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Baba Kharak Singh Marg, Connaught Place, New Delhi",
        "lat": 28.6289,
        "lng": 77.2115,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass"],
        "hours": "07:00 AM - 08:00 PM",
        "decomposition_method": "Automated optical sorting, baling & authorized polymer/pulp recycling",
    },
    {
        "id": "del-comp-1",
        "name": "Okhla Biogas & Eco-Decomposition Facility",
        "type": "Composting & Decomposition Center",
        "address": "Okhla Industrial Area Phase II, New Delhi",
        "lat": 28.5366,
        "lng": 77.2725,
        "accepts": ["paper", "cardboard", "trash"],
        "hours": "06:30 AM - 07:30 PM",
        "decomposition_method": "Aerobic decomposition pits, pulp shredding & SWM 2026 residual treatment",
    },
    {
        "id": "del-glass-1",
        "name": "Karol Bagh Authorized Scrap & Glass Recovery Center",
        "type": "Authorized Kabadiwala / Recovery",
        "address": "Pusa Road, Karol Bagh, New Delhi",
        "lat": 28.6448,
        "lng": 77.1888,
        "accepts": ["glass", "metal", "cardboard", "paper", "plastic"],
        "hours": "08:00 AM - 08:30 PM",
        "decomposition_method": "Cullet glass crushing, metal smelting prep & dry stream aggregation",
    },
    {
        "id": "del-res-1",
        "name": "Bawana Sanitary & Residual Waste Transfer Station",
        "type": "Residual & Sanitary Disposal",
        "address": "Sector 5, Bawana Industrial Area, Delhi",
        "lat": 28.7764,
        "lng": 77.0510,
        "accepts": ["trash"],
        "hours": "24 Hours",
        "decomposition_method": "Engineered sanitary containment & waste-to-energy processing",
    },
    # Noida / Gurugram
    {
        "id": "noi-mrf-1",
        "name": "Noida Sector 54 Eco-Segregation & MRF Park",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Sector 54, Noida, Uttar Pradesh",
        "lat": 28.5897,
        "lng": 77.3672,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 07:00 PM",
        "decomposition_method": "Dual-stream MRF + municipal decomposition pit",
    },
    {
        "id": "ggn-mrf-1",
        "name": "Gurugram DLF Phase 3 Green Recovery Kiosk",
        "type": "MRF / Dry Recyclable Hub",
        "address": "DLF Phase 3, Sector 24, Gurugram",
        "lat": 28.4936,
        "lng": 77.0942,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass"],
        "hours": "08:00 AM - 08:00 PM",
        "decomposition_method": "Clean dry recyclable sorting & EPR collection partner",
    },
    # Mumbai
    {
        "id": "mum-mrf-1",
        "name": "BMC Dadar Dry Waste Sorting & MRF Center",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Senapati Bapat Marg, Dadar West, Mumbai",
        "lat": 19.0196,
        "lng": 72.8423,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass"],
        "hours": "07:00 AM - 08:00 PM",
        "decomposition_method": "High-density baling & coastal plastic recovery",
    },
    {
        "id": "mum-comp-1",
        "name": "Bandra Eco-Compost & Decomposition Yard",
        "type": "Composting & Decomposition Center",
        "address": "Bandra Kurla Complex Link Road, Mumbai",
        "lat": 19.0653,
        "lng": 72.8682,
        "accepts": ["paper", "cardboard", "trash"],
        "hours": "07:00 AM - 07:00 PM",
        "decomposition_method": "Biodegradable decomposition & segregated residual transfer",
    },
    # Bengaluru
    {
        "id": "blr-dwcc-1",
        "name": "BBMP Indiranagar Dry Waste Collection Center (DWCC)",
        "type": "MRF / Dry Recyclable Hub",
        "address": "100 Feet Road, Indiranagar, Bengaluru",
        "lat": 12.9784,
        "lng": 77.6408,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass"],
        "hours": "07:30 AM - 07:30 PM",
        "decomposition_method": "Ward-level DWCC segregation & authorized recycling",
    },
    {
        "id": "blr-comp-1",
        "name": "Koramangala Kasa Muktha Decomposition Hub",
        "type": "Composting & Decomposition Center",
        "address": "4th Block, Koramangala, Bengaluru",
        "lat": 12.9352,
        "lng": 77.6245,
        "accepts": ["paper", "cardboard", "trash"],
        "hours": "07:00 AM - 07:00 PM",
        "decomposition_method": "Organic decomposition pits & sanitary reject transfer",
    },
    # Pune
    {
        "id": "pun-swach-1",
        "name": "SWaCH Shivajinagar Material Recovery Center",
        "type": "MRF / Dry Recyclable Hub",
        "address": "JM Road, Shivajinagar, Pune",
        "lat": 18.5308,
        "lng": 73.8475,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:30 AM - 07:30 PM",
        "decomposition_method": "Cooperative waste-picker MRF & composting pit",
    },
    # Hyderabad
    {
        "id": "hyd-ghmc-1",
        "name": "GHMC Jubilee Hills Swachh Dry Resource Center",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Road No. 36, Jubilee Hills, Hyderabad",
        "lat": 17.4319,
        "lng": 78.4071,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 08:00 PM",
        "decomposition_method": "Dry waste granulation & compostable decomposition",
    },
    # Chennai
    {
        "id": "chn-gcc-1",
        "name": "GCC Adyar Resource Recovery & Decomposition Point",
        "type": "MRF / Dry Recyclable Hub",
        "address": "LB Road, Adyar, Chennai",
        "lat": 13.0067,
        "lng": 80.2565,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 07:30 PM",
        "decomposition_method": "Micro-composting & recyclable MRF sorting",
    },
    # Kolkata
    {
        "id": "kol-kmc-1",
        "name": "KMC Salt Lake Sector V Eco-Recovery Station",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Salt Lake Sector V, Kolkata",
        "lat": 22.5735,
        "lng": 88.4331,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:30 AM - 07:30 PM",
        "decomposition_method": "Segregated dry recycling & residual compactor station",
    },
    # Lucknow
    {
        "id": "lko-lmc-1",
        "name": "LMC Gomti Nagar Clean Segregation & MRF Hub",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Vibhuti Khand, Gomti Nagar, Lucknow",
        "lat": 26.8623,
        "lng": 81.0024,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 08:00 PM",
        "decomposition_method": "Municipal MRF & biodegradable decomposition center",
    },
    # Jaipur
    {
        "id": "jai-jmc-1",
        "name": "JMC Malviya Nagar Green Segregation Center",
        "type": "MRF / Dry Recyclable Hub",
        "address": "JLN Marg, Malviya Nagar, Jaipur",
        "lat": 26.8549,
        "lng": 75.8243,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 07:30 PM",
        "decomposition_method": "Dry recyclable recovery & municipal waste processing",
    },
    # Ahmedabad
    {
        "id": "amd-amc-1",
        "name": "AMC Navrangpura Dry Waste & Compost Hub",
        "type": "MRF / Dry Recyclable Hub",
        "address": "CG Road, Navrangpura, Ahmedabad",
        "lat": 23.0365,
        "lng": 72.5611,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 08:00 PM",
        "decomposition_method": "SWM 2026 MRF & organic decomposition facility",
    },
    # Indore (Cleanest city model)
    {
        "id": "ind-imc-1",
        "name": "IMC Vijay Nagar 6-Bin Zero-Waste Transfer Station",
        "type": "Composting & Decomposition Center",
        "address": "AB Road, Vijay Nagar, Indore",
        "lat": 22.7533,
        "lng": 75.8937,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "06:00 AM - 09:00 PM",
        "decomposition_method": "Indore-model 6-stream separation, bio-CNG & MRF recycling",
    },
    # Bhopal
    {
        "id": "bpl-bmc-1",
        "name": "BMC Arera Colony Swachh MRF & Compost Point",
        "type": "MRF / Dry Recyclable Hub",
        "address": "E-4 Arera Colony, Bhopal",
        "lat": 23.2156,
        "lng": 77.4305,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 07:30 PM",
        "decomposition_method": "Ward MRF & aerobic decomposition unit",
    },
    # Chandigarh
    {
        "id": "chd-mc-1",
        "name": "MCC Sector 17 Sehaj Safai Kendra & MRF",
        "type": "MRF / Dry Recyclable Hub",
        "address": "Sector 17C, Chandigarh",
        "lat": 30.7415,
        "lng": 76.7791,
        "accepts": ["plastic", "paper", "cardboard", "metal", "glass", "trash"],
        "hours": "07:00 AM - 07:30 PM",
        "decomposition_method": "Sehaj Safai Kendra segregated recovery & composting",
    },
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _offset_coords(lat: float, lng: float, north_km: float, east_km: float) -> tuple[float, float]:
    d_lat = north_km / 111.0
    cos_lat = max(0.2, math.cos(math.radians(lat)))
    d_lng = east_km / (111.0 * cos_lat)
    return round(lat + d_lat, 6), round(lng + d_lng, 6)


def _fetch_osm_centers(lat: float, lng: float) -> list[dict]:
    """Best-effort live OpenStreetMap Overpass query for nearby recycling/waste points."""
    cache_key = (round(lat, 2), round(lng, 2))
    now = time.monotonic()
    with _OSM_LOCK:
        cached = _OSM_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _OSM_TTL_SECONDS:
            return [dict(item) for item in cached[1]]

    query = (
        f"[out:json][timeout:2];"
        f"(node[amenity~'recycling|waste_disposal'](around:8000,{lat},{lng});"
        f"way[amenity~'recycling|waste_disposal'](around:8000,{lat},{lng}););"
        f"out center 5;"
    )
    url = "https://overpass-api.de/api/interpreter?data=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "EcoSmart-SWM2026/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        results = []
        for el in payload.get("elements", [])[:5]:
            tags = el.get("tags", {})
            c_lat = el.get("lat") or el.get("center", {}).get("lat")
            c_lng = el.get("lon") or el.get("center", {}).get("lon")
            if c_lat is None or c_lng is None:
                continue
            amenity = tags.get("amenity", "recycling")
            name = tags.get("name") or (
                "Municipal Recycling & Recovery Drop Point"
                if amenity == "recycling"
                else "Municipal Waste Disposal Station"
            )
            results.append(
                {
                    "id": f"osm-{el.get('id')}",
                    "name": name,
                    "type": "OpenStreetMap Verified Point" if amenity == "recycling" else "Waste Disposal Station",
                    "address": tags.get("addr:full")
                    or tags.get("addr:street")
                    or "Mapped Community Eco Point (OpenStreetMap)",
                    "lat": float(c_lat),
                    "lng": float(c_lng),
                    "accepts": ["plastic", "paper", "cardboard", "metal", "glass"]
                    if amenity == "recycling"
                    else ["trash", "plastic", "paper", "cardboard"],
                    "hours": tags.get("opening_hours", "07:00 AM - 08:00 PM"),
                    "decomposition_method": "Community segregated drop-off & municipal recovery",
                    "source": "openstreetmap",
                }
            )
        with _OSM_LOCK:
            _OSM_CACHE[cache_key] = (time.monotonic(), results)
        return results
    except Exception:
        with _OSM_LOCK:
            _OSM_CACHE[cache_key] = (time.monotonic(), [])
        return []


def _get_cached_osm_or_warm(lat: float, lng: float) -> list[dict]:
    """Return cached OSM points instantly without blocking; warm cache in background."""
    cache_key = (round(lat, 2), round(lng, 2))
    now = time.monotonic()
    with _OSM_LOCK:
        cached = _OSM_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _OSM_TTL_SECONDS:
            return [dict(item) for item in cached[1]]

    t = threading.Thread(target=_fetch_osm_centers, args=(lat, lng), daemon=True)
    t.start()
    return []


def _generate_ward_fallbacks(lat: float, lng: float, waste_type: str) -> list[dict]:
    """Generate realistic local SWM-2026 Municipal Ward drop points around any coordinates."""
    is_trash = waste_type == "trash"
    templates = [
        {
            "id": "ward-blue-1",
            "name": "Ward SWM-2026 Blue Bin & Dry MRF Kiosk",
            "type": "Municipal Ward Dry Recyclable Point" if not is_trash else "Municipal Ward Twin-Bin Point",
            "address": "Nearest Ward Collection Point (~0.7 km North-East)",
            "offset": (0.55, 0.45),
            "accepts": ["plastic", "paper", "cardboard", "metal", "glass"],
            "hours": "06:30 AM - 09:00 PM",
            "decomposition_method": "Ward-level Blue Bin dry sorting & authorized MRF pickup",
        },
        {
            "id": "ward-comp-2",
            "name": "Community Compost & Eco-Decomposition Pit",
            "type": "Composting & Decomposition Center",
            "address": "Community Park / Green Zone (~1.3 km South-East)",
            "offset": (-0.9, 0.95),
            "accepts": ["paper", "cardboard", "trash"],
            "hours": "07:00 AM - 07:30 PM",
            "decomposition_method": "Aerobic decomposition & biodegradable waste processing",
        },
        {
            "id": "ward-kabadi-3",
            "name": "Authorized Green Kabadiwala & Glass/Metal Hub",
            "type": "Authorized Kabadiwala / Recovery",
            "address": "Local Market Recovery Booth (~1.9 km West)",
            "offset": (0.25, -1.85),
            "accepts": ["metal", "glass", "cardboard", "paper", "plastic"],
            "hours": "08:30 AM - 08:00 PM",
            "decomposition_method": "Direct material buyback, crushing & factory recycling",
        },
        {
            "id": "ward-res-4",
            "name": "Sanitary & Residual Transfer Enclosure",
            "type": "Residual & Sanitary Disposal",
            "address": "Municipal Transfer Point (~2.4 km North-West)",
            "offset": (1.65, -1.75),
            "accepts": ["trash"],
            "hours": "24 Hours",
            "decomposition_method": "SWM 2026 sealed residual containment & treatment transfer",
        },
    ]

    generated = []
    for t in templates:
        c_lat, c_lng = _offset_coords(lat, lng, t["offset"][0], t["offset"][1])
        generated.append(
            {
                "id": t["id"],
                "name": t["name"],
                "type": t["type"],
                "address": t["address"],
                "lat": c_lat,
                "lng": c_lng,
                "accepts": t["accepts"],
                "hours": t["hours"],
                "decomposition_method": t["decomposition_method"],
                "source": "ward_model",
            }
        )
    return generated


def find_nearest_locations(
    lat: float,
    lng: float,
    waste_type: str = "plastic",
    limit: int = 5,
    use_osm: bool = True,
) -> dict:
    waste_clean = (waste_type or "plastic").strip().lower()
    candidates = []

    for c in CURATED_CENTERS:
        item = dict(c)
        item["source"] = "curated"
        candidates.append(item)

    if use_osm:
        candidates.extend(_get_cached_osm_or_warm(lat, lng))

    # Measure distances first to decide if local ward points are needed
    nearby_curated_count = sum(
        1
        for c in candidates
        if haversine_km(lat, lng, c["lat"], c["lng"]) <= 20.0
        and waste_clean in c["accepts"]
    )
    if nearby_curated_count < 2:
        candidates.extend(_generate_ward_fallbacks(lat, lng, waste_clean))

    enriched = []
    for c in candidates:
        dist = haversine_km(lat, lng, c["lat"], c["lng"])
        accepts_target = waste_clean in c["accepts"]
        travel_min = max(3, int(round((dist / 22.0) * 60)))
        enriched.append(
            {
                **c,
                "distance_km": round(dist, 2),
                "eta_minutes": travel_min,
                "matches_waste": accepts_target,
                "maps_url": f"https://www.google.com/maps/dir/?api=1&destination={c['lat']},{c['lng']}",
            }
        )

    # Sort primarily by whether it accepts the detected waste, then distance
    enriched.sort(key=lambda x: (0 if x["matches_waste"] else 1, x["distance_km"]))

    # Deduplicate very close coordinates/names
    seen = set()
    final_list = []
    for item in enriched:
        key = (item["name"], round(item["lat"], 3), round(item["lng"], 3))
        if key in seen:
            continue
        seen.add(key)
        final_list.append(item)
        if len(final_list) >= limit:
            break

    return {
        "user_location": {"lat": round(lat, 6), "lng": round(lng, 6)},
        "waste_type": waste_clean,
        "locations": final_list,
        "cities": [{"name": k, "lat": v[0], "lng": v[1]} for k, v in CITY_COORDS.items()],
    }
