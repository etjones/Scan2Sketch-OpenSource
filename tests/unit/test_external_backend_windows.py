import subprocess
import unittest

from scan2sketch.core.external_backend import (
    _concise_subprocess_error,
    _hidden_process_options,
)


class HiddenHelperProcessTests(unittest.TestCase):
    def test_windows_helper_uses_no_console_flag_when_available(self):
        options = _hidden_process_options()
        flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flag:
            self.assertEqual(options["creationflags"], flag)
        else:
            self.assertEqual(options, {})

    def test_warning_wall_is_removed_from_user_facing_error(self):
        details = "FutureWarning: old API\n" * 30 + (
            "Traceback (most recent call last):\n"
            "  File 'worker.py', line 4\nValueError: actual failure"
        )
        concise = _concise_subprocess_error(details)
        self.assertNotIn("FutureWarning", concise)
        self.assertIn("ValueError: actual failure", concise)

    def test_out_of_memory_error_is_explained_concisely(self):
        concise = _concise_subprocess_error(
            "lots of warnings\ncv2.error: Insufficient memory Failed to allocate"
        )
        self.assertIn("Arbeitsspeicher", concise)


if __name__ == "__main__":
    unittest.main()
