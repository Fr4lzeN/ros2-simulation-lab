"""Local-only VNC and ROS bridge for the simulator console."""
import asyncio
import os
import threading
from contextlib import suppress
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from aiohttp import web, WSMsgType
from flight import Pilot, ZERO

STATIC = Path(__file__).resolve().parents[1] / "web"


@web.middleware
async def check_host(request, handler):
    # Compose binds loopback only. Refuse DNS rebinding and cross-origin control.
    try:
        host = urlsplit("//" + request.host)
        if host.hostname not in ("localhost", "127.0.0.1", "::1") or host.username is not None:
            raise web.HTTPForbidden()
        if request.path in ("/control", "/websockify"):
            if request.headers.get("Origin") != "http://" + request.host:
                raise web.HTTPForbidden()
    except ValueError:
        raise web.HTTPForbidden()
    return await handler(request)


async def vnc(request):
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", 5901)
    except OSError:
        raise web.HTTPServiceUnavailable()
    ws = web.WebSocketResponse(protocols=("binary",), heartbeat=15)

    async def to_browser():
        while data := await reader.read(65536):
            await ws.send_bytes(data)

    async def to_desktop():
        async for message in ws:
            if message.type != WSMsgType.BINARY:
                break
            writer.write(message.data)
            await writer.drain()

    tasks = []
    try:
        await ws.prepare(request)
        tasks = [asyncio.create_task(f()) for f in (to_browser, to_desktop)]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        writer.close()
        await asyncio.gather(*tasks, return_exceptions=True)
        if ws.prepared:
            await ws.close()
    return ws


def application(pilot, scene, telemetry):
    async def control(request):
        ws = web.WebSocketResponse(max_msg_size=1024, heartbeat=5)
        await ws.prepare(request)

        async def feedback():
            while not ws.closed:
                await ws.send_json(dict(scene=scene, targets=pilot.targets,
                                        telemetry=telemetry(), busy=pilot.busy(ws)))
                await asyncio.sleep(.2)

        reporter = asyncio.create_task(feedback())
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    break
                try:
                    pilot.update(ws, msg.json())
                except (ValueError, RecursionError):
                    pilot.release(ws)
                    await ws.close(code=1008, message=b"Invalid flight command")
                    break
        finally:
            pilot.release(ws)
            reporter.cancel()
            await asyncio.gather(reporter, return_exceptions=True)
        return ws

    async def index(request):
        return web.FileResponse(STATIC / "index.html")

    app = web.Application(middlewares=[check_host])
    app.router.add_get("/control", control)
    app.router.add_get("/websockify", vnc)
    app.router.add_get("/", index)
    app.router.add_static("/novnc", "/opt/novnc")
    app.router.add_static("/", STATIC)
    return app


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Bool
    from rclpy.signals import SignalHandlerOptions

    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("flight_console")
    publishers, poses = {}, {}

    def record(target, message):
        p = message.pose.pose.position
        poses[target] = (monotonic(), dict(x=p.x, y=p.y, z=p.z))

    def telemetry():
        return {key: pose for key, (stamp, pose) in poses.copy().items()
                if monotonic() - stamp < 2}

    for name in os.environ.get("TARGETS", "").split():
        publishers[name] = (node.create_publisher(Twist, f"/{name}/cmd_vel", 1),
                            node.create_publisher(Bool, f"/{name}/enable", 1))
        node.create_subscription(Odometry, f"/{name}/odom",
                                 lambda msg, key=name: record(key, msg), qos_profile_sensor_data)

    def publish(name, values):
        cmd, arm = publishers[name]
        speed = Twist()
        speed.linear.x, speed.linear.y, speed.linear.z, speed.angular.z = map(float, values)
        if values != ZERO:
            arm.publish(Bool(data=True))
        cmd.publish(speed)

    lease = open("/tmp/lab-pilot.lock", "a")
    pilot = Pilot(publishers, publish, lease=lease)
    # This wall-clock timer still runs if the browser or sim clock stops.
    node.create_timer(.05, pilot.tick)
    executor = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    executor.start()
    try:
        web.run_app(application(pilot, os.environ["SCENE"], telemetry),
                    host="0.0.0.0", port=6080, access_log=None, shutdown_timeout=1)
    finally:
        with suppress(Exception):
            pilot.release(pilot.owner)
        lease.close()
        rclpy.shutdown()
        executor.join(timeout=2)
        node.destroy_node()


if __name__ == "__main__":
    main()
