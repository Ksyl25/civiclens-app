import json
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from fastapi import APIRouter, HTTPException, Response

from data import store

router = APIRouter()
ASSETS = Path(__file__).with_name("public")
ACTIVE = {"nouveau", "en_cours"}
MAX_PUBLIC_POINTS = 500


@lru_cache
def boundary() -> dict:
    return json.loads((ASSETS / "mel.geojson").read_text(encoding="utf-8"))["geometry"]


def inside_ring(longitude: float, latitude: float, ring: list) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > latitude) != (y2 > latitude):
            crossing = x1 + (x2 - x1) * (latitude - y1) / (y2 - y1)
            if longitude < crossing:
                inside = not inside
    return inside


def inside_mel(latitude: float, longitude: float) -> bool:
    geometry = boundary()
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    return any(
        inside_ring(longitude, latitude, polygon[0])
        and not any(inside_ring(longitude, latitude, hole) for hole in polygon[1:])
        for polygon in polygons
    )


def can_show(item: dict) -> bool:
    lat, lon = item.get("latitude"), item.get("longitude")
    return (
        item.get("map_visible") is True
        and item.get("status", "nouveau") in ACTIVE
        and lat is not None
        and lon is not None
        and inside_mel(lat, lon)
    )


@lru_cache
def demo_incidents() -> list[dict]:
    return json.loads((ASSETS / "demo" / "incidents.json").read_text(encoding="utf-8"))


def map_point(item: dict) -> dict:
    return {
        "id": item["RowKey"],
        "latitude": round(item["latitude"], 3),
        "longitude": round(item["longitude"], 3),
        "description": item.get("description", ""),
        "ai_description": item.get("ai_description", ""),
        "ai_tags": item.get("ai_tags", ""),
        "status": item["status"],
        "severity": item.get("severity", "non_evaluee"),
        "created_at": item.get("created_at"),
        "image": f"/api/map/incidents/{item['RowKey']}/photo",
        "demo": False,
    }


@router.get("/api/map/incidents")
def public_incidents() -> dict:
    rows = store().public_incidents(MAX_PUBLIC_POINTS + 1)
    points = [map_point(row) for row in rows[:MAX_PUBLIC_POINTS] if can_show(row)]
    return {"incidents": points, "demo": demo_incidents(), "truncated": len(rows) > MAX_PUBLIC_POINTS}


@router.get("/api/map/incidents/{incident_id}/photo")
def public_photo(incident_id: UUID) -> Response:
    incidents = store()
    try:
        item = incidents.read(incident_id.hex)
        if not can_show(item):
            raise HTTPException(404, "Photo indisponible.")
        data = incidents.photos.download_blob(incident_id.hex).readall()
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Photo indisponible.") from error
    return Response(data, media_type="image/jpeg")
