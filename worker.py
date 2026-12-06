import json
import logging
import os
import time
from urllib.request import Request, urlopen

from azure.core.exceptions import AzureError

from data import credential, store

LOG = logging.getLogger("civiclens.worker")


def analyze(photo: bytes) -> tuple[str, str]:
    endpoint = os.environ["VISION_ENDPOINT"].rstrip("/")
    access = credential().get_token("https://cognitiveservices.azure.com/.default")
    request = Request(
        f"{endpoint}/computervision/imageanalysis:analyze?api-version=2024-02-01&features=caption,tags&gender-neutral-caption=true",
        data=photo,
        headers={"Authorization": f"Bearer {access.token}", "Content-Type": "application/octet-stream"},
    )
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    caption = result.get("captionResult", {}).get("text", "").strip()
    tags = [
        tag["name"] for tag in result.get("tagsResult", {}).get("values", [])
        if tag["confidence"] >= 0.65
    ]
    return caption, ", ".join(tags[:10])


def translate_caption(caption: str) -> str:
    endpoint = os.getenv("TRANSLATOR_ENDPOINT", "").rstrip("/")
    if not caption or not endpoint:
        return ""
    try:
        access = credential().get_token("https://cognitiveservices.azure.com/.default")
        request = Request(
            f"{endpoint}/translator/text/v3.0/translate?api-version=3.0&from=en&to=fr",
            data=json.dumps([{"Text": caption}]).encode(),
            headers={"Authorization": f"Bearer {access.token}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=10) as response:
            return json.load(response)[0]["translations"][0]["text"].strip()
    except (AzureError, OSError, ValueError, KeyError, IndexError) as error:
        LOG.warning("incident_translation_error type=%s", type(error).__name__)
        return ""


def process(incident_id: str) -> None:
    incidents = store()
    item = incidents.read(incident_id)
    if item["analysis"] == "done":
        return
    photo = incidents.photos.download_blob(incident_id).readall()
    description, tags = analyze(photo)
    incidents.update(
        incident_id, analysis="done", ai_description=description,
        ai_description_fr=translate_caption(description), ai_tags=tags,
    )


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    incidents = store()
    while True:
        try:
            message = incidents.queue.receive_message(visibility_timeout=60)
            if message is None:
                time.sleep(5)
                continue
            try:
                process(message.content)
                LOG.info("incident_analysis_done")
            except (AzureError, OSError, ValueError, KeyError) as error:
                LOG.warning("incident_analysis_error type=%s", type(error).__name__)
                if message.dequeue_count < 3:
                    continue
                incidents.update(message.content, analysis="unavailable")
            incidents.queue.delete_message(message)
        except AzureError as error:
            LOG.warning("incident_queue_error type=%s", type(error).__name__)
            time.sleep(15)


if __name__ == "__main__":
    run()
