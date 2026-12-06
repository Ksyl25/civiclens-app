import os
from datetime import datetime, timezone
from functools import lru_cache
from itertools import islice

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError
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

    def create(
        self, incident_id: str, description: str, photo: bytes, location: dict[str, float],
        severity: str, map_visible: bool,
    ) -> None:
        self.photos.upload_blob(
            incident_id, photo, content_settings=ContentSettings(content_type="image/jpeg")
        )
        self.table.create_entity({
            "PartitionKey": "incidents",
            "RowKey": incident_id,
            "description": description,
            "analysis": "pending",
            "severity": severity,
            "map_visible": map_visible,
            "status": "nouveau",
            "created_at": datetime.now(timezone.utc).isoformat(),
            **location,
        })

    def read(self, incident_id: str) -> dict:
        return self.table.get_entity("incidents", incident_id)

    def update(self, incident_id: str, **fields: str | bool) -> None:
        self.table.update_entity(
            {"PartitionKey": "incidents", "RowKey": incident_id, **fields},
            mode=UpdateMode.MERGE,
        )

    def public_incidents(self, limit: int, active_only: bool = True) -> list:
        predicate = "PartitionKey eq 'incidents' and map_visible eq true"
        if active_only:
            predicate += " and (status eq 'nouveau' or status eq 'en_cours')"
        rows = self.table.query_entities(
            predicate,
            results_per_page=100,
        )
        return list(islice(rows, limit))

    def confirm(self, incident_id: str, browser_id: str) -> bool:
        try:
            self.table.create_entity({"PartitionKey": f"confirm-{incident_id}", "RowKey": browser_id})
        except ResourceExistsError:
            return False
        return True

    def confirmation_count(self, incident_id: str) -> int:
        return sum(1 for _ in islice(self.table.query_entities(
            "PartitionKey eq @partition",
            parameters={"partition": f"confirm-{incident_id}"},
            select=["RowKey"],
        ), 201))

    def list_page(self, after: str, page_size: int) -> list:
        entities = self.table.query_entities(
            "PartitionKey eq 'incidents' and RowKey gt @after",
            parameters={"after": after},
            results_per_page=page_size,
        )
        return list(next(entities.by_page(), []))

    def change_status(self, item, status: str, date_field: str) -> None:
        self.table.update_entity(
            {
                "PartitionKey": item["PartitionKey"],
                "RowKey": item["RowKey"],
                "status": status,
                date_field: datetime.now(timezone.utc).isoformat(),
            },
            mode=UpdateMode.MERGE,
            etag=item.metadata["etag"],
            match_condition=MatchConditions.IfNotModified,
        )


@lru_cache
def store() -> IncidentStore:
    return IncidentStore()


@lru_cache
def tracking_key() -> bytes:
    return vault_secret("civiclens-tracking-key")


@lru_cache
def operator_key() -> bytes:
    return vault_secret("civiclens-operator-key")


def vault_secret(name: str) -> bytes:
    client = SecretClient(vault_url=os.environ["KEY_VAULT_URL"], credential=credential())
    value = client.get_secret(name).value
    if not value or len(value) < 32:
        raise RuntimeError("Key Vault secrets must have at least 32 characters")
    return value.encode()
