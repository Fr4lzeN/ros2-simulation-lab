"""One active browser pilot. Silence means hover, never disarm in the air."""
import math
import fcntl
from threading import Lock
from time import monotonic

ZERO = (0., 0., 0., 0.)
MAX_AGE = 0.4


class Pilot:
    def __init__(self, targets, send, clock=monotonic, lease=None):
        self.lease = lease
        self.targets = tuple(targets)
        self.send = send
        self.clock = clock
        self.lock = Lock()
        self.owner = self.target = None
        self.values = ZERO
        self.deadline = 0.

    def _acquire(self):
        if self.lease is None:
            return True
        try:
            fcntl.flock(self.lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False

    def _unlock(self):
        if self.lease is not None:
            fcntl.flock(self.lease, fcntl.LOCK_UN)

    def busy(self, client):
        with self.lock:
            if self.owner is not None:
                return self.owner is not client
            if not self._acquire():
                return True
            self._unlock()
            return False

    def _stop(self):
        if self.target:
            self.send(self.target, ZERO)
            self._unlock()
        self.target = self.owner = None
        self.values = ZERO

    def release(self, client):
        with self.lock:
            if self.owner is client:
                self._stop()

    def update(self, client, message):
        if not isinstance(message, dict) or message.get("target") not in self.targets:
            raise ValueError("Invalid target")
        values = tuple(message.get(axis) for axis in ("x", "y", "z", "yaw"))
        if any(type(n) not in (int, float) or not -1 <= n <= 1 or not math.isfinite(n)
               for n in values):
            raise ValueError("Invalid axis")
        with self.lock:
            if self.owner is not None and self.owner is not client:
                return
            target = message["target"]
            if self.target != target or values == ZERO:
                self._stop()
            if values != ZERO and self._acquire():
                self.owner, self.target = client, target
                self.deadline = self.clock() + MAX_AGE
                self.values = values

    def tick(self):
        with self.lock:
            if self.owner is None:
                return
            if self.clock() >= self.deadline:
                self._stop()
            else:
                self.send(self.target, self.values)
