"""OpenStreetMap Nominatim, Overpass, and OSRM routing helpers with local caching and Haversine fallback."""

from __future__ import annotations

import math
import os
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.app.core import database as database_mod

USER_AGENT = "HealthVerseAI/1.0 (clinical-operations-platform)"


def _db():
    return database_mod.db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a))), 2)


def geocode_address(query: str, limit: int = 5) -> list[dict[str, Any]]:
    import re
    q = query.strip()
    if len(q) < 2:
        return []
    # If user entered raw coordinates like "19.1136, 72.8697", resolve via reverse_geocode directly
    coord_match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*", q)
    if coord_match:
        lat, lon = float(coord_match.group(1)), float(coord_match.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            rev = reverse_geocode(lat, lon)
            return [rev]
    cache_key = f"fwd:{q.lower()}:{limit}"
    cached = _db().geocode_cache.find_one({"_id": cache_key})
    if cached and cached.get("results"):
        return cached["results"]

    base = os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    results: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(
                f"{base}/search",
                params={"q": q, "format": "jsonv2", "addressdetails": 1, "limit": limit},
            )
            resp.raise_for_status()
            for item in resp.json():
                addr = item.get("address") or {}
                results.append({
                    "display_name": item.get("display_name", q),
                    "latitude": float(item["lat"]),
                    "longitude": float(item["lon"]),
                    "city": addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county") or "",
                    "state": addr.get("state") or "",
                    "pincode": addr.get("postcode") or "",
                    "country": addr.get("country") or "",
                    "source": "nominatim",
                })
    except Exception:
        # Offline / rate-limited fallback: search known approved hospitals/facilities locally
        regex = {"$regex": q, "$options": "i"}
        for h in _db().hospitals.find({"$or": [{"name": regex}, {"city": regex}, {"address": regex}]}).limit(limit):
            if h.get("latitude") is not None and h.get("longitude") is not None:
                results.append({
                    "display_name": f"{h.get('name')}, {h.get('city')}",
                    "latitude": float(h["latitude"]),
                    "longitude": float(h["longitude"]),
                    "city": h.get("city", ""),
                    "state": h.get("state", ""),
                    "pincode": h.get("pincode", ""),
                    "country": "",
                    "source": "local_fallback",
                })

    if results:
        _db().geocode_cache.update_one(
            {"_id": cache_key},
            {"$set": {"results": results, "updated_at": _now()}},
            upsert=True,
        )
    return results


def reverse_geocode(lat: float, lon: float) -> dict[str, Any]:
    cache_key = f"rev:{lat:.4f},{lon:.4f}"
    cached = _db().geocode_cache.find_one({"_id": cache_key})
    if cached and cached.get("result"):
        return cached["result"]

    base = os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    result: dict[str, Any] = {
        "display_name": f"{lat:.5f}, {lon:.5f}",
        "latitude": lat,
        "longitude": lon,
        "city": "",
        "state": "",
        "pincode": "",
        "source": "coordinates_fallback",
    }
    try:
        with httpx.Client(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(
                f"{base}/reverse",
                params={"lat": lat, "lon": lon, "format": "jsonv2", "addressdetails": 1},
            )
            resp.raise_for_status()
            data = resp.json()
            addr = data.get("address") or {}
            result = {
                "display_name": data.get("display_name", result["display_name"]),
                "latitude": float(data.get("lat", lat)),
                "longitude": float(data.get("lon", lon)),
                "city": addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county") or "",
                "state": addr.get("state") or "",
                "pincode": addr.get("postcode") or "",
                "source": "nominatim",
            }
    except Exception:
        pass

    _db().geocode_cache.update_one(
        {"_id": cache_key},
        {"$set": {"result": result, "updated_at": _now()}},
        upsert=True,
    )
    return result


def get_directions(start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> dict[str, Any]:
    base = os.getenv("OSRM_URL", "https://router.project-osrm.org").rstrip("/")
    try:
        with httpx.Client(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(
                f"{base}/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}",
                params={"overview": "simplified", "geometries": "geojson"},
            )
            resp.raise_for_status()
            data = resp.json()
            routes = data.get("routes") or []
            if routes:
                r = routes[0]
                return {
                    "distance_km": round(r["distance"] / 1000.0, 2),
                    "duration_min": round(r["duration"] / 60.0, 1),
                    "geometry": r.get("geometry"),
                    "source": "osrm",
                }
    except Exception:
        pass

    dist_km = haversine_km(start_lat, start_lon, end_lat, end_lon)
    return {
        "distance_km": dist_km,
        "duration_min": round(max(1.0, (dist_km / 35.0) * 60.0), 1),
        "geometry": {"type": "LineString", "coordinates": [[start_lon, start_lat], [end_lon, end_lat]]},
        "source": "haversine_estimate",
    }
