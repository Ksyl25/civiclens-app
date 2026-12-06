from pathlib import Path
from uuid import uuid4

from azure.core.exceptions import AzureError, ResourceNotFoundError
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from classification import Category
from data import store, tracking_key
from incident import MAX_PHOTO_BYTES, intervention_history, parse_location, sanitize_photo, tracking_token, verify_token
from management import router as management_router

app = FastAPI(title="CivicLens")
app.include_router(management_router)


@app.middleware("http")
async def protect_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class CategoryChoice(BaseModel):
    category: Category


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"), headers={"Referrer-Policy": "no-referrer"})


@app.post("/api/incidents", status_code=201)
async def create_incident(request: Request) -> dict[str, str]:
    length = request.headers.get("content-length", "")
    if not length.isdecimal():
        raise HTTPException(411, "Taille de la requête manquante.")
    if int(length) > MAX_PHOTO_BYTES + 16_384:
        raise HTTPException(413, "La photo doit faire moins de 5 Mio.")
    async with request.form(max_files=1, max_fields=3) as form:
        description = str(form.get("description", "")).strip()
        upload = form.get("photo")
        if not 4 <= len(description) <= 500 or not isinstance(upload, UploadFile):
            raise HTTPException(422, "Ajoute une photo et une description de 4 à 500 caractères.")
        try:
            location = parse_location(str(form.get("latitude", "")), str(form.get("longitude", "")))
        except ValueError as error:
            raise HTTPException(422, "La localisation est invalide.") from error
        raw_photo = await upload.read(MAX_PHOTO_BYTES + 1)

    try:
        photo = await run_in_threadpool(sanitize_photo, raw_photo)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        token = await run_in_threadpool(save_incident, description, photo, location)
    except AzureError as error:
        raise HTTPException(503, "Enregistrement temporairement indisponible.") from error
    return {"tracking_token": token}


def save_incident(description: str, photo: bytes, location: dict[str, float]) -> str:
    incident_id = uuid4().hex
    token = tracking_token(incident_id, tracking_key())
    incidents = store()
    incidents.create(incident_id, description, photo, location)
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
        "suggestion": item.get("suggestion"),
        "evidence": item.get("evidence"),
        "category": item.get("category"),
        "status": item.get("status", "nouveau"),
        "history": intervention_history(item),
    }


@app.put("/api/incidents/current/category")
def choose_category(choice: CategoryChoice, authorization: str = Header(default="")) -> dict:
    try:
        store().update(authorized_incident(authorization), category=choice.category.value)
    except ResourceNotFoundError as error:
        raise HTTPException(404, "Signalement introuvable.") from error
    return {"category": choice.category.value}
