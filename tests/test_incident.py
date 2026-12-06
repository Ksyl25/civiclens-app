import io
import unittest

from PIL import Image

from incident import sanitize_photo, tracking_token, verify_token


class IncidentTests(unittest.TestCase):
    def test_tracking_token_rejects_tampering(self):
        incident_id = "a" * 32
        token = tracking_token(incident_id, b"test-signing-key")
        self.assertEqual(verify_token(token, b"test-signing-key"), incident_id)
        with self.assertRaises(ValueError):
            verify_token("b" + token[1:], b"test-signing-key")

    def test_photo_is_transcoded_and_resized(self):
        buffer = io.BytesIO()
        Image.new("RGB", (2000, 1000), "blue").save(buffer, "PNG")
        result = Image.open(io.BytesIO(sanitize_photo(buffer.getvalue())))
        self.assertEqual(result.format, "JPEG")
        self.assertEqual(result.size, (1600, 800))

    def test_invalid_photo_is_rejected(self):
        with self.assertRaises(ValueError):
            sanitize_photo(b"this is not an image")
