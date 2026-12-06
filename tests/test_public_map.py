import unittest

from public_map import can_show, commune_at, demo_incidents, inside_mel, is_published, map_point, ASSETS


class PublicMapTests(unittest.TestCase):
    def test_projects_only_explicitly_public_active_points_in_mel(self):
        item = {
            "RowKey": "a" * 32, "latitude": 50.6312, "longitude": 3.0612,
            "status": "nouveau", "map_visible": True, "category": "legacy",
        }
        self.assertTrue(can_show(item))
        self.assertFalse(can_show({**item, "map_visible": False}))
        self.assertFalse(can_show({**item, "status": "resolu"}))
        self.assertTrue(is_published({**item, "status": "resolu"}))
        self.assertFalse(can_show({**item, "map_hidden": True}))
        self.assertFalse(can_show({**item, "latitude": 48.8566, "longitude": 2.3522}))
        point = map_point(item)
        self.assertEqual(point["latitude"], 50.631)
        self.assertEqual(point["commune"], "Lille")
        self.assertNotIn("category", point)

    def test_demo_points_are_in_mel_and_have_credited_local_photos(self):
        for item in demo_incidents():
            with self.subTest(item=item["id"]):
                self.assertTrue(item["demo"])
                self.assertTrue(inside_mel(item["latitude"], item["longitude"]))
                self.assertTrue((ASSETS / item["image"].removeprefix("/assets/")).is_file())
                self.assertTrue(item["source"].startswith("https://commons.wikimedia.org/"))

    def test_communes_use_administrative_contours(self):
        self.assertEqual(commune_at(50.691, 3.174), "Roubaix")

    def test_submitted_demo_preserves_its_photo_credit(self):
        point = map_point({
            "RowKey": "b" * 32, "latitude": 50.6312, "longitude": 3.0612,
            "status": "nouveau", "demo_photo": "demo-chaussee",
        })
        self.assertTrue(point["demo"])
        self.assertIn("Frankie Fouganthin", point["credit"])
        self.assertTrue(point["image"].endswith("/photo"))
