"""Offline checks for the AS2 scene and mission acceptance criteria."""

from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scenes.aerostack.mission import Telemetry, fly
from scenes.aerostack.prepare_world import prepare_world


class AerostackTests(unittest.TestCase):
    def test_composition_keeps_fortress_world_and_one_imu(self):
        world = BytesIO(b'''<sdf><world name="drone_valley">
            <physics><max_step_size>0.001</max_step_size></physics>
            <plugin filename="ignition-gazebo-imu-system"/>
            <model name="pad"/>
        </world></sdf>''')
        drone = BytesIO(b'''<sdf><model name="drone0">
            <include merge="true"><uri>model://quadrotor_base</uri></include>
            <plugin name="gz::sim::systems::MulticopterVelocityControl"
                    filename="gz-sim-multicopter-control-system"/>
            <plugin filename="ignition-gazebo-odometry-publisher-system"/>
            <plugin filename="ignition-gazebo-imu-system"/>
        </model></sdf>''')
        output = BytesIO()
        prepare_world(world, drone, output)
        scene = ET.fromstring(output.getvalue()).find("world")
        self.assertEqual(scene.get("name"), "drone_valley")
        self.assertEqual(scene.findtext("physics/max_step_size"), "0.004")
        self.assertIsNotNone(scene.find("model[@name='pad']"))
        self.assertEqual(len(scene.findall(".//plugin[@filename='ignition-gazebo-imu-system']")), 1)
        model = scene.find("model[@name='drone0']")
        self.assertEqual(model.findtext("include/uri"), "model://quadrotor_base")
        self.assertEqual(model.findtext("plugin/robot_base_frame"), "drone0/base_link")
        self.assertEqual(model.find("plugin").get("filename"),
                         "ignition-gazebo-multicopter-control-system")

    def test_flight_checks_use_simulation_timestamps_and_measured_position(self):
        drone = SimpleNamespace(info=dict(connected=True, armed=True, offboard=True))
        target = (0.0, 0.0, 2.0)
        telemetry = Telemetry()
        for samples, passes in [
            ([(t / 4, target) for t in range(5)], True),
            ([(1.0, target)] * 5, False),
            ([(t / 4, (0.0, 0.0, 0.1)) for t in range(5)], False),
            ([(0.0, target), (1.0, target)], False),
        ]:
            with self.subTest(samples=samples), patch("scenes.aerostack.mission.time") as clock:
                telemetry.latest = None
                clock.monotonic.side_effect = [0] * (len(samples) + 1) + [21]
                readings = iter(samples)
                clock.sleep.side_effect = lambda _: setattr(telemetry, "latest", next(readings))
                if passes:
                    telemetry.verify(drone, "Hover", target, flying=True)
                else:
                    with self.assertRaises(TimeoutError):
                        telemetry.verify(drone, "Hover", target, flying=True)

    def test_rejected_waypoint_fails_mission_and_still_lands(self):
        drone = Mock()
        drone.go_to.go_to_point.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Outbound"):
            fly(drone, Mock())
        drone.land.assert_called_once()
        drone.manual.assert_called_once()


if __name__ == "__main__":
    unittest.main()
