// Body frame: +X forward, +Y left, +Z up. Positive yaw turns left.
export const bindings = {
  KeyW: ['x', 1], KeyS: ['x', -1],
  KeyA: ['y', 1], KeyD: ['y', -1],
  KeyR: ['z', 1], KeyF: ['z', -1],
  KeyQ: ['yaw', 1], KeyE: ['yaw', -1],
};

export class FlightControls {
  constructor(send, highlight) {
    this.send = send;
    this.highlight = highlight;
    this.target = null;
    this.inputs = new Map();
    this.timer = null;
  }

  select(target) {
    if (this.target === target) return;
    this.stop();
    this.target = target;
  }

  press(source, code) {
    if (!this.target || !Object.hasOwn(bindings, code) || this.inputs.has(source)) return;
    this.inputs.set(source, code);
    this.update();
  }

  release(source) {
    if (this.inputs.delete(source)) this.update();
  }

  stop() {
    this.inputs.clear();
    this.update();
  }

  update() {
    const keys = new Set(this.inputs.values());
    this.highlight(keys);
    const command = {target: this.target, x: 0, y: 0, z: 0, yaw: 0};
    for (const key of keys) {
      const [axis, direction] = bindings[key];
      command[axis] += direction;
    }
    const moving = command.x || command.y || command.z || command.yaw;
    // Release the previous target exactly once, including on loss of focus.
    if (moving || this.timer !== null) this.send(command);
    clearInterval(this.timer);
    this.timer = moving ? setInterval(() => this.send(command), 100) : null;
  }
}
