"""Supervise a single local scene. Every process group belongs to this container."""
import os
import signal
import subprocess as sp
import sys
import time

from display import configure
from scene import FLIGHT, GROUND, SCENES, bridge_cmd, prepare


def start(children, *command):
    print("+", *command, flush=True)
    child = sp.Popen(command, start_new_session=True)
    children.append(child)
    return child


def check(children, *normal_exits):
    for child in children:
        if child.poll() is not None:
            print(f"{child.args[0]} exited ({child.returncode})", file=sys.stderr)
            raise SystemExit(child.returncode if child in normal_exits else child.returncode or 1)


def shutdown(children):
    for sig, timeout in ((signal.SIGINT, 7), (signal.SIGTERM, 2), (signal.SIGKILL, 1)):
        for child in reversed(children):
            try:
                os.killpg(child.pid, sig)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and any(p.poll() is None for p in children):
            time.sleep(.1)
        if all(p.poll() is not None for p in children):
            break


def desktop(children, quality):
    size = {"lite": "1024x640", "standard": "1440x900", "performance": "1920x1080"}[quality]
    start(children, "Xtigervnc", ":1", "-geometry", size, "-depth", "24",
          "-rfbport", "5901", "-localhost", "yes", "-SecurityTypes", "None",
          "-AlwaysShared", "-nolisten", "tcp", "-ac")
    for _ in range(100):
        check(children)
        if sp.call(["xdpyinfo"], stdout=sp.DEVNULL, stderr=sp.DEVNULL) == 0:
            break
        time.sleep(.1)
    else:
        raise RuntimeError("The virtual display did not start")
    sp.run(["glxinfo", "-B"], check=True)
    configure(os.environ["SCENE"], size)
    start(children, "openbox", "--sm-disable", "--config-file", "/tmp/openbox.xml")
    start(children, sys.executable, "-u", "/lab/scripts/gateway.py")
    print("Open http://127.0.0.1:" + os.getenv("WEB_PORT", "6080"))


def run(children):
    scene = os.getenv("SCENE", "x4")
    mode = os.getenv("MODE", "web")
    world = os.getenv("WORLD", "default")
    quality = os.getenv("QUALITY", "standard")
    if scene not in SCENES or mode not in ("web", "native", "headless"):
        raise ValueError(f"Unknown scene or mode: {scene}/{mode}")
    if quality not in ("lite", "standard", "performance"):
        raise ValueError(f"Unknown quality: {quality}")
    os.environ.update(SCENE=scene, TARGETS=" ".join(FLIGHT.get(scene, ())))
    if mode == "web":
        desktop(children, quality)
    elif mode == "native":
        sp.run(["glxinfo", "-B"], check=True)
    gui = None
    if scene == "aerostack":
        simulator = start(children, "bash", "/lab/scenes/aerostack/start.sh")
    else:
        os.environ["WORLD_NAME"] = prepare(scene, world, quality == "lite")
        # Fortress can miss the GUI's one-time /gazebo/starting_world message.
        # Give the file to the server directly and let the GUI discover it.
        flags = ["--headless-rendering"] if mode == "headless" else []
        simulator = start(children, "ign", "gazebo", "-s", "-r", *flags, "/tmp/lab.sdf")
        if mode != "headless":
            gui = start(children, "ign", "gazebo", "-g")
        start(children, *bridge_cmd(FLIGHT.get(scene, ())))
        if scene in GROUND or scene == "team":
            start(children, "bash", "/lab/scenes/ground/start.sh", scene, world)
    while True:
        check(children, simulator, gui)
        time.sleep(.25)


def stop(*_):
    raise SystemExit(0)


if __name__ == "__main__":
    processes = []
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        run(processes)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        shutdown(processes)
