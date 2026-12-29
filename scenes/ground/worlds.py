"""Prepare the upstream worlds for Fortress without modifying ROS packages."""

import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


DEFAULTS = {'andino': 'office', 'leo': 'leo_empty',
            'rosbot': 'warehouse', 'rosbot-xl': 'warehouse'}


def box(link, name, xyz, size, color, solid=True):
    visual = ET.SubElement(link, 'visual', name=name)
    pose = ET.SubElement(visual, 'pose')
    pose.text = f'{xyz} 0 0 0'
    geometry = ET.SubElement(visual, 'geometry')
    ET.SubElement(ET.SubElement(geometry, 'box'), 'size').text = size
    material = ET.SubElement(visual, 'material')
    for field in ('ambient', 'diffuse'):
        ET.SubElement(material, field).text = color + ' 1'
    if solid:
        collision = ET.SubElement(link, 'collision', name=name)
        collision.extend([pose, geometry])


def warehouse(world):
    world.set('name', 'warehouse')
    world.remove(world.find("model[@name='ground_plane']"))
    model = ET.SubElement(world, 'model', name='distribution_center')
    ET.SubElement(model, 'static').text = 'true'
    link = ET.SubElement(model, 'link', name='building')
    wall = '0.53 0.62 0.66'
    steel = '0.07 0.20 0.31'
    stripe = '0.99 0.66 0.06'
    box(link, 'slab', '0 0 -0.1', '26 18 0.2', '0.32 0.37 0.40')
    for sign in (-1, 1):
        box(link, f'end_{sign}', f'{12.9*sign} 0 1.6', '0.2 18 3.2', wall)
        box(link, f'wall_{sign}', f'0 {8.9*sign} 1.6', '26 0.2 3.2', wall)
        box(link, f'line_{sign}', f'0 {1.5*sign} 0.002', '24 0.07 0.004', stripe, False)
        for x in (-7, 0, 7):
            y = sign * 4
            bay = f'rack_{sign}_{x}'
            for dx in (-2.4, 2.4):
                for dy in (-0.75, 0.75):
                    box(link, f'{bay}_post_{dx}_{dy}', f'{x+dx} {y+dy} 1.3',
                        '0.10 0.10 2.6', steel)
            for level in range(3):
                z = 0.18 + 0.9*level
                box(link, f'{bay}_beam_{level}', f'{x} {y} {z}', '4.9 1.6 0.1',
                    '0.87 0.26 0.08')
                for i, dx in enumerate((-1.5, 0, 1.5)):
                    if (x + sign + level + i) % 4:
                        color = ('0.64 0.40 0.22', '0.23 0.42 0.44', '0.82 0.61 0.38')[i]
                        box(link, f'{bay}_crate_{level}_{i}', f'{x+dx} {y} {z+0.35}',
                            '1.22 1.2 0.6', color)
            box(link, f'dock_{sign}_{x}', f'{x} {sign*8.76} 1.3', '3.2 0.06 2.6', steel)
    for x in range(-11, 12, 2):
        box(link, f'center_{x}', f'{x} 0 0.002', '0.8 0.05 0.004', '0.83 0.89 0.92', False)


def prepare_world(scene, requested, package_share):
    if scene not in DEFAULTS:
        raise ValueError(f'Unsupported ground scene {scene!r}')
    name = DEFAULTS[scene] if requested == 'default' else requested
    if name == 'office':
        source = Path(package_share('andino_gz')) / 'worlds/office.sdf'
    elif name in ('leo_empty', 'warehouse', 'mars'):
        filename = 'marsyard2020.sdf' if name == 'mars' else 'leo_empty.sdf'
        source = Path(package_share('leo_gz_worlds')) / 'worlds' / filename
    else:
        raise ValueError(f'Unsupported ground world {name!r}')

    sdf = ET.parse(source)
    world = sdf.find('world')
    # Leo 1.1.2 still uses the Garden filename for IMU in the 2020 and empty worlds.
    for plugin in world.findall("plugin[@filename='gz-sim-imu-system']"):
        plugin.set('filename', 'ignition-gazebo-imu-system')
        plugin.set('name', 'ignition::gazebo::systems::Imu')
    if name == 'warehouse':
        warehouse(world)
    elif name == 'mars':
        # Load the static terrain directly, without a dynamic model around it.
        terrain = world.find("model[@name='marsyard']")
        world.append(terrain.find('include'))
        world.remove(terrain)
    elif name == 'office':
        # Match the 1 ms step of the other worlds for the ros2_control hardware.
        world.find('physics/max_step_size').text = '0.001'
    return sdf


if __name__ == '__main__':
    from ament_index_python.packages import get_package_share_directory

    prepared = prepare_world(sys.argv[1], sys.argv[2], get_package_share_directory)
    with tempfile.NamedTemporaryFile(prefix='ground-', suffix='.sdf', delete=False) as output:
        prepared.write(output, encoding='utf-8', xml_declaration=True)
        print(output.name)
