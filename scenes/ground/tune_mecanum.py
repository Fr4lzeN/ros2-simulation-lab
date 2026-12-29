"""Allow ROSbot XL's free rollers to move sideways in Fortress."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def tune(wheel):
    source = wheel.read_bytes()
    # Restrict the change to the Mecanum branch of Husarion Humble's wheel macro.
    # Preserve the non-Mecanum branch and the original xacro namespace prefixes.
    branch = ET.fromstring(source).findall(
        "xacro:macro[@name='wheel']/gazebo/xacro:if[@value='${mecanum}']"
        "/collision/surface/friction/ode/mu2",
        {'xacro': 'http://www.ros.org/wiki/xacro'},
    )
    old = b'<mu2>0.2</mu2>'
    if len(branch) != 1 or branch[0].text != '0.2' or source.count(old) != 1:
        raise ValueError(f'Unexpected ROSbot XL wheel friction in {wheel}')
    wheel.write_bytes(source.replace(old, b'<mu2>0.0</mu2>'))


if __name__ == '__main__':
    tune(Path(sys.argv[1]))
