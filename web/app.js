import RFB from '/novnc/core/rfb.js';
import {bindings, FlightControls} from './controls.js';

const byId = id => document.getElementById(id);
const sceneNames = {
  team: 'Совместная сцена', andino: 'Andino', leo: 'Leo Rover', rosbot: 'ROSbot',
  aerostack: 'Aerostack2', x3: 'X3', x4: 'X4',
};
const endpoint = location.protocol === 'https:' ? 'wss://' : 'ws://';
const base = endpoint + location.host;
const buttons = [...document.querySelectorAll('[data-key]')];
const targets = [...document.querySelectorAll('[data-target]')];
const modeScene = byId('mode-scene');
const modeFlight = byId('mode-flight');
const panel = byId('pilot');
const hint = byId('hint');
const instructions = hint.textContent;
const status = byId('status');
const screen = byId('screen');
const fullscreen = byId('fullscreen');
const digits = new Intl.NumberFormat('ru', {minimumFractionDigits: 2, maximumFractionDigits: 2});

let rfb;
let connected = false;
let channel;
let state = null;
let target = null;
let piloting = false;

const flight = new FlightControls(command => {
  if (channel?.readyState === WebSocket.OPEN) channel.send(JSON.stringify(command));
}, keys => {
  for (const button of buttons) {
    button.classList.toggle('held', keys.has(button.dataset.key));
  }
});

function showText(element, text) {
  // Avoid repeating announcements from live regions on every telemetry frame.
  if (element.textContent !== text) element.textContent = text;
}

function render() {
  const available = state?.targets ?? [];
  if (!available.includes(target)) {
    target = available[0] ?? null;
    piloting = false;
  }
  const enabled = connected && piloting && !state?.busy;
  flight.select(enabled ? target : null);
  const online = connected && state !== null;
  const message = connected ? 'Нет связи с пультом' : 'Подключение';
  showText(status, online ? 'На связи' : message);
  status.classList.toggle('online', online);
  showText(byId('scene'), sceneNames[state?.scene] ?? state?.scene ?? '');
  byId('loading').hidden = connected;
  byId('modes').hidden = !target;
  if (panel.hidden === piloting) {
    panel.hidden = !piloting;
    // Jammy's noVNC 1.0 listens for window resize, not panel changes.
    window.dispatchEvent(new Event('resize'));
  }
  modeFlight.disabled = !connected;
  modeFlight.setAttribute('aria-pressed', piloting);
  modeScene.setAttribute('aria-pressed', !piloting);
  if (!piloting) return;

  for (const button of targets) {
    button.hidden = !available.includes(button.dataset.target);
    button.setAttribute('aria-pressed', target === button.dataset.target);
  }
  for (const axis of ['x', 'y', 'z']) {
    const value = state.telemetry?.[target]?.[axis];
    showText(byId('telemetry-' + axis), Number.isFinite(value) ? digits.format(value) : '—');
  }
  for (const button of buttons) button.disabled = !enabled;
  byId('stop').disabled = !enabled;
  showText(hint, state.busy ? 'Дроном управляет другой пользователь.' : instructions);
  hint.classList.toggle('warning', state.busy);
}

function connectViewer() {
  rfb = new RFB(screen, base + '/websockify');
  rfb.scaleViewport = true;
  rfb.background = '#0c1015';
  rfb.addEventListener('connect', () => {
    connected = true;
    render();
    rfb.focus();
  });
  rfb.addEventListener('disconnect', () => {
    connected = false;
    piloting = false;
    byId('loading').textContent = 'Восстанавливаем связь с Gazebo…';
    render();
    setTimeout(connectViewer, 2000);
  });
}

function connectControl() {
  channel = new WebSocket(base + '/control');
  let timeout;
  channel.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.scene !== state?.scene) piloting = false;
    state = message;
    render();
    clearTimeout(timeout);
    timeout = setTimeout(() => {
      // A stalled connection can still look OPEN to the browser.
      state = null;
      render();
      channel.close();
    }, 2500);
  });
  channel.addEventListener('close', () => {
    clearTimeout(timeout);
    state = null;
    render();
    setTimeout(connectControl, 2000);
  });
}

modeFlight.addEventListener('click', () => {
  piloting = true;
  render();
});
modeScene.addEventListener('click', () => {
  piloting = false;
  render();
  rfb.focus();
});
for (const button of targets) {
  button.addEventListener('click', () => {
    target = button.dataset.target;
    render();
  });
}

// Intercept only flight keys, before noVNC can forward them to Gazebo.
// Key codes work with Cyrillic layouts. Mouse input still controls the view.
function handleKey(event) {
  const {code} = event;
  // macOS may consume the matching keyup after a system shortcut.
  if (piloting && event.type === 'keydown' && (event.metaKey || event.ctrlKey || event.altKey)) {
    flight.stop();
    return;
  }
  if (!piloting || (code !== 'Space' && !Object.hasOwn(bindings, code))) return;
  if (event.ctrlKey || event.metaKey || event.altKey) {
    flight.release(code);
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  if (event.type === 'keyup') flight.release(code);
  else if (code === 'Space') flight.stop();
  else if (!event.repeat) flight.press(code, code);
}
window.addEventListener('keydown', handleKey, true);
window.addEventListener('keyup', handleKey, true);

for (const button of buttons) {
  button.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !flight.target) return;
    event.preventDefault();
    button.setPointerCapture(event.pointerId);
    flight.press(event.pointerId, button.dataset.key);
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    button.addEventListener(type, event => flight.release(event.pointerId));
  }
  button.addEventListener('contextmenu', event => event.preventDefault());
}
for (const type of ['pointerdown', 'click']) {
  byId('stop').addEventListener(type, () => flight.stop());
}
for (const type of ['blur', 'pagehide']) {
  window.addEventListener(type, () => flight.stop());
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) flight.stop();
});

if (document.fullscreenEnabled) {
  fullscreen.hidden = false;
  fullscreen.addEventListener('click', () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen();
  });
  document.addEventListener('fullscreenchange', () => {
    fullscreen.title = document.fullscreenElement ? 'Выйти из полноэкранного режима' : 'Во весь экран';
    fullscreen.setAttribute('aria-label', fullscreen.title);
    if (connected) rfb.focus();
  });
}

connectViewer();
connectControl();
