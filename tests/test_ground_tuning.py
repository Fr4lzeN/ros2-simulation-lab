import tempfile
import unittest
from pathlib import Path

from scenes.ground.tune_mecanum import tune


WHEEL = b"""<robot xmlns:xacro="http://www.ros.org/wiki/xacro">
  <xacro:macro name="wheel"><gazebo>
    <xacro:unless value="${mecanum}"><collision><surface><friction>
      <ode><mu>1</mu><mu2>1</mu2></ode>
    </friction></surface></collision></xacro:unless>
    <xacro:if value="${mecanum}"><collision><surface><friction>
      <ode><mu>0.8</mu><mu2>0.2</mu2><slip1>0.035</slip1></ode>
    </friction></surface></collision></xacro:if>
  </gazebo></xacro:macro>
</robot>"""


class RollerFrictionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.wheel = Path(temp.name) / 'wheel.urdf.xacro'

    def test_only_mecanum_roller_friction_changes(self):
        self.wheel.write_bytes(WHEEL)
        tune(self.wheel)
        self.assertEqual(self.wheel.read_bytes(), WHEEL.replace(b'0.2', b'0.0'))

    def test_unexpected_or_ambiguous_source_is_preserved(self):
        for source in (WHEEL.replace(b'mecanum', b'other'), WHEEL.replace(b'0.2', b'0.1'),
                       WHEEL.replace(b'<mu2>1', b'<mu2>0.2')):
            self.wheel.write_bytes(source)
            with self.assertRaises(ValueError):
                tune(self.wheel)
            self.assertEqual(self.wheel.read_bytes(), source)
