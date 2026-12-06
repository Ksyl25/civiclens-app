import json
import logging
import os
import time
from urllib.request import Request, urlopen

from azure.core.exceptions import AzureError

from classification import VisionTag, suggest_category
from data import credential, store

LOG = logging.getLogger("civiclens.worker")


def analyze(photo: bytes) -> list[VisionTag]:
    endpoint = os.environ["VISION_ENDPOINT"].rstrip("/")
    access = credential().get_token("https://cognitiveservices.azure.com/.default")
    request = Request(
        f"{endpoint}/computervision/imageanalysis:analyze?api-version=2024-02-01&features=tags",
        data=photo,
        headers={"Authorization": f"Bearer {access.token}", "Content-Type": "application/octet-stream"},
    )
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    return [VisionTag(tag["name"], tag["confidence"]) for tag in result["tagsResult"]["values"]]


def process(incident_id: str) -> None:
    incidents = store()
    item = incidents.read(incident_id)
    if item["analysis"] == "done":
        return
    photo = incidents.photos.download_blob(incident_id).readall()
    suggestion = suggest_category(item["description"], analyze(photo))
    fields = {"analysis": "done"}
    if suggestion:
        fields.update(suggestion=suggestion.category.value, evidence=", ".join(suggestion.evidence))
    incidents.update(incident_id, **fields)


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
