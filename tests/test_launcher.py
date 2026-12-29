import unittest
from unittest.mock import patch

import sim


class GPUConfigTests(unittest.TestCase):
    @patch("sim.platform.system", return_value="Windows")
    def test_powershell_web_requests_graphics_device(self, _):
        self.assertEqual(sim.gpu_files("web"), ["compose.gpu.yaml", "compose.wsl-gpu.yaml"])

    @patch("sim.platform.system", return_value="Linux")
    def test_only_wsl_uses_windows_graphics_libraries(self, _):
        with patch("sim.platform.release", return_value="6.6.87.2-microsoft-standard-WSL2"):
            self.assertIn("compose.wsl-gpu.yaml", sim.gpu_files("native"))
        with patch("sim.platform.release", return_value="6.15.0-generic"):
            self.assertEqual(sim.gpu_files("native"), ["compose.gpu.yaml"])
            self.assertEqual(sim.gpu_files("headless"), ["compose.gpu.yaml"])
            with self.assertRaises(SystemExit):
                sim.gpu_files("web")

    @patch("sim.platform.system", return_value="Darwin")
    def test_apple_silicon_does_not_request_nvidia(self, _):
        with self.assertRaises(SystemExit):
            sim.gpu_files("web")
