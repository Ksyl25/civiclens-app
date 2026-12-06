import unittest
from unittest.mock import patch
from uuid import UUID

from fastapi import HTTPException

from incident import InterventionStatus, parse_location
from management import StatusChoice, change_status, require_operator


class ManagementTests(unittest.TestCase):
    def test_operator_access_rejects_missing_or_incorrect_codes(self):
        with patch("management.operator_key", return_value=b"x" * 44):
            require_operator("Bearer " + "x" * 44)
            for header in ("", "Bearer " + "y" * 44):
                with self.assertRaises(HTTPException) as error:
                    require_operator(header)
                self.assertEqual(error.exception.status_code, 401)

    def test_status_progresses_with_a_timestamp(self):
        incident_id = UUID(hex="a" * 32)
        original = {"RowKey": incident_id.hex, "description": "Un nid-de-poule", "analysis": "done"}
        changed = {**original, "status": "en_cours", "started_at": "2026-12-06T12:00:00+00:00"}
        with patch("management.store") as store:
            store.return_value.read.side_effect = [original, changed]
            result = change_status(incident_id, StatusChoice(status=InterventionStatus.IN_PROGRESS))
            store.return_value.change_status.assert_called_once_with(original, "en_cours", "started_at")
            self.assertEqual(result["history"][0]["status"], InterventionStatus.IN_PROGRESS)

    def test_cannot_skip_intervention_step(self):
        with patch("management.store") as store:
            store.return_value.read.return_value = {"status": "nouveau"}
            with self.assertRaises(HTTPException) as error:
                change_status(UUID(hex="a" * 32), StatusChoice(status=InterventionStatus.RESOLVED))
            self.assertEqual(error.exception.status_code, 409)
            store.return_value.change_status.assert_not_called()

    def test_location_is_optional_and_bounded(self):
        self.assertEqual(parse_location("", ""), {})
        self.assertEqual(parse_location("50.631234", "3.061234"), {"latitude": 50.6312, "longitude": 3.0612})
        for latitude, longitude in (("NaN", "3"), ("91", "3"), ("50", "")):
            with self.assertRaises(ValueError):
                parse_location(latitude, longitude)
