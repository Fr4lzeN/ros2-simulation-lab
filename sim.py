#!/usr/bin/env python3
"""Cross-platform Compose launcher. No Python dependencies on the host."""
import argparse
import os
from pathlib import Path
import platform
import subprocess as sp
import sys

from scripts.scene import SCENES, GROUND

ROOT = Path(__file__).resolve().parent
COMPOSE = [os.environ["LAB_COMPOSE"]] if os.getenv("LAB_COMPOSE") else ["docker", "compose"]


def compose(*args, files=(), capture=False, env=None):
    cmd = COMPOSE + ["-f", "compose.yaml"]
    for file in files:
        cmd.extend(["-f", file])
    result = sp.run(cmd + list(args), cwd=ROOT, env=env, text=True, check=True,
                    stdout=sp.PIPE if capture else None)
    return result.stdout


def active():
    services = compose("--profile", "*", "ps", "--services", "--status", "running",
                       capture=True).split()
    if len(services) != 1:
        raise SystemExit("Expected one running scene. Check docker compose --profile '*' ps.")
    return services[0]


def inside(service, *command, interactive=False):
    flags = [] if interactive else ["-T"]
    compose("exec", *flags, service, "bash", "-ec",
            'source /lab/docker/env.sh; exec "$@"', "lab", *command)


def gpu_files(gui):
    system = platform.system()
    wsl = system == "Windows" or (system == "Linux" and "microsoft" in platform.release().lower())
    if wsl:
        return ["compose.gpu.yaml", "compose.wsl-gpu.yaml"]
    if system != "Linux":
        raise SystemExit("--gpu requires an NVIDIA GPU on Linux or Windows with WSL 2")
    if gui == "web":
        raise SystemExit("Use --gui native or headless for NVIDIA on Linux. Web GPU requires WSL 2.")
    return ["compose.gpu.yaml"]


def run(args):
    env = dict(os.environ, LAB_SCENE=args.scene, MODE=args.gui, WORLD=args.world)
    files = []
    if args.gui != "web":
        files.append("compose.no-web.yaml")
    if args.quality:
        env["QUALITY"] = args.quality
    if args.arm:
        if args.scene not in ("team", "rosbot-xl"):
            raise SystemExit("--arm requires team or rosbot-xl")
        env["ROSBOT_ARM"] = "1"
    if args.scene not in GROUND and args.world not in ("default", "empty", "drone_valley"):
        raise SystemExit("Flight and team scenes use default, empty or drone_valley")
    if args.gui == "native":
        if not env.get("DISPLAY"):
            raise SystemExit("Native mode needs a Linux or WSLg terminal with DISPLAY set")
        if "XAUTHORITY" not in env and (Path.home() / ".Xauthority").is_file():
            env["XAUTHORITY"] = str(Path.home() / ".Xauthority")
        files.append("compose.native.yaml")
    if args.gpu:
        files.extend(gpu_files(args.gui))
    compose("up", "-d", "sim", env=env, files=files)
    if args.gui == "web":
        print("Open http://" + compose("port", "sim", "6080", capture=True).strip())
    print("Use sim.py logs to follow startup, sim.py stop to stop the scene.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("doctor", "list", "build", "stop", "logs", "shell", "rviz", "test", "bench"):
        commands.add_parser(name)
    launch = commands.add_parser("run")
    launch.add_argument("scene", choices=SCENES)
    launch.add_argument("--gui", choices=("web", "headless", "native"), default="web")
    launch.add_argument("--quality", choices=("lite", "standard", "performance"))
    launch.add_argument("--world", default="default",
                        choices=("default", "empty", "office", "warehouse", "mars", "drone_valley"))
    launch.add_argument("--gpu", action="store_true",
                        help="Request NVIDIA on Windows/WSL 2, or native/headless Linux")
    launch.add_argument("--arm", action="store_true")
    commands.add_parser("demo").add_argument("name", choices=("team", "aerostack"))
    commands.add_parser("teleop").add_argument("robot", choices=(*GROUND, "x3", "x4"))
    args = parser.parse_args()
    action = args.action
    if action == "list":
        print(*SCENES, sep="\n")
    elif action == "doctor":
        print(platform.system(), platform.machine(), flush=True)
        compose("version")
        compose("--profile", "*", "config", "-q")
        compose("ps")
        if not os.getenv("LAB_COMPOSE"):
            sp.run(["docker", "info", "--format", "Engine {{.OSType}}/{{.Architecture}}"], check=True)
    elif action == "build":
        compose("build", "sim")
    elif action == "stop":
        compose("--profile", "*", "down")
    elif action == "run":
        run(args)
    elif action == "logs":
        compose("--profile", "*", "logs", "-f", "--tail", "100")
    else:
        service = active()
        if action == "demo":
            inside(service, "bash", "/lab/scripts/demo.sh", args.name, interactive=True)
        elif action == "teleop":
            inside(service, "python3", "/lab/scripts/teleop.py", args.robot, interactive=True)
        elif action in ("test", "bench"):
            inside(service, "python3", "-u", "/lab/scripts/check.py", action)
        elif action == "shell":
            inside(service, "bash", "--norc", interactive=True)
        elif action == "rviz":
            inside(service, "rviz2", "--ros-args", "-p", "use_sim_time:=true")


if __name__ == "__main__":
    try:
        main()
    except sp.CalledProcessError as error:
        sys.exit(error.returncode)
    except FileNotFoundError as error:
        sys.exit(f"Missing executable: {error.filename}")
    except KeyboardInterrupt:
        sys.exit(130)
