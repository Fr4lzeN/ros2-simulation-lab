import {test} from 'node:test';
import assert from 'node:assert/strict';
import {FlightControls} from '../web/controls.js';

const zero = {target: 'x3', x: 0, y: 0, z: 0, yaw: 0};

function setup(t) {
  t.mock.timers.enable({apis: ['setInterval']});
  const commands = [];
  const held = [];
  const flight = new FlightControls(
    command => commands.push(command),
    keys => held.push([...keys]),
  );
  return {commands, held, flight};
}

test('hold repeats every 100 ms and release sends one stop, then stays idle', t => {
  const {commands, flight} = setup(t);
  flight.select('x3');
  t.mock.timers.tick(500);
  assert.deepEqual(commands, []);
  flight.press('KeyW', 'KeyW');
  flight.press('KeyW', 'KeyW');
  t.mock.timers.tick(99);
  assert.deepEqual(commands, [{...zero, x: 1}]);
  t.mock.timers.tick(201);
  assert.deepEqual(commands, Array(4).fill({...zero, x: 1}));
  flight.release('KeyW');
  flight.stop();
  flight.release('KeyW');
  t.mock.timers.tick(500);
  assert.equal(commands.length, 5);
  assert.deepEqual(commands.at(-1), zero);
});

test('keyboard and multitouch combine without doubling a shared axis', t => {
  const {commands, held, flight} = setup(t);
  flight.select('x3');
  flight.press('KeyS', 'KeyS');
  flight.press(1, 'KeyS');
  flight.press(2, 'KeyA');
  flight.press(3, 'KeyR');
  flight.press('KeyQ', 'KeyQ');
  flight.release(1);
  assert.deepEqual(commands.at(-1), {...zero, x: -1, y: 1, z: 1, yaw: 1});
  assert.deepEqual(held.at(-1), ['KeyS', 'KeyA', 'KeyR', 'KeyQ']);
  flight.stop();
  assert.deepEqual(held.at(-1), []);
  assert.deepEqual(commands.at(-1), zero);
});

test('opposite keys cancel until one is released', t => {
  const {commands, flight} = setup(t);
  flight.select('x3');
  flight.press(1, 'KeyW');
  flight.press(2, 'KeyS');
  t.mock.timers.tick(500);
  assert.deepEqual(commands, [{...zero, x: 1}, zero]);
  flight.release(1);
  assert.deepEqual(commands.at(-1), {...zero, x: -1});
  flight.stop();
});

test('changing drone or losing control stops the old drone without resuming held keys', t => {
  const {commands, flight} = setup(t);
  flight.press(1, 'KeyW');
  flight.select('x3');
  flight.press(2, 'KeyD');
  flight.select('x3');
  flight.select('x4');
  t.mock.timers.tick(500);
  assert.deepEqual(commands, [{...zero, y: -1}, zero]);
  flight.press(3, 'KeyF');
  flight.press(4, 'KeyE');
  assert.deepEqual(commands.at(-1), {...zero, target: 'x4', z: -1, yaw: -1});
  flight.select(null);
  flight.press(5, 'KeyA');
  flight.select('x4');
  t.mock.timers.tick(500);
  assert.equal(commands.length, 5);
  assert.deepEqual(commands.at(-1), {...zero, target: 'x4'});
});
