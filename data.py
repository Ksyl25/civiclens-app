import os
from functools import lru_cache

from azure.data.tables import TableClient, UpdateMode
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.storage.blob import ContainerClient, ContentSettings
from azure.storage.queue import QueueClient


@lru_cache
def credential() -> ManagedIdentityCredential:
    return ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"])


class IncidentStore:
    def __init__(self) -> None:
        account = os.environ["STORAGE_ACCOUNT"]
        identity = credential()
        self.photos = ContainerClient(
            f"https://{account}.blob.core.windows.net", "incident-photos", credential=identity
        )
        self.table = TableClient(
            f"https://{account}.table.core.windows.net", "Incidents", credential=identity
        )
        self.queue = QueueClient(
            f"https://{account}.queue.core.windows.net", "incident-analysis", credential=identity
        )

    def create(self, incident_id: str, description: str, photo: bytes) -> None:
        self.photos.upload_blob(
            incident_id, photo, content_settings=ContentSettings(content_type="image/jpeg")
        )
        self.table.create_entity({
            "PartitionKey": "incidents",
            "RowKey": incident_id,
            "description": description,
            "analysis": "pending",
        })

    def read(self, incident_id: str) -> dict:
        return self.table.get_entity("incidents", incident_id)

    def update(self, incident_id: str, **fields: str) -> None:
        self.table.update_entity(
            {"PartitionKey": "incidents", "RowKey": incident_id, **fields},
            mode=UpdateMode.MERGE,
        )


@lru_cache
def store() -> IncidentStore:
    return IncidentStore()


@lru_cache
def tracking_key() -> bytes:
    client = SecretClient(vault_url=os.environ["KEY_VAULT_URL"], credential=credential())
    value = client.get_secret("civiclens-tracking-key").value
    if not value or len(value) < 32:
        raise RuntimeError("The tracking key must have at least 32 characters")
    return value.encode()
