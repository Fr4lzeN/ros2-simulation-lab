from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET
from worlds.valley import create


class ValleyTest(unittest.TestCase):
    def test_map(self):
        with TemporaryDirectory() as tmp:
            create(Path(tmp))
            world = ET.parse(Path(tmp, "drone_valley.sdf")).find("world")
            self.assertEqual(world.get("name"), "drone_valley")
            parts = [item.get("name") for item in world.findall("model/link/collision")]
            self.assertEqual(len(parts), len(set(parts)))
            self.assertIn("hills_collision", parts)
            self.assertIn("bar2_1_collision", parts)
            self.assertIn("v 0 0 0.0000", Path(tmp, "ridge.obj").read_text())
            mesh = Path(tmp, "ridge.obj").read_text().splitlines()
            self.assertEqual(sum(row.startswith("vn ") for row in mesh), 61 ** 2)
            self.assertTrue(all(row.count("//") == 3 for row in mesh if row.startswith("f ")))
