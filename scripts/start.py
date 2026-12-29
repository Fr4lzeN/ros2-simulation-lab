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


def check_graphics():
    info = sp.check_output(["glxinfo", "-B"], text=True)
    print(info, flush=True)
    adapter = os.getenv("MESA_D3D12_DEFAULT_ADAPTER_NAME")
    if adapter and not any("OpenGL renderer string: D3D12" in line and
                           adapter.lower() in line.lower() for line in info.splitlines()):
        raise RuntimeError(f"Expected D3D12 on {adapter}. Check WSL graphics or omit --gpu.")


def desktop(children, quality, web):
    size = {"lite": "1024x640", "standard": "1440x900", "performance": "1920x1080"}[quality]
    os.environ["DISPLAY"] = ":1"
    # On WSL, OGRE 1 needs a GLX display even for server-only camera rendering.
    # Disable the VNC listener for this case. No GUI or gateway is started.
    start(children, "Xtigervnc", ":1", "-geometry", size, "-depth", "24",
          "-rfbport", "5901" if web else "-1", "-localhost", "yes", "-SecurityTypes", "None",
          "-AlwaysShared", "-nolisten", "tcp", "-ac")
    for _ in range(100):
        check(children)
        if sp.call(["xdpyinfo"], stdout=sp.DEVNULL, stderr=sp.DEVNULL) == 0:
            break
        time.sleep(.1)
    else:
        raise RuntimeError("The virtual display did not start")
    check_graphics()
    if not web:
        return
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
    wsl_gpu = bool(os.getenv("MESA_D3D12_DEFAULT_ADAPTER_NAME"))
    if mode == "web" or (mode == "headless" and wsl_gpu):
        desktop(children, quality, web=mode == "web")
    elif mode == "native":
        check_graphics()
    # Mesa D3D12 exposes GL 4.2 on Jammy. OGRE 2 fails in GL3PlusTextureGpu::copyTo.
    engine = ["--render-engine", "ogre"] if wsl_gpu else []
    gui = None
    if scene == "aerostack":
        simulator = start(children, "bash", "/lab/scenes/aerostack/start.sh", *engine)
    else:
        os.environ["WORLD_NAME"] = prepare(scene, world, quality == "lite")
        # Fortress can miss the GUI's one-time /gazebo/starting_world message.
        # Give the file to the server directly and let the GUI discover it.
        flags = ["--headless-rendering"] if mode == "headless" and not wsl_gpu else []
        simulator = start(children, "ign", "gazebo", "-s", "-r", *engine, *flags, "/tmp/lab.sdf")
        if mode != "headless":
            gui = start(children, "ign", "gazebo", "-g", *engine)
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
