import json
import re
import secrets
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from fastapi import APIRouter, Cookie, HTTPException, Response

from data import store
from incident import intervention_history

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
    return inside_geometry(latitude, longitude, boundary())


def inside_geometry(latitude: float, longitude: float, geometry: dict) -> bool:
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    return any(
        inside_ring(longitude, latitude, polygon[0])
        and not any(inside_ring(longitude, latitude, hole) for hole in polygon[1:])
        for polygon in polygons
    )


@lru_cache
def communes() -> list:
    rows = json.loads((ASSETS / "communes.json").read_text(encoding="utf-8"))
    result = []
    for row in rows:
        geometry = row["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        coordinates = [point for polygon in polygons for point in polygon[0]]
        xs, ys = zip(*coordinates)
        result.append((row["name"], geometry, (min(xs), min(ys), max(xs), max(ys))))
    return result


def commune_at(latitude: float, longitude: float) -> str:
    for name, geometry, (west, south, east, north) in communes():
        if west <= longitude <= east and south <= latitude <= north:
            if inside_geometry(latitude, longitude, geometry):
                return name
    return "Commune non déterminée"


def is_published(item: dict) -> bool:
    lat, lon = item.get("latitude"), item.get("longitude")
    return (
        item.get("map_visible") is True
        and item.get("map_hidden") is not True
        and lat is not None
        and lon is not None
        and inside_mel(lat, lon)
    )


def can_show(item: dict) -> bool:
    return item.get("status", "nouveau") in ACTIVE and is_published(item)


@lru_cache
def demo_incidents() -> list[dict]:
    rows = json.loads((ASSETS / "demo" / "incidents.json").read_text(encoding="utf-8"))
    return [{**row, "commune": commune_at(row["latitude"], row["longitude"])} for row in rows]


def map_point(item: dict) -> dict:
    asset = next((row for row in demo_incidents() if row["id"] == item.get("demo_photo")), None)
    credits = {key: asset[key] for key in ("credit", "source", "license")} if asset else {}
    return {
        "id": item["RowKey"],
        "latitude": round(item["latitude"], 3),
        "longitude": round(item["longitude"], 3),
        "commune": commune_at(item["latitude"], item["longitude"]),
        "description": item.get("description", ""),
        "ai_description": item.get("ai_description", ""),
        "ai_description_fr": item.get("ai_description_fr", ""),
        "ai_tags": item.get("ai_tags", ""),
        "status": item["status"],
        "severity": item.get("severity", "non_evaluee"),
        "created_at": item.get("created_at"),
        "history": intervention_history(item),
        "image": f"/api/map/incidents/{item['RowKey']}/photo",
        "demo": bool(asset),
        **credits,
    }


@router.get("/api/map/incidents")
def public_incidents() -> dict:
    rows = store().public_incidents(MAX_PUBLIC_POINTS + 1)
    points = [map_point(row) for row in rows[:MAX_PUBLIC_POINTS] if can_show(row)]
    demos = [point for point in points if point["demo"]]
    return {
        "incidents": [point for point in points if not point["demo"]],
        "demo": demos or demo_incidents(),
        "truncated": len(rows) > MAX_PUBLIC_POINTS,
    }


@router.get("/api/map/statistics")
def public_statistics() -> dict:
    rows = store().public_incidents(MAX_PUBLIC_POINTS + 1, active_only=False)
    sample = [
        {
            "commune": commune_at(row["latitude"], row["longitude"]),
            "severity": row.get("severity", "non_evaluee"),
            "status": row.get("status", "nouveau"),
            "created_at": row.get("created_at"),
            "resolved_at": row.get("resolved_at"),
        }
        for row in rows[:MAX_PUBLIC_POINTS] if is_published(row) and not row.get("demo_photo")
    ]
    return {"sample": sample, "truncated": len(rows) > MAX_PUBLIC_POINTS}


def visible_incident(incident_id: UUID):
    incidents = store()
    try:
        item = incidents.read(incident_id.hex)
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement indisponible.") from error
    if not can_show(item):
        raise HTTPException(404, "Signalement indisponible.")
    return incidents


@router.get("/api/map/incidents/{incident_id}/confirmations")
def confirmations(incident_id: UUID) -> dict:
    incidents = visible_incident(incident_id)
    return {"count": incidents.confirmation_count(incident_id.hex)}


@router.post("/api/map/incidents/{incident_id}/confirmations")
def confirm_incident(incident_id: UUID, response: Response, civic_device: str = Cookie(default="")) -> dict:
    incidents = visible_incident(incident_id)
    if not re.fullmatch(r"[a-f0-9]{32}", civic_device):
        civic_device = secrets.token_hex(16)
        response.set_cookie("civic_device", civic_device, max_age=31536000, secure=True, httponly=True, samesite="strict")
    added = incidents.confirm(incident_id.hex, civic_device)
    return {"added": added, "count": incidents.confirmation_count(incident_id.hex)}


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
