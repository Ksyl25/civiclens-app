import unittest

from classification import Category, Suggestion, VisionTag, suggest_category


class ClassificationTests(unittest.TestCase):
    def test_description_handles_hyphens_and_accents(self):
        self.assertEqual(
            suggest_category("Un NID-DE-POULE sur la chaussée.", []),
            Suggestion(Category.ROAD, ("nid de poule",)),
        )

    def test_clear_vision_tag_supports_waste_suggestion(self):
        self.assertEqual(
            suggest_category("À côté du banc", [VisionTag("garbage", 0.94)]),
            Suggestion(Category.WASTE, ("garbage",)),
        )

    def test_generic_object_and_low_confidence_are_insufficient(self):
        self.assertIsNone(suggest_category("Rue principale", [VisionTag("street light", 0.99)]))
        self.assertIsNone(suggest_category("", [VisionTag("garbage", 0.3)]))

    def test_conflicting_signals_leave_the_choice_to_the_citizen(self):
        self.assertIsNone(
            suggest_category("Lampadaire en panne", [VisionTag("garbage", 0.95)])
        )
