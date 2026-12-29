"""Compose a lab world and the rendered AS2 1.1.3 quadrotor for Fortress."""

import sys
import xml.etree.ElementTree as ET


def prepare_world(world_path, model_path, output_path):
    scene = ET.parse(world_path)
    world = scene.find("world")
    model = ET.parse(model_path).find("model")
    if world is None or model is None or model.get("name") != "drone0":
        raise ValueError("Expected a Gazebo world and an Aerostack2 drone0 model")

    # Match the 4 ms simulation step of the AS2 flight worlds.
    world.find("physics/max_step_size").text = "0.004"

    # AS2 1.1.3 mixes the newer plugin filename with the Fortress motor plugins.
    controller = model.find("plugin[@name='gz::sim::systems::MulticopterVelocityControl']")
    if controller is None:
        raise ValueError("The AS2 model was generated without velocity control")
    controller.set("filename", "ignition-gazebo-multicopter-control-system")

    odometry = model.find("plugin[@filename='ignition-gazebo-odometry-publisher-system']")
    if odometry is None:
        raise ValueError("The AS2 state estimator requires simulated odometry")
    ET.SubElement(odometry, "robot_base_frame").text = "drone0/base_link"

    # The lab world and the AS2 drone can both provide the same IMU system.
    if world.find("plugin[@filename='ignition-gazebo-imu-system']") is not None:
        for plugin in model.findall("plugin[@filename='ignition-gazebo-imu-system']"):
            model.remove(plugin)

    ET.SubElement(model, "pose").text = "0 0 0.3 0 0 0"
    world.append(model)
    scene.write(output_path, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    prepare_world(*sys.argv[1:])
