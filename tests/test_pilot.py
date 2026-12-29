import unittest
from scripts.flight import Pilot, ZERO


class TestPilot(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.sent = []
        self.pilot = Pilot(["x3", "x4"], lambda *args: self.sent.append(args), lambda: self.now)
        self.move = dict(target="x4", x=1, y=0, z=0, yaw=0)
        self.a, self.b = object(), object()

    def test_expiry(self):
        self.pilot.update(self.a, self.move)
        self.pilot.tick()
        self.now = .41
        self.pilot.tick()
        self.pilot.tick()
        self.assertEqual(self.sent, [("x4", (1, 0, 0, 0)), ("x4", ZERO)])
        self.assertFalse(self.pilot.busy(self.b))

    def test_switch_disconnect_and_contention(self):
        self.pilot.update(self.a, self.move)
        self.assertTrue(self.pilot.busy(self.b))
        self.pilot.update(self.b, dict(self.move, x=0))
        self.pilot.release(self.b)
        self.assertEqual(self.sent, [])
        self.pilot.update(self.a, dict(self.move, target="x3"))
        self.pilot.release(self.a)
        self.assertEqual(self.sent, [("x4", ZERO), ("x3", ZERO)])

    def test_invalid_commands(self):
        for message in [None, dict(self.move, target="leo"), dict(self.move, z=1.1),
                        dict(self.move, x=True), dict(self.move, yaw=float('nan')), {}]:
            with self.assertRaises(ValueError):
                self.pilot.update(self.a, message)
        self.assertEqual(self.sent, [])

    def test_terminal_lock_blocks_flight(self):
        import fcntl
        import tempfile
        with tempfile.NamedTemporaryFile() as terminal, open(terminal.name) as browser:
            fcntl.flock(terminal, fcntl.LOCK_EX)
            self.pilot.lease = browser
            self.pilot.update(self.a, self.move)
            self.pilot.tick()
            self.assertTrue(self.pilot.busy(self.a))
            self.assertEqual(self.sent, [])
            fcntl.flock(terminal, fcntl.LOCK_UN)
            self.pilot.update(self.a, self.move)
            self.pilot.tick()
            self.assertEqual(len(self.sent), 1)
            self.pilot.release(self.a)
            fcntl.flock(terminal, fcntl.LOCK_EX | fcntl.LOCK_NB)
