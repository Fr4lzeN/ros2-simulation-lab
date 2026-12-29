"""Ground SDF checks that can also run outside the ROS image."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scenes.ground.worlds import prepare_world


class GroundWorldTests(unittest.TestCase):
    def setUp(self):
        packages = tempfile.TemporaryDirectory()
        self.addCleanup(packages.cleanup)
        self.root = Path(packages.name)
        for package in ('andino_gz', 'leo_gz_worlds'):
            (self.root / package / 'worlds').mkdir(parents=True)
        andino = self.root / 'andino_gz/worlds'
        leo = self.root / 'leo_gz_worlds/worlds'
        (andino / 'office.sdf').write_text("""
            <sdf><world name="gazebo_world">
              <physics><max_step_size>0.01</max_step_size></physics>
              <include><uri>model://office</uri></include>
            </world></sdf>""")
        (leo / 'leo_empty.sdf').write_text("""
            <sdf><world name="leo_empty">
              <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
              <model name="ground_plane"/>
            </world></sdf>""")
        (leo / 'marsyard2020.sdf').write_text("""
            <sdf><world name="leo_marsyard">
              <model name="marsyard">
                <include><uri>model://marsyard2020_terrain</uri></include>
              </model>
            </world></sdf>""")

    def world(self, scene, name='default'):
        tree = prepare_world(scene, name, self.root.joinpath)
        return ET.fromstring(ET.tostring(tree.getroot())).find('world')

    def test_defaults_use_local_models_and_fortress_plugins(self):
        office = self.world('andino')
        self.assertEqual(office.findtext('include/uri'), 'model://office')
        self.assertEqual(office.findtext('physics/max_step_size'), '0.001')
        imu = self.world('leo').find('plugin')
        self.assertEqual(imu.get('name'), 'ignition::gazebo::systems::Imu')
        self.assertEqual(imu.get('filename'), 'ignition-gazebo-imu-system')
        self.assertEqual(self.world('rosbot').get('name'), 'warehouse')
        self.assertEqual(self.world('rosbot-xl').get('name'), 'warehouse')

    def test_mars_uses_static_model_at_world_level(self):
        world = self.world('leo', 'mars')
        self.assertEqual(world.findtext('include/uri'), 'model://marsyard2020_terrain')
        self.assertIsNone(world.find('model'))

    def test_warehouse_has_one_floor_and_clear_driving_lane(self):
        world = self.world('leo', 'warehouse')
        self.assertIsNone(world.find("model[@name='ground_plane']"))
        self.assertIsNone(world.find('.//uri'))
        self.assertEqual(world.findtext('model/static'), 'true')
        collisions = world.findall('model/link/collision')
        shapes = collisions + world.findall('model/link/visual')
        names = {node.get('name') for node in shapes}
        self.assertEqual(len(shapes), len(names))
        self.assertIn('slab_collision', names)
        for node in collisions:
            name = node.get('name').removesuffix('_collision')
            visual = world.find(f"model/link/visual[@name='{name}']")
            self.assertEqual(visual.findtext('pose'), node.findtext('pose'))
            size = node.findtext('geometry/box/size')
            self.assertEqual(visual.findtext('geometry/box/size'), size)
            x, y, z, *_ = map(float, node.findtext('pose').split())
            dx, dy, dz = map(float, size.split())
            if name == 'slab':
                self.assertAlmostEqual(z + dz/2, 0)
            else:
                self.assertTrue(abs(x) - dx/2 >= 11 or abs(y) - dy/2 >= 3, name)

    def test_scene_and_world_allowlist(self):
        with self.assertRaises(ValueError):
            self.world('team')
        with self.assertRaises(ValueError):
            self.world('andino', '../missing')


if __name__ == '__main__':
    unittest.main()
