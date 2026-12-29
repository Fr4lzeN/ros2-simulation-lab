// Run against the local x4 scene with puppeteer-core on NODE_PATH.
const assert = require('node:assert/strict');
const {mkdtempSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join} = require('node:path');
const {setTimeout: delay} = require('node:timers/promises');
const puppeteer = require('puppeteer-core');

const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH || {
  darwin: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  linux: '/usr/bin/google-chrome',
  win32: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
}[process.platform];
const url = 'http://127.0.0.1:' + (process.env.WEB_PORT || '6080') + '/';
const zero = {target: 'x4', x: 0, y: 0, z: 0, yaw: 0};

// Observe the actual WebSocket frames without replacing the browser's APIs.
async function observe(page) {
  const cdp = await page.target().createCDPSession();
  const data = {commands: [], samples: [], viewerKeys: [], pointer: 0};
  let control, viewer;
  cdp.on('Network.webSocketCreated', event => {
    if (new URL(event.url).pathname === '/control') control = event.requestId;
    if (new URL(event.url).pathname === '/websockify') viewer = event.requestId;
  });
  cdp.on('Network.webSocketFrameSent', ({requestId, response}) => {
    if (requestId === control) data.commands.push(JSON.parse(response.payloadData));
    if (requestId !== viewer || response.opcode !== 2) return;
    const packet = Buffer.from(response.payloadData, 'base64');
    // RFB KeyEvent, QEMU ExtendedKeyEvent and PointerEvent.
    if ((packet[0] === 4 && packet.length === 8) || (packet[0] === 255 && packet.length === 12)) {
      data.viewerKeys.push(packet.readUInt32BE(4));
    }
    if (packet[0] === 5 && packet.length === 6) data.pointer++;
  });
  cdp.on('Network.webSocketFrameReceived', ({requestId, response}) => {
    if (requestId !== control || response.opcode !== 1) return;
    data.state = JSON.parse(response.payloadData);
    const z = data.state.telemetry?.x4?.z;
    if (Number.isFinite(z)) data.samples.push(z);
  });
  await cdp.send('Network.enable');
  return data;
}

function hasImage() {
  const source = document.querySelector('#screen canvas');
  if (!source || source.clientWidth < 320 || source.clientHeight < 180) return false;
  const sample = document.createElement('canvas').getContext('2d');
  sample.drawImage(source, 0, 0, 80, 45);
  const pixels = sample.getImageData(5, 5, 70, 35).data;
  return new Set(new Uint32Array(pixels.buffer)).size > 12;
}

async function climb(page, otherTab, data, blur) {
  const action = blur ? 'blur' : 'keyup';
  const start = data.samples.at(-1);
  const before = data.commands.length;
  console.log(action, 'starting height', start);
  await page.keyboard.down('r');
  try {
    await page.waitForSelector('[data-key="KeyR"].held', {timeout: 2000});
    await page.waitForFunction(z => {
      const reading = document.querySelector('#telemetry-z').textContent;
      return Number(reading.replace(',', '.')) >= z + 0.35;
    }, {timeout: 45000, polling: 100}, start);
    if (blur) {
      // The next keyup stays pending until the browser has actually lost focus.
      await otherTab.bringToFront();
      await page.waitForFunction(() => !document.hasFocus(), {polling: 100, timeout: 5000});
      await page.bringToFront();
    } else {
      await page.keyboard.up('r');
    }
    await page.waitForSelector('[data-key="KeyR"]:not(.held)', {timeout: 2000});
    assert.ok(data.samples.at(-1) >= start + 0.30, 'Odometry failed to confirm the displayed ascent');

    // Allow the velocity controller to settle, then require a stable altitude.
    await delay(1200);
    const after = data.samples.length;
    await delay(1600);
    const hover = data.samples.slice(after);
    assert.ok(hover.length >= 4, 'Missing odometry after ' + action);
    const drift = Math.max(...hover) - Math.min(...hover);
    console.log(action, 'final height', hover.at(-1), 'hover variation', drift);
    assert.ok(drift < 0.15 && hover.at(-1) > start + 0.25, 'Drone did not hover after ' + action);

    const sent = data.commands.slice(before);
    assert.deepEqual(sent.pop(), zero, 'Missing stop on ' + action);
    assert.ok(sent.length >= 2, 'Expected repeated climb commands');
    for (const command of sent) assert.deepEqual(command, {...zero, z: 1});
  } finally {
    await page.bringToFront();
    await page.keyboard.up('r');
  }
}

