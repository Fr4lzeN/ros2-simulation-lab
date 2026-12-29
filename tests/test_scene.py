import unittest
from xml.etree import ElementTree as ET
from scripts.scene import bridge_cmd, add_drones, FLIGHT


class SceneTest(unittest.TestCase):
    def test_namespace_and_case(self):
        command = bridge_cmd(FLIGHT["team"])
        self.assertIn("/model/x3/odometry:=/x3/odom", command)
        self.assertIn("/model/X4/odometry:=/x4/odom", command)
        self.assertIn("/X4/gazebo/command/twist:=/x4/cmd_vel", command)
        self.assertEqual(sum(name.startswith("/clock@") for name in command), 1)

    def test_no_remote_resources_or_overlapping_spawns(self):
        source = ET.fromstring("<sdf><world>" + "".join(
            f"<include><uri>https://fuel</uri><plugin><robotNamespace>{name}</robotNamespace>"
            "</plugin></include>" for name in ("X3", "X4")) + "</world></sdf>")
        world = ET.Element("world")
        add_drones(world, FLIGHT["team"], source, True)
        self.assertEqual({x.text for x in world.iter("uri")}, {"model://x3", "model://X4"})
        self.assertEqual(len({x.text for x in world.iter("pose")}), 2)
