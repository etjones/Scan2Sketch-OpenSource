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


if __name__ == "__main__":
    unittest.main()
