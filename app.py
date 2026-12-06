from pathlib import Path
from uuid import uuid4

from azure.core.exceptions import AzureError, ResourceNotFoundError
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from classification import Category
from data import store, tracking_key
from incident import MAX_PHOTO_BYTES, Severity, intervention_history, parse_location, sanitize_photo, tracking_token, verify_token
from management import router as management_router
from public_map import ASSETS, inside_mel, router as map_router

app = FastAPI(title="CivicLens")
app.include_router(management_router)
app.include_router(map_router)
app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")


@app.middleware("http")
async def protect_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class CategoryChoice(BaseModel):
    category: Category


class IncidentEdit(BaseModel):
    description: str = Field(max_length=500)
    severity: Severity
    map_visible: bool


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"), headers={"Referrer-Policy": "strict-origin-when-cross-origin"})


@app.post("/api/incidents", status_code=201)
async def create_incident(request: Request) -> dict[str, str]:
    length = request.headers.get("content-length", "")
    if not length.isdecimal():
        raise HTTPException(411, "Taille de la requête manquante.")
    if int(length) > MAX_PHOTO_BYTES + 16_384:
        raise HTTPException(413, "La photo doit faire moins de 5 Mio.")
    async with request.form(max_files=1, max_fields=5) as form:
        description = str(form.get("description", "")).strip()
        upload = form.get("photo")
        if len(description) > 500 or not isinstance(upload, UploadFile):
            raise HTTPException(422, "Ajoute une photo. La note facultative est limitée à 500 caractères.")
        try:
            location = parse_location(str(form.get("latitude", "")), str(form.get("longitude", "")))
        except ValueError as error:
            raise HTTPException(422, "La localisation est invalide.") from error
        try:
            severity = Severity(str(form.get("severity", Severity.UNKNOWN)))
        except ValueError as error:
            raise HTTPException(422, "Niveau de gravité invalide.") from error
        map_visible = form.get("map_visible") == "true"
        check_public_location(map_visible, location)
        raw_photo = await upload.read(MAX_PHOTO_BYTES + 1)

    try:
        photo = await run_in_threadpool(sanitize_photo, raw_photo)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        token = await run_in_threadpool(save_incident, description, photo, location, severity, map_visible)
    except AzureError as error:
        raise HTTPException(503, "Enregistrement temporairement indisponible.") from error
    return {"tracking_token": token}


def check_public_location(map_visible: bool, location: dict) -> None:
    if map_visible:
        lat, lon = location.get("latitude"), location.get("longitude")
        if lat is None or lon is None or not inside_mel(lat, lon):
            raise HTTPException(422, "Pour publier sur la carte, indique une position dans la métropole lilloise.")


def save_incident(
    description: str, photo: bytes, location: dict[str, float], severity: Severity, map_visible: bool
) -> str:
    incident_id = uuid4().hex
    token = tracking_token(incident_id, tracking_key())
    incidents = store()
    incidents.create(incident_id, description, photo, location, severity.value, map_visible)
    try:
        incidents.queue.send_message(incident_id)
    except AzureError:
        incidents.update(incident_id, analysis="unavailable")
    return token


def authorized_incident(authorization: str) -> str:
    if not authorization.startswith("Bearer ") or len(authorization) != 104:
        raise HTTPException(401, "Lien de suivi invalide.")
    try:
        return verify_token(authorization[7:], tracking_key())
    except ValueError as error:
        raise HTTPException(401, "Lien de suivi invalide.") from error


@app.get("/api/incidents/current")
def read_incident(authorization: str = Header(default="")) -> dict:
    try:
        item = store().read(authorized_incident(authorization))
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error
    return {
        "description": item["description"],
        "analysis": item["analysis"],
        "ai_description": item.get("ai_description", ""),
        "ai_description_fr": item.get("ai_description_fr", ""),
        "ai_tags": item.get("ai_tags", ""),
        "severity": item.get("severity", Severity.UNKNOWN),
        "map_visible": item.get("map_visible", False),
        "map_hidden": item.get("map_hidden", False),
        "can_publish": item.get("latitude") is not None and item.get("longitude") is not None
        and inside_mel(item["latitude"], item["longitude"]),
        "created_at": item.get("created_at"),
        "suggestion": item.get("suggestion"),
        "evidence": item.get("evidence"),
        "category": item.get("category"),
        "status": item.get("status", "nouveau"),
        "history": intervention_history(item),
    }


@app.patch("/api/incidents/current")
def edit_incident(edit: IncidentEdit, authorization: str = Header(default="")) -> dict:
    incident_id = authorized_incident(authorization)
    incidents = store()
    try:
        check_public_location(edit.map_visible, incidents.read(incident_id))
        incidents.update(
            incident_id, description=edit.description.strip(),
            severity=edit.severity.value, map_visible=edit.map_visible,
        )
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error
    return {"saved": True}


@app.get("/api/incidents/current/photo")
def own_photo(authorization: str = Header(default="")) -> Response:
    incident_id = authorized_incident(authorization)
    try:
        data = store().photos.download_blob(incident_id).readall()
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Photo indisponible.") from error
    return Response(data, media_type="image/jpeg")


@app.put("/api/incidents/current/category")
def choose_category(choice: CategoryChoice, authorization: str = Header(default="")) -> dict:
    try:
        store().update(authorized_incident(authorization), category=choice.category.value)
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error
    return {"category": choice.category.value}
