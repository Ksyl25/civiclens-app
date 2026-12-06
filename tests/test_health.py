import unittest

from app import app, health


class HealthTests(unittest.TestCase):
    def test_registered_health_endpoint(self):
        route = next(route for route in app.routes if route.path == "/healthz")
        self.assertIn("GET", route.methods)
        self.assertEqual(health(), {"status": "ok"})
