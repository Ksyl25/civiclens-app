import hmac
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from data import operator_key, store
from incident import InterventionStatus, NEXT_STATUS, intervention_history

router = APIRouter()


def require_operator(authorization: str = Header(default="")) -> None:
    prefix, _, token = authorization.partition(" ")
    if prefix != "Bearer" or len(token) != 44 or not token.isascii():
        raise HTTPException(401, "Code de gestion invalide.")
    if not hmac.compare_digest(token.encode(), operator_key()):
        raise HTTPException(401, "Code de gestion invalide.")


class StatusChoice(BaseModel):
    status: InterventionStatus


class MapVisibility(BaseModel):
    hidden: bool


@router.get("/gestion", include_in_schema=False)
def management_page() -> FileResponse:
    return FileResponse(
        Path(__file__).with_name("gestion.html"),
        headers={"Referrer-Policy": "strict-origin-when-cross-origin"},
    )


def summarize(item: dict) -> dict:
    return {
        "id": item["RowKey"],
        "description": item["description"],
        "status": item.get("status", InterventionStatus.NEW),
        "analysis": item["analysis"],
        "category": item.get("category"),
        "suggestion": item.get("suggestion"),
        "ai_description": item.get("ai_description", ""),
        "ai_description_fr": item.get("ai_description_fr", ""),
        "map_visible": item.get("map_visible", False),
        "map_hidden": item.get("map_hidden", False),
        "severity": item.get("severity", "non_evaluee"),
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "history": intervention_history(item),
    }


@router.put("/api/gestion/incidents/{incident_id}/visibility", dependencies=[Depends(require_operator)])
def set_visibility(incident_id: UUID, choice: MapVisibility) -> dict:
    incidents = store()
    try:
        incidents.update(
            incident_id.hex, map_hidden=choice.hidden,
            moderated_at=datetime.now(timezone.utc).isoformat(),
        )
        return summarize(incidents.read(incident_id.hex))
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error


@router.get("/api/gestion/incidents", dependencies=[Depends(require_operator)])
def list_incidents(after: UUID | None = None) -> dict:
    items = store().list_page(after.hex if after else "", 26)
    return {
        "incidents": [summarize(item) for item in items[:25]],
        "next": items[24]["RowKey"] if len(items) > 25 else None,
    }


@router.put("/api/gestion/incidents/{incident_id}/status", dependencies=[Depends(require_operator)])
def change_status(incident_id: UUID, choice: StatusChoice) -> dict:
    incidents = store()
    try:
        item = incidents.read(incident_id.hex)
        current = InterventionStatus(item.get("status", InterventionStatus.NEW))
        if current == choice.status:
            return summarize(item)
        if NEXT_STATUS.get(current) != choice.status:
            raise HTTPException(409, "Cette transition de statut est invalide.")
        date_field = "started_at" if choice.status == InterventionStatus.IN_PROGRESS else "resolved_at"
        incidents.change_status(item, choice.status.value, date_field)
        return summarize(incidents.read(incident_id.hex))
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error
    except ResourceModifiedError as error:
        raise HTTPException(409, "Le signalement a changé. Actualise la liste.") from error
