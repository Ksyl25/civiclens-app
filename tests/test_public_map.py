import unittest

from public_map import can_show, demo_incidents, inside_mel, map_point, ASSETS


class PublicMapTests(unittest.TestCase):
    def test_projects_only_explicitly_public_active_points_in_mel(self):
        item = {
            "RowKey": "a" * 32, "latitude": 50.6312, "longitude": 3.0612,
            "status": "nouveau", "map_visible": True, "category": "legacy",
        }
        self.assertTrue(can_show(item))
        self.assertFalse(can_show({**item, "map_visible": False}))
        self.assertFalse(can_show({**item, "status": "resolu"}))
        self.assertFalse(can_show({**item, "latitude": 48.8566, "longitude": 2.3522}))
        point = map_point(item)
        self.assertEqual(point["latitude"], 50.631)
        self.assertNotIn("category", point)

    def test_demo_points_are_in_mel_and_have_credited_local_photos(self):
        for item in demo_incidents():
            with self.subTest(item=item["id"]):
                self.assertTrue(item["demo"])
                self.assertTrue(inside_mel(item["latitude"], item["longitude"]))
                self.assertTrue((ASSETS / item["image"].removeprefix("/assets/")).is_file())
                self.assertTrue(item["source"].startswith("https://commons.wikimedia.org/"))
