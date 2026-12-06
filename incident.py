import hmac
import io
import math
from enum import StrEnum
from uuid import UUID

from PIL import Image, ImageOps

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000


class InterventionStatus(StrEnum):
    NEW = "nouveau"
    IN_PROGRESS = "en_cours"
    RESOLVED = "resolu"


class Severity(StrEnum):
    UNKNOWN = "non_evaluee"
    LOW = "faible"
    MODERATE = "moderee"
    HIGH = "elevee"


NEXT_STATUS = {
    InterventionStatus.NEW: InterventionStatus.IN_PROGRESS,
    InterventionStatus.IN_PROGRESS: InterventionStatus.RESOLVED,
}


def parse_location(latitude: str, longitude: str) -> dict[str, float]:
    if not latitude and not longitude:
        return {}
    lat, lon = float(latitude), float(longitude)
    if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("La localisation est invalide.")
    return {"latitude": round(lat, 4), "longitude": round(lon, 4)}


def intervention_history(item: dict) -> list[dict[str, str]]:
    entries = [
        (InterventionStatus.NEW, "created_at"),
        (InterventionStatus.IN_PROGRESS, "started_at"),
        (InterventionStatus.RESOLVED, "resolved_at"),
    ]
    return [
        {"status": status, "at": item[field]}
        for status, field in entries if item.get(field)
    ]


def sanitize_photo(content: bytes) -> bytes:
    if not content or len(content) > MAX_PHOTO_BYTES:
        raise ValueError("La photo doit faire moins de 5 Mio.")
    try:
        with Image.open(io.BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("La photo dépasse 20 mégapixels.")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((1600, 1600))
            output = io.BytesIO()
            image.save(output, "JPEG", quality=85)
            return output.getvalue()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Choisis une photo JPEG, PNG ou WebP valide.") from error


def tracking_token(incident_id: str, key: bytes) -> str:
    signature = hmac.digest(key, incident_id.encode(), "sha256").hex()
    return f"{incident_id}.{signature}"


def verify_token(token: str, key: bytes) -> str:
    incident_id, _, signature = token.partition(".")
    if len(incident_id) != 32 or len(signature) != 64 or not signature.isascii():
        raise ValueError("Invalid tracking token")
    if UUID(hex=incident_id).hex != incident_id:
        raise ValueError("Invalid incident ID")
    if not hmac.compare_digest(token, tracking_token(incident_id, key)):
        raise ValueError("Invalid tracking signature")
    return incident_id