async function descendWithPointer(page, data) {
  const control = await page.waitForSelector('[data-key="KeyF"]', {visible: true});
  const {x, y, width, height} = await control.boundingBox();
  const altitude = data.samples.at(-1);
  await page.mouse.move(x + width / 2, y + height / 2);
  await page.mouse.down();
  try {
    await page.waitForFunction(z => {
      const reading = document.querySelector('#telemetry-z').textContent;
      return Number(reading.replace(',', '.')) < z - .25;
    }, {timeout: 30000, polling: 100}, altitude);
    // Releasing outside the button must stop descent.
    await page.mouse.move(10, 10);
  } finally {
    await page.mouse.up();
  }
  await page.waitForSelector('[data-key="KeyF"]:not(.held)');
  await delay(250);
  assert.ok(data.samples.at(-1) < altitude - .20);
  assert.deepEqual(data.commands.at(-1), zero, 'Pointer release did not stop descent');
}

async function main() {
  const browser = await puppeteer.launch({executablePath, headless: 'new'});
  try {
    const otherTab = await browser.newPage();
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', msg => {
      if (msg.type() === 'error') console.error(msg.text());
    });
    const data = await observe(page);
    const file = join(mkdtempSync(join(tmpdir(), 'gazebo-x4-')), 'flight.png');
    console.log(await browser.version(), url, file);
    await page.setViewport({width: 1440, height: 900});
    await page.goto(url);
    try {
      await page.waitForSelector('#status.online', {timeout: 90000});
      assert.equal(data.state?.scene, 'x4', 'Start the x4 scene before running this test');
      assert.equal(data.state.busy, false, 'Another client is flying');
      await page.waitForSelector('#mode-scene[aria-pressed=true]', {visible: true});
      await page.waitForFunction(hasImage, {timeout: 90000, polling: 500});
      await page.click('#screen canvas');
      await page.keyboard.press('k');
      await delay(250);
      assert.ok(data.pointer > 0, 'No mouse events sent to Gazebo');
      assert.ok(data.viewerKeys.includes('k'.charCodeAt(0)), 'No keyboard input sent to Gazebo');
      await page.click('#mode-flight');
      await page.waitForSelector('#target-x4[aria-pressed=true]', {visible: true});
      await page.waitForFunction(() => document.getElementById('telemetry-z').textContent !== '—',
        {timeout: 90000});
      assert.deepEqual(data.commands, [], 'Unexpected command before keyboard input');
      await page.click('#screen canvas');
      await climb(page, otherTab, data, false);
      await climb(page, otherTab, data, true);
      assert.ok(!data.viewerKeys.includes('r'.charCodeAt(0)), 'Flight keys leaked to the scene');
      await page.keyboard.down('w');
      await page.keyboard.down('Meta');
      await page.waitForSelector('[data-key="KeyW"]:not(.held)', {timeout: 2000});
      await delay(250);
      assert.deepEqual(data.commands.at(-1), zero, 'Modifier did not stop movement');
      await page.keyboard.up('Meta');
      await page.keyboard.up('w');
      await page.screenshot({path: file});
      await descendWithPointer(page, data);
      await page.click('#mode-scene');
      await page.waitForSelector('#pilot', {hidden: true});
      await page.waitForFunction(() => document.activeElement === document.querySelector('#screen canvas'));
      assert.deepEqual(errors, []);
      console.log('PASS: noVNC image and input, X4 telemetry, climb, keyup, blur, pointer descent and return to Gazebo');
    } catch (error) {
      console.error(errors, data.state, data.commands.slice(-3));
      await page.screenshot({path: file});
      throw error;
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
