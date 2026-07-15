import subprocess
import unittest

from scan2sketch.core.external_backend import _hidden_process_options


class HiddenHelperProcessTests(unittest.TestCase):
    def test_windows_helper_uses_no_console_flag_when_available(self):
        options = _hidden_process_options()
        flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flag:
            self.assertEqual(options["creationflags"], flag)
        else:
            self.assertEqual(options, {})


if __name__ == "__main__":
    unittest.main()
