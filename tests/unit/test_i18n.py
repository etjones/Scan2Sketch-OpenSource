import unittest

from scan2sketch.i18n import language, localize_error, set_language_override, tr


class LocalizationTests(unittest.TestCase):
    def tearDown(self):
        set_language_override(None)

    def test_german_is_selected_for_german_locale(self):
        set_language_override("de_DE")
        self.assertEqual(language(), "de")
        self.assertEqual(tr("start.analyze"), "Analysieren")

    def test_english_is_fallback_for_every_other_language(self):
        for locale_name in ("en_US", "fr_FR", "zh_CN", ""):
            set_language_override(locale_name or "unknown")
            self.assertEqual(language(), "en")
            self.assertEqual(tr("start.analyze"), "Analyze")

    def test_format_values_are_localized_without_localized_storage(self):
        set_language_override("en")
        self.assertEqual(
            tr("command.sketch_count", count=9),
            "A sketch with 9 geometries was created.",
        )

    def test_core_error_is_localized_at_the_ui_boundary(self):
        set_language_override("en")
        self.assertEqual(
            localize_error("Kontur ist nicht geschlossen."),
            "The contour is not closed.",
        )

    def test_guided_segment_assistant_is_complete_in_both_languages(self):
        keys = (
            "assistant.title", "assistant.review_segments",
            "assistant.skip_to_sketch", "smart.title",
            "smart.recompute", "smart.mark_region",
            "smart.parallel_question",
            "smart.lasso_region", "smart.rectangle_region",
            "smart.hold_original", "assistant.tab_segments",
        )
        for locale_name in ("de_DE", "en_US"):
            set_language_override(locale_name)
            for key in keys:
                values = (
                    {"difference": 0.25}
                    if key == "smart.parallel_question"
                    else {}
                )
                self.assertNotEqual(tr(key, **values), key)


if __name__ == "__main__":
    unittest.main()
