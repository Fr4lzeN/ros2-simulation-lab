"""Geometry and feedback control; deliberately independent of ROS."""

from __future__ import annotations

from dataclasses import dataclass
import math


def wrap(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


def clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def normalized_quaternion(q):
    if len(q) != 4 or not all(math.isfinite(v) for v in q):
        raise ValueError("Некорректный quaternion")
    scale = max(abs(v) for v in q)
    if scale < 1e-9:
        raise ValueError("Нулевой quaternion в одометрии")
    scaled = tuple(v / scale for v in q)
    norm = math.sqrt(sum(v * v for v in scaled))
    return tuple(v / norm for v in scaled)


def quaternion_yaw(q):
    x, y, z, w = normalized_quaternion(q)
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def world_to_body(vector, quaternion):
    """R(q).T @ vector, including roll/pitch for the multicopter."""
    x, y, z, w = normalized_quaternion(quaternion)
    rotation = (
        (1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
        (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
        (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)),
    )
    return tuple(sum(rotation[row][col] * vector[row] for row in range(3))
                 for col in range(3))


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    z: float
    q: tuple[float, float, float, float]
    stamp: float
    speed: float = 0.0

    def __post_init__(self):
        if not all(math.isfinite(v) for v in
                   (self.x, self.y, self.z, self.stamp, self.speed)):
            raise ValueError("NaN/Inf в одометрии")
        if self.stamp < 0 or self.speed < 0:
            raise ValueError("Некорректное время или скорость")
        object.__setattr__(self, "q", normalized_quaternion(self.q))

    @property
    def yaw(self):
        return quaternion_yaw(self.q)


@dataclass(frozen=True)
class Command:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    yaw: float = 0.0

    def __post_init__(self):
        if not all(math.isfinite(v) for v in (self.x, self.y, self.z, self.yaw)):
            raise ValueError("Некорректная вычисленная команда скорости")


@dataclass(frozen=True)
class Config:
    mode: str
    pattern: str = "circle"
    size: float = 0.8
    speed: float = 0.15
    vertical_speed: float = 0.20
    yaw_speed: float = 0.6
    tolerance: float = 0.06
    height: float = 1.2
    laps: int = 3

    def __post_init__(self):
        if self.mode not in ("holonomic", "differential", "air"):
            raise ValueError("Неизвестный тип привода")
        if self.pattern not in ("circle", "figure8", "rectangle", "orbit3d"):
            raise ValueError("Неизвестный маршрут")
        if self.pattern == "orbit3d" and self.mode != "air":
            raise ValueError("orbit3d доступен только воздушному роботу")
        values = (self.size, self.speed, self.vertical_speed, self.yaw_speed,
                  self.tolerance, self.height)
        if not all(math.isfinite(v) and v > 0 for v in values):
            raise ValueError("Размеры, скорости, допуск и высота должны быть положительными")
        if self.size < 0.3 or self.tolerance >= self.size / 4:
            raise ValueError("Размер нужен >= 0.3 м; допуск должен быть меньше size/4")
        if self.speed > 0.5 or self.vertical_speed > 0.4 or self.yaw_speed > 1.0:
            raise ValueError("Для этих демо: speed<=0.5, vertical-speed<=0.4, yaw-speed<=1")
        if not isinstance(self.laps, int) or self.laps < 0:
            raise ValueError("laps: целое >= 0; 0 означает бесконечное движение")


def relative_path(config: Config):
    """A closed path starting at (0, 0, 0), with ordered waypoint indices."""
    size = config.size
    if config.pattern == "rectangle":
        return [(0.0, 0.0, 0.0), (size, 0.0, 0.0),
                (size, 0.6*size, 0.0), (0.0, 0.6*size, 0.0),
                (0.0, 0.0, 0.0)]
    dense = []
    for i in range(241):
        angle = 2 * math.pi * i / 240
        if config.pattern == "figure8":
            raw_x = size * math.sin(angle)
            raw_y = 0.5 * size * math.sin(2 * angle)
            # Align the initial tangent with the robot's initial heading.
            x = (raw_x + raw_y) / math.sqrt(2)
            y = (-raw_x + raw_y) / math.sqrt(2)
        else:
            x = size * math.sin(angle)
            y = size * (1 - math.cos(angle))
        z = 0.0
        if config.pattern == "orbit3d":
            z = min(0.25*size, 0.25*config.height) * math.sin(2*angle)
        dense.append((x, y, z))
    spacing = max(0.16, 2.5 * config.tolerance)
    points = [dense[0]]
    for point in dense[1:-1]:
        if math.dist(point, points[-1]) >= spacing:
            points.append(point)
    points.append((0.0, 0.0, 0.0))
    return points


class Follower:
    def __init__(self, config: Config, initial: Pose):
        self.config = config
        self.initial = initial
        cosine, sine = math.cos(initial.yaw), math.sin(initial.yaw)
        flight_offset = config.height if config.mode == "air" else 0.0
        self.points = [
            (initial.x + cosine*x - sine*y,
             initial.y + sine*x + cosine*y,
             initial.z + flight_offset + z)
            for x, y, z in relative_path(config)
        ]
        if not all(math.isfinite(v) for point in self.points for v in point):
            raise ValueError("Слишком большой маршрут: переполнение координат")
        self.index = 1
        self.completed_laps = 0
        self.phase = "climb" if config.mode == "air" else "track"
        self.finished = False
        self._settled_since = None

    def _near(self, pose, target):
        horizontal = math.hypot(target[0]-pose.x, target[1]-pose.y)
        return (horizontal <= self.config.tolerance and
                (self.config.mode != "air" or abs(target[2]-pose.z) <= 0.08))

    def _settled(self, condition, stamp):
        if not condition:
            self._settled_since = None
            return False
        if self._settled_since is None:
            self._settled_since = stamp
        return stamp - self._settled_since >= 0.3

    def _command(self, pose, target, align=False):
        cfg = self.config
        dx, dy, dz = target[0]-pose.x, target[1]-pose.y, target[2]-pose.z
        distance = math.hypot(dx, dy)
        heading_error = wrap(self.initial.yaw - pose.yaw)
        if cfg.mode == "differential":
            if align and distance <= cfg.tolerance:
                return Command(yaw=clamp(1.8*heading_error, cfg.yaw_speed))
            angle = wrap(math.atan2(dy, dx) - pose.yaw) if distance > 1e-9 else 0.0
            speed = min(cfg.speed, 1.2*distance) * max(0.0, math.cos(angle))**2
            if abs(angle) > 0.8:
                speed = 0.0
            return Command(x=speed, yaw=clamp(1.8*angle, cfg.yaw_speed))
        world_x, world_y = 1.2*dx, 1.2*dy
        magnitude = math.hypot(world_x, world_y)
        if magnitude > cfg.speed:
            world_x *= cfg.speed / magnitude
            world_y *= cfg.speed / magnitude
        world_z = clamp(0.9*dz, cfg.vertical_speed) if cfg.mode == "air" else 0.0
        if cfg.mode == "air":
            body_x, body_y, body_z = world_to_body((world_x, world_y, world_z), pose.q)
        else:
            c, s = math.cos(pose.yaw), math.sin(pose.yaw)
            body_x, body_y, body_z = c*world_x+s*world_y, -s*world_x+c*world_y, 0.0
        return Command(body_x, body_y, body_z, clamp(1.8*heading_error, cfg.yaw_speed))

    def step(self, pose: Pose) -> Command:
        if self.finished:
            # Keep feedback active for the airborne vehicle; do not disable motors.
            return self._command(pose, self.points[-1], align=True) \
                if self.config.mode == "air" else Command()
        if self.phase == "climb":
            target = self.points[0]
            if self._settled(self._near(pose, target) and pose.speed < 0.08, pose.stamp):
                self.phase = "track"
                self._settled_since = None
            return self._command(pose, target)
        if self.phase == "track":
            # Ordered traversal is essential at the figure-eight crossing.
            while self.index < len(self.points) and self._near(pose, self.points[self.index]):
                self.index += 1
            if self.index < len(self.points):
                return self._command(pose, self.points[self.index])
            self.phase = "align"
            self._settled_since = None
        target = self.points[-1]
        yaw_ok = abs(wrap(self.initial.yaw-pose.yaw)) < 0.12
        if self._settled(self._near(pose, target) and yaw_ok and pose.speed < 0.06,
                         pose.stamp):
            self.completed_laps += 1
            self._settled_since = None
            if self.config.laps and self.completed_laps >= self.config.laps:
                self.finished = True
                self.phase = "hold" if self.config.mode == "air" else "done"
                return self.step(pose)
            self.phase = "track"
            self.index = 1
            return self._command(pose, self.points[self.index])
        return self._command(pose, target, align=True)


class OdomGuard:
    """Watch receipt AND advancing stamps; a paused ROS clock cannot freeze this watchdog."""
    def __init__(self, wall_timeout=5.0, sim_timeout=0.75):
        if not all(math.isfinite(v) and v > 0 for v in (wall_timeout, sim_timeout)):
            raise ValueError("Таймауты должны быть положительными")
        self.wall_timeout, self.sim_timeout = wall_timeout, sim_timeout
        self.last_receive = self.last_advance = self.last_stamp = None
        self.last_ros = None
        self.streak = 0
        self.fault = None
        self.invalid = None

    def reject(self, reason):
        self.invalid = reason
        self.streak = 0

    def observe(self, stamp, wall):
        if not math.isfinite(stamp) or stamp < 0 or not math.isfinite(wall):
            self.reject("Некорректное время одометрии")
            return False
        if self.last_stamp is not None and stamp < self.last_stamp - 1e-7:
            self.fault = "Время одометрии пошло назад: перезапустите скрипт после reset мира"
            return False
        self.invalid = None
        self.last_receive = wall
        if self.last_stamp is None or stamp > self.last_stamp + 1e-9:
            if self.last_advance is None or wall-self.last_advance > self.wall_timeout:
                self.streak = 0
            self.streak += 1
            self.last_advance = wall
        self.last_stamp = stamp
        return True

    def status(self, ros_now, wall_now):
        if self.last_ros is not None and ros_now < self.last_ros - 1e-6:
            self.fault = "Время /clock пошло назад: перезапустите скрипт после reset мира"
        self.last_ros = ros_now
        if self.fault:
            return self.fault
        if self.invalid:
            return self.invalid
        if ros_now <= 0:
            return "Ожидание /clock; включите симуляцию"
        if self.last_receive is None:
            return "Ожидание одометрии"
        if wall_now-self.last_receive > self.wall_timeout:
            return "Одометрия не поступает; команда скорости обнулена"
        if self.last_advance is None or wall_now-self.last_advance > self.wall_timeout:
            return "Время одометрии не продвигается; команда скорости обнулена"
        if self.streak < 3:
            return "Ожидание трёх свежих сообщений одометрии"
        if ros_now-self.last_stamp > self.sim_timeout:
            return "Одометрия отстаёт от /clock; команда скорости обнулена"
        if self.last_stamp-ros_now > 0.5:
            return "Одометрия опережает /clock; проверьте use_sim_time"
        return None


class SlewLimiter:
    def __init__(self):
        self.previous = Command()

    def reset(self):
        self.previous = Command()

    def apply(self, target, dt):
        dt = max(0.0, min(0.2, dt))
        previous = self.previous
        delta = (target.x-previous.x, target.y-previous.y, target.z-previous.z)
        norm = math.sqrt(sum(v*v for v in delta))
        factor = min(1.0, 0.35*dt/norm) if norm > 0 else 1.0
        self.previous = Command(
            previous.x + factor*delta[0], previous.y + factor*delta[1],
            previous.z + factor*delta[2],
            previous.yaw + clamp(target.yaw-previous.yaw, 0.9*dt))
        return self.previous
