// webterm: the page side of the terminal.
//
// The shell runs on the server (webterm/__main__.py). Its output arrives as a stream of
// server-sent events (/events), keys and mouse reports are POSTed to /input, and size changes
// to /resize. Every request carries the access token from the page URL (?t=...).
//
// Sections:
//   settings           saved choices (localStorage) and the font
//   browser zoom       keeps buttons and text physically the same size under browser zoom
//   terminal           xterm.js, input / output, the drawn cursor
//   view following     keeps the cursor (or the whole terminal) in view
//   paced dragging     turns finger movement into steps, as fast as the app can redraw
//   wheel and clicks   mouse reports for the app
//   floating buttons   keyboard, mouse modes, cursor, zoom, size
//   touch gestures     swipe and pinch on the terminal
//   sizing and layout  rows / cols, zoom, pinning everything to the visible screen
//   start

'use strict';

// ============================================================================== settings

const TOKEN = new URLSearchParams(location.search).get('t');
const FONT_SIZE = 14;           // px, at 100% zoom
const MARGIN = 0.1;             // background margin around the terminal, fraction of the screen per side
const FOLLOW = 0.25;            // the cursor moves freely in the middle half of the view (see followCursor)
const ZOOM_STEPS = [0.25, 0.5, 1, 1.5];

let cols = +localStorage.webtermCols || +document.documentElement.dataset.cols || 200;
let fixedRows = +localStorage.webtermRows || 0;    // 0 = rows fit the screen height
// zoom (magnification): the text is drawn mag times bigger (sharp, mouse stays exact), but the
// rows that fit the screen are counted at 100%, so the terminal grows past the screen and pans
let mag = +localStorage.webtermMag || 1;

localStorage.removeItem('webtermFont');            // old settings, no longer used
localStorage.removeItem('webtermKeys');

// ============================================================================== browser zoom
//
// * Page zoom (Ctrl +/-) changes devicePixelRatio: buttons AND terminal font are scaled back
//   (fontZoom), so nothing changes. The unzoomed ratio is remembered from the first visit.
// * Pinch zoom (browsers that do it despite touch-action / user-scalable=no) changes
//   visualViewport.scale: the browser magnifies the terminal (that IS the zoom); only the
//   buttons are scaled back (zoom), and the terminal is not refit, so its rows stay the same.

const vv = window.visualViewport;
const baseDpr = +localStorage.webtermDpr || (localStorage.webtermDpr = devicePixelRatio || 1);
const pinchScale = () => (vv && vv.scale) || 1;

let zoom = 1;                   // button scale (CSS --z)
let fontZoom = 1;               // terminal font scale

// Returns true when the terminal font has to change.
function applyZoom() {
  const fz = baseDpr / (devicePixelRatio || 1);
  const z = fz / pinchScale();
  if (z !== zoom) {
    zoom = z;
    document.documentElement.style.setProperty('--z', z);
  }
  if (fz === fontZoom) return false;
  fontZoom = fz;
  return true;
}

applyZoom();

const termFont = () => FONT_SIZE * mag * fontZoom;

// ============================================================================== terminal

const main = document.getElementById('main');
const wrap = document.getElementById('wrap');
const termEl = document.getElementById('term');

const term = new Terminal({
  cols,
  rows: 24,
  fontSize: termFont(),
  scrollback: 10000,
  // the cursor is drawn by drawCursor() and blinks by blinkRestart()
  cursorBlink: false,
  cursorStyle: 'underline',
  cursorInactiveStyle: 'underline',
  theme: { cursor: '#ffffff', cursorAccent: '#000000' },
  fontFamily: 'ui-monospace, "DejaVu Sans Mono", "Droid Sans Mono", monospace',
});
const fit = new FitAddon.FitAddon();
term.loadAddon(fit);
term.open(termEl);

// The terminal screen (exactly rows x cols) and the size of one cell on it.
const screenEl = term.element.querySelector('.xterm-screen');
const cellWidth = () => screenEl.clientWidth / term.cols;
const cellHeight = () => screenEl.clientHeight / term.rows;
const cursorRow = () => {       // row of the cursor on screen (the history may be scrolled)
  const b = term.buffer.active;
  return b.cursorY + b.baseY - b.viewportY;
};

// Cell (1-based, clamped) under screen point (x, y).
function cellAt(x, y) {
  const r = screenEl.getBoundingClientRect();
  return {
    col: Math.max(1, Math.min(term.cols, Math.floor((x - r.left) / (r.width / term.cols)) + 1)),
    row: Math.max(1, Math.min(term.rows, Math.floor((y - r.top) / (r.height / term.rows)) + 1)),
  };
}

// ---- input: raw bytes, POSTed strictly in order

const enc = new TextEncoder();
let pending = [];
let inflight = false;
let bytesSent = false;          // set by sendBytes (see paceSend)

function sendBytes(bytes) {
  bytesSent = true;
  pending.push(bytes);
  flush();
}

function send(text) {
  blinkRestart();
  sendBytes(enc.encode(text));
}

async function flush() {
  if (inflight || !pending.length) return;
  inflight = true;
  const body = new Blob(pending);
  pending = [];
  try {
    await fetch('input?t=' + TOKEN, { method: 'POST', body });
  } catch (e) {
    // the server went away; the output stream reconnects by itself
  }
  inflight = false;
  flush();
}

let exited = false;

term.onData(data => {
  if (exited) {                 // any key after the shell exited starts a new one
    exited = false;
    term.reset();
    connect();
    return;
  }
  send(data);
});

// Old-style (X10) mouse reports contain raw bytes > 127 that must not be UTF-8 encoded.
term.onBinary(s => {
  const bytes = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i) & 255;
  sendBytes(bytes);
});

// ---- output stream

function connect() {
  const es = new EventSource('events?t=' + TOKEN);
  es.onopen = () => {           // the server replays recent output on every (re)connect
    term.reset();
    refit();
  };
  es.onmessage = e => {
    const s = atob(e.data);
    const bytes = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i);
    term.write(bytes);
    paceOutput();
  };
  es.addEventListener('exit', () => {
    es.close();
    exited = true;
    term.write('\r\n\x1b[2m[process exited - press any key to start a new shell]\x1b[0m\r\n');
  });
}

// ---- cursor: a thick underline over the cursor cell, blinking every 530 ms
//      (kept solid right after typing)

const cursorEl = document.createElement('div');
cursorEl.id = 'cursor';
screenEl.appendChild(cursorEl);

let blinkTimer;

function blinkRestart() {
  termEl.classList.remove('cursor-off');
  clearInterval(blinkTimer);
  blinkTimer = setInterval(() => termEl.classList.toggle('cursor-off'), 530);
}

function drawCursor() {
  const cw = cellWidth();
  const ch = cellHeight();
  const row = cursorRow();
  const hidden = term._core?.coreService?.isCursorHidden;   // the app hid it (e.g. while drawing)
  if (hidden || !cw || row < 0 || row >= term.rows) {
    cursorEl.style.display = 'none';
    return;
  }
  const h = Math.max(3, Math.round(ch * 0.2));
  Object.assign(cursorEl.style, {
    display: 'block',
    width: cw + 'px',
    height: h + 'px',
    left: Math.min(term.buffer.active.cursorX, term.cols - 1) * cw + 'px',
    top: (row + 1) * ch - h + 'px',
  });
}

blinkRestart();
term.onRender(drawCursor);
term.onCursorMove(drawCursor);
term.onScroll(drawCursor);
term.onResize(drawCursor);

// ============================================================================== view following
//
// Per axis (width / height): where the terminal fits the window it is centred; where it does
// not, the view follows the cursor. Re-centring ("center") puts the cursor in the middle;
// following only re-centres when the cursor leaves the middle half of the view, so typing
// doesn't shake the view. Panning by hand is left alone until the cursor moves again.

let centerNext = false;
let followQueued = false;
let recenterUntil = 0;          // re-centre on every change until then (see recenterSoon)

function followCursor() {
  followQueued = false;
  const center = centerNext;
  centerNext = false;

  const cw = cellWidth();
  const ch = cellHeight();
  if (!cw) return;
  const sr = screenEl.getBoundingClientRect();
  const wr = wrap.getBoundingClientRect();
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;

  // scroll positions that centre the terminal box
  const boxX = sr.left - wr.left + wrap.scrollLeft + sr.width / 2 - W / 2;
  const boxY = sr.top - wr.top + wrap.scrollTop + sr.height / 2 - H / 2;
  const fitsW = sr.width <= W;
  const fitsH = sr.height <= H;

  // no visible cursor (hidden by the app, or scrolled into history): centre the box
  const row = cursorRow();
  if (term._core?.coreService?.isCursorHidden || row < 0 || row >= term.rows) {
    if (center) {
      wrap.scrollLeft = boxX;
      wrap.scrollTop = boxY;
    }
    return;
  }

  // the cursor cell, in scroll coordinates and in the view
  const x = sr.left - wr.left + wrap.scrollLeft + Math.min(term.buffer.active.cursorX, term.cols - 1) * cw;
  const y = sr.top - wr.top + wrap.scrollTop + row * ch;
  const cx = x + cw / 2 - wrap.scrollLeft;
  const cy = y + ch / 2 - wrap.scrollTop;

  if (fitsW) {
    if (center) wrap.scrollLeft = boxX;
  } else if (center || cx < W * FOLLOW || cx > W * (1 - FOLLOW)) {
    wrap.scrollLeft = x + cw / 2 - W / 2;
  }
  if (fitsH) {
    if (center) wrap.scrollTop = boxY;
  } else if (center || cy < H * FOLLOW || cy > H * (1 - FOLLOW)) {
    wrap.scrollTop = y + ch / 2 - H / 2;
  }
}

// After the next render (two frames), follow the cursor, or re-centre when center is true.
function queueFollow(center) {
  if (center) centerNext = true;
  if (followQueued) return;
  followQueued = true;
  requestAnimationFrame(() => requestAnimationFrame(followCursor));
}

// Re-centre now and on every change for a second: the keyboard slides in / out, the rows get
// refit, the app moves the cursor after a click, ...
function recenterSoon() {
  recenterUntil = Date.now() + 1000;
  queueFollow(true);
}

const recentering = () => Date.now() < recenterUntil;

function recenterPending() {
  if (recentering()) queueFollow(true);
}

// Keep the cursor centred while the cursor button is held, right after a re-centre, or always
// in "follow" mode (double tap on the cursor button).
let followMode = localStorage.webtermFollow === '1';
term.onCursorMove(() => queueFollow(followMode || !!cursorDrag || recentering()));

// ============================================================================== paced dragging
//
// dragSteps turns finger movement into steps: step('up'|'down'|'left'|'right') once per cell
// height (vertical) / cell width (horizontal) moved. Finger up => 'down' (like a page).
// The movement is summed per axis and only the NET amount is sent, one batch at a time: the
// next batch goes out when the app has answered the previous one (its screen update arrived)
// or after 0.25 s. So it runs as fast as the app can redraw and never piles up (a full-screen
// app like emacs doesn't redraw while input keeps coming), and moving back cancels what was
// not sent yet.

const net = { v: 0, h: 0, step: null };
let paceWait = false;
let paceTimer = 0;

// d: { x, y } = the position counted in steps so far (updated here)
function dragSteps(d, x, y, step) {
  const sy = cellHeight();
  const sx = cellWidth();
  let v = 0;
  let h = 0;
  while (Math.abs(d.y - y) >= sy) {
    const k = Math.sign(d.y - y);
    v += k;
    d.y -= k * sy;
  }
  while (Math.abs(d.x - x) >= sx) {
    const k = Math.sign(d.x - x);
    h += k;
    d.x -= k * sx;
  }
  if (!v && !h) return;
  net.v += v;
  net.h += h;
  net.step = step;
  if (!paceWait) paceSend();
}

function paceSend() {
  const { v, h, step } = net;
  net.v = net.h = 0;
  if (!step || (!v && !h)) return;
  bytesSent = false;
  for (let i = 0; i < Math.abs(v); i++) step(v > 0 ? 'down' : 'up');
  for (let i = 0; i < Math.abs(h); i++) step(h > 0 ? 'right' : 'left');
  if (!bytesSent) {             // handled locally (e.g. scrollback): next frame
    requestAnimationFrame(paceRelease);
    return;
  }
  paceWait = true;
  paceTimer = setTimeout(paceRelease, 250);
}

function paceRelease() {
  paceWait = false;
  clearTimeout(paceTimer);
  if (net.v || net.h) paceSend();
}

// Output arrived: the app answered. Let its update finish drawing, then send the next batch.
function paceOutput() {
  if (!paceWait) return;
  clearTimeout(paceTimer);
  paceTimer = setTimeout(paceRelease, 20);
}

// ============================================================================== wheel and clicks

const mouseOn = () => term.modes.mouseTrackingMode !== 'none';
const altScreen = () => term.buffer.active.type === 'alternate';   // full-screen apps

function arrowKey(dir) {
  const app = term.modes.applicationCursorKeysMode;   // apps like emacs / vim ask for ESC O x
  send('\x1b' + (app ? 'O' : '[') + { up: 'A', down: 'B', right: 'C', left: 'D' }[dir]);
}

// A mouse report for button btn at cell { col, row }: SGR (ESC [ < b ; c ; r M/m) or the
// old X10 form (ESC [ M + 3 bytes).
function mouseReport(btn, { col, row }, release = false) {
  const encoding = term._core?.coreMouseService?.activeEncoding || 'DEFAULT';
  if (encoding.startsWith('SGR')) {
    sendBytes(enc.encode(`\x1b[<${btn};${col};${row}${release ? 'm' : 'M'}`));
  } else {
    sendBytes(new Uint8Array([27, 91, 77, 32 + (release ? 3 : btn),
                              Math.min(255, 32 + col), Math.min(255, 32 + row)]));
  }
}

// One mouse-wheel step at screen point (x, y).
// Apps with mouse mode on (emacs xterm-mouse-mode, vim, htop, ...) get a wheel report:
// buttons 64/65 = up/down, 66/67 = left/right (xterm.js itself only reports vertical wheel).
// Without mouse mode, on the alternate screen every direction becomes an arrow key
// (vertical: done by xterm.js); in the shell vertical scrolls the scrollback and horizontal
// pans the view.
function wheel(dir, x, y) {
  const vertical = dir === 'up' || dir === 'down';
  if (mouseOn()) {
    mouseReport({ up: 64, down: 65, left: 66, right: 67 }[dir], cellAt(x, y));
  } else if (!vertical) {
    if (altScreen()) arrowKey(dir);
    else wrap.scrollLeft += (dir === 'right' ? 1 : -1) * cellWidth();
  } else if (altScreen()) {
    term.element.dispatchEvent(new WheelEvent('wheel', {
      deltaY: dir === 'down' ? 1 : -1, deltaMode: WheelEvent.DOM_DELTA_LINE,
      clientX: x, clientY: y, bubbles: true, cancelable: true,
    }));
  } else {
    term.scrollLines(dir === 'down' ? 1 : -1);
  }
}

// One left click (press + release) at screen point (x, y), for apps with mouse mode on.
function mouseClick(x, y) {
  if (!mouseOn()) return;
  const cell = cellAt(x, y);
  mouseReport(0, cell);
  mouseReport(0, cell, true);
}

// ============================================================================== floating buttons

const kbdBtn = document.getElementById('kbdbtn');
const mouseBtn = document.getElementById('mousebtn');
const cursorBtn = document.getElementById('cursorbtn');
const zoomBtn = document.getElementById('zoombtn');
const sizeBtn = document.getElementById('sizebtn');
const buttons = [kbdBtn, mouseBtn, cursorBtn, zoomBtn, sizeBtn];   // left to right

for (const b of buttons) {
  b.addEventListener('contextmenu', e => e.preventDefault());       // no long-press menu
}

// Asks for a number (empty / cancel = no change).
function ask(text, value, apply) {
  const s = prompt(text, value);
  term.focus();
  if (s === null || !s.trim()) return;
  const n = parseFloat(s.replace(',', '.'));
  if (isFinite(n)) apply(n);
}

// ---- keyboard: tap opens the soft keyboard, or closes it when it is open, and re-centres.
//      "Open" = the visible screen is clearly shorter than the tallest seen (per orientation).

let tallest = 0;
addEventListener('orientationchange', () => { tallest = 0; });

function kbdOpen() {
  const h = vv ? vv.height * pinchScale() : innerHeight;   // unzoomed visible height
  tallest = Math.max(tallest, h);
  return h < tallest * 0.85;
}

kbdBtn.addEventListener('pointerdown', e => e.preventDefault());   // focus stays where it is
kbdBtn.addEventListener('pointerup', () => {
  recenterSoon();
  const ta = term.textarea;
  if (kbdOpen() && document.activeElement === ta) {
    ta.blur();                  // close
    return;
  }
  ta.blur();
  term.focus();                 // a fresh focus from a tap opens the keyboard
});

// ---- mouse: 3 modes, tap = next: off -> mouse -> touchpad -> off
//      off (default): taps / clicks / mouse moves don't reach the terminal (a tap only focuses it)
//      mouse:    they do (the app's mouse mode, text selection)
//      touchpad: a tap (or click) = one mouse click there; a drag (finger or mouse) = mouse
//                wheel in every direction, at the point where it started; two fingers move
//                the view

const MODES = ['off', 'mouse', 'touchpad'];
if (localStorage.webtermMouse === 'scroll') localStorage.webtermMouse = 'touchpad';   // old name
let mouseMode = MODES.includes(localStorage.webtermMouse) ? localStorage.webtermMouse : 'off';

function setMouseMode(m) {
  mouseMode = m;
  localStorage.webtermMouse = m;
  for (const k of MODES) mouseBtn.classList.toggle(k, k === m);
  mouseBtn.classList.toggle('on', m === 'mouse');
  wrap.classList.toggle('padmode', m === 'touchpad');
}

mouseBtn.addEventListener('pointerdown', e => {
  e.preventDefault();           // keep focus (and the soft keyboard) on the terminal
  setMouseMode(MODES[(MODES.indexOf(mouseMode) + 1) % MODES.length]);
});

// Outside mouse mode xterm.js never sees mouse events: no mouse report, no selection.
for (const type of ['mousedown', 'mouseup', 'click', 'dblclick', 'mousemove', 'contextmenu']) {
  wrap.addEventListener(type, e => {
    if (mouseMode === 'mouse') return;
    e.stopPropagation();
    if (type === 'mousedown') term.focus();   // a tap still focuses the terminal
  }, { capture: true });
}

// Touchpad gesture: { id, x, y } = pointer and position counted in steps so far,
// x0 / y0 = where it started, moved = it is a drag (not a tap).
let pad = null;

function padMove(x, y) {
  if (!pad.moved) {
    if (Math.hypot(x - pad.x0, y - pad.y0) < 8) return;   // still a tap
    pad.moved = true;
  }
  const { x0, y0 } = pad;
  dragSteps(pad, x, y, dir => wheel(dir, x0, y0));
}

// Touchpad mode works on pointer events captured by #wrap: touch events stay tied to the
// element first touched, and xterm.js replaces the row elements on every redraw, so a touch
// drag would stop being heard after the first screen update.
// One finger: tap = click, drag = wheel (pad). Two fingers: move the view (pan), like a
// native scroll; once a second finger came down the gesture is no tap and no wheel any more.

const padPointers = new Map();  // pointerId -> { x, y } of the fingers down
let pan = null;                 // { x, y } midpoint of the two fingers while panning

function fingersMid() {
  const [a, b] = [...padPointers.values()];
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

wrap.addEventListener('pointerdown', e => {
  if (mouseMode !== 'touchpad' || (e.pointerType === 'mouse' && e.button !== 0)) return;
  wrap.setPointerCapture(e.pointerId);
  padPointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (padPointers.size === 1) {
    pad = { id: e.pointerId, x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, moved: false };
    term.focus();
  } else {
    pad = null;                 // a second finger: no tap, no wheel
    pan = padPointers.size === 2 ? fingersMid() : null;
  }
}, { capture: true });

wrap.addEventListener('pointermove', e => {
  if (mouseMode !== 'touchpad' || !padPointers.has(e.pointerId)) return;
  padPointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pan && padPointers.size === 2) {
    const m = fingersMid();     // the content follows the fingers
    wrap.scrollLeft -= m.x - pan.x;
    wrap.scrollTop -= m.y - pan.y;
    pan = m;
  } else if (pad && e.pointerId === pad.id) {
    padMove(e.clientX, e.clientY);
  }
}, { capture: true });

function padRelease(e, cancelled) {
  if (!padPointers.delete(e.pointerId)) return;
  if (pad && e.pointerId === pad.id && !pad.moved && !cancelled && mouseMode === 'touchpad') {
    mouseClick(pad.x0, pad.y0);
  }
  if (pad && e.pointerId === pad.id) pad = null;
  if (padPointers.size < 2) pan = null; // the last finger left from a pan does nothing more
}

wrap.addEventListener('pointerup', e => padRelease(e, false), { capture: true });
wrap.addEventListener('pointercancel', e => padRelease(e, true), { capture: true });

// Touchpad mode: keep the touches away from the other touch handlers (swipe, pinch, xterm.js),
// and no mouse events made up from them afterwards (they would click a second time).
// Registered before those handlers, so it runs first.
for (const type of ['touchstart', 'touchmove', 'touchend']) {
  wrap.addEventListener(type, e => {
    if (mouseMode !== 'touchpad') return;
    e.stopImmediatePropagation();
    if (type !== 'touchstart') e.preventDefault();
  }, { capture: true, passive: type === 'touchstart' });
}

// ---- cursor: a tap re-centres the view (the terminal where it fits the window, else the
//      cursor); a double tap switches "follow" mode on / off (green): the view keeps the cursor
//      centred on every move. Press it and drag the same finger (or mouse) = arrow keys, one per
//      cell moved in that direction, until released; the cursor stays centred meanwhile.

let lastCursorTap = 0;

function setFollowMode(on) {
  followMode = on;
  localStorage.webtermFollow = on ? '1' : '';
  cursorBtn.classList.toggle('follow', on);
  if (on) queueFollow(true);
}

let cursorDrag = null;          // { id, x, y, x0, y0, moved } while held

cursorBtn.addEventListener('pointerdown', e => {
  e.preventDefault();           // keep focus (and the soft keyboard) on the terminal
  cursorBtn.setPointerCapture(e.pointerId);   // keep getting moves when the finger leaves the button
  cursorDrag = { id: e.pointerId, x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, moved: false };
  cursorBtn.classList.add('on');
});

cursorBtn.addEventListener('pointermove', e => {
  if (!cursorDrag || e.pointerId !== cursorDrag.id) return;
  if (!cursorDrag.moved) {
    if (Math.hypot(e.clientX - cursorDrag.x0, e.clientY - cursorDrag.y0) < 8) return;   // still a tap
    cursorDrag.moved = true;
  }
  // the finger points where the cursor should go: finger up = cursor up
  const opposite = { up: 'down', down: 'up', left: 'right', right: 'left' };
  dragSteps(cursorDrag, e.clientX, e.clientY, dir => arrowKey(opposite[dir]));
});

cursorBtn.addEventListener('pointerup', () => {
  if (!cursorDrag || cursorDrag.moved) return;
  const now = Date.now();
  if (now - lastCursorTap < 350) {   // second tap: follow mode on / off
    lastCursorTap = 0;
    setFollowMode(!followMode);
  } else {                      // a tap: re-centre
    lastCursorTap = now;
    queueFollow(true);
  }
});

for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
  cursorBtn.addEventListener(type, () => {
    cursorDrag = null;
    cursorBtn.classList.remove('on');
  });
}

// ---- zoom: tap = next of ZOOM_STEPS; press and move up / down = zoom smoothly (up = bigger);
//      press and hold still (0.5 s) = type a value. Values are what you see: own zoom x the
//      browser's pinch zoom.

let zoomHold = null;            // hold timer, or 'asked' once the prompt was shown
let zoomDrag = null;            // { id, y, mag, moved } while pressed
let zoomFrame = 0;

function zoomEnd() {
  zoomBtn.classList.remove('on');
  zoomDrag = null;
  if (zoomHold !== 'asked') clearTimeout(zoomHold);
}

zoomBtn.addEventListener('pointerdown', e => {
  e.preventDefault();           // keep focus (and the soft keyboard) on the terminal
  zoomBtn.setPointerCapture(e.pointerId);
  zoomBtn.classList.add('on');
  zoomDrag = { id: e.pointerId, y: e.clientY, mag, moved: false };
  zoomHold = setTimeout(() => {
    zoomHold = 'asked';
    zoomBtn.classList.remove('on');
    zoomDrag = null;
    ask('Zoom (%):', Math.round(mag * pinchScale() * 100), n => setMag(n / 100 / pinchScale()));
  }, 500);
});

zoomBtn.addEventListener('pointermove', e => {
  if (!zoomDrag || e.pointerId !== zoomDrag.id) return;
  const dy = zoomDrag.y - e.clientY;   // > 0: moved up
  if (!zoomDrag.moved) {
    if (Math.abs(dy) < 8) return;
    zoomDrag.moved = true;
    clearTimeout(zoomHold);     // a drag, not a hold
    zoomHold = null;
  }
  // x2 per 150 px (times the button scale, so it feels the same at any page zoom)
  const m = zoomDrag.mag * Math.pow(2, dy / (150 * zoom));
  cancelAnimationFrame(zoomFrame);   // at most one font change per frame
  zoomFrame = requestAnimationFrame(() => setMag(m));
});

zoomBtn.addEventListener('pointerup', () => {
  const tap = zoomDrag && !zoomDrag.moved && zoomHold !== 'asked';
  zoomEnd();
  zoomHold = null;
  if (!tap) return;
  const seen = mag * pinchScale();
  setMag((ZOOM_STEPS.find(z => z > seen + 0.01) || ZOOM_STEPS[0]) / pinchScale());
});

zoomBtn.addEventListener('pointercancel', () => {
  zoomEnd();
  zoomHold = null;
});

// ---- size: tap = type "cols x rows"; tells the current size and proposes the one that fits
//      the browser window. Rows "fit" = follow the window height; one number = cols only.

// cols x rows that fit the whole browser window (margins not counted) at the current zoom
function windowFit() {
  const cell = term._core?._renderService?.dimensions?.css?.cell;
  if (!cell || !cell.width) return null;
  return Math.floor(wrap.clientWidth / cell.width) + 'x' + Math.floor(wrap.clientHeight / cell.height);
}

sizeBtn.addEventListener('pointerdown', e => e.preventDefault());   // focus stays on the terminal
sizeBtn.addEventListener('pointerup', () => {
  const fits = windowFit();
  const s = prompt(
    `Current size: ${cols}x${term.rows}` + (fixedRows ? '' : ' (rows follow the window height)') +
    (fits ? `\nFits the browser window: ${fits}` : '') +
    '\n\nEnter cols x rows (rows "fit" = follow the window height; one number = cols only):',
    fits || cols + 'x' + (fixedRows || 'fit'));
  term.focus();
  if (s === null || !s.trim()) return;
  const m = s.trim().match(/^(\d+)?\s*(?:[x×*,\s]\s*(\d+|fit)?)?$/i);
  if (!m || (!m[1] && !m[2])) return;
  const rows = m[2] === undefined ? fixedRows : /fit/i.test(m[2]) ? 0 : +m[2];
  setSize(m[1] ? +m[1] : cols, rows);
});

// ============================================================================== touch gestures

// ---- one-finger vertical swipe = mouse wheel for full-screen apps (mouse mode on, or the
//      alternate screen: vim, less, htop, mc, ...), so they scroll the app instead of the
//      empty scrollback. Horizontal swipes pan the view natively.

let swipe = null;

wrap.addEventListener('touchstart', e => {
  const t = e.touches[0];
  swipe = e.touches.length === 1 ? { x: t.clientX, y: t.clientY, lastY: t.clientY, dir: null } : null;
}, { capture: true, passive: true });

wrap.addEventListener('touchmove', e => {
  if (!swipe || !(mouseOn() || altScreen())) return;
  const t = e.touches[0];
  if (!swipe.dir) {
    const dx = Math.abs(t.clientX - swipe.x);
    const dy = Math.abs(t.clientY - swipe.y);
    if (dx < 8 && dy < 8) return;
    swipe.dir = dy > dx ? 'v' : 'h';
  }
  if (swipe.dir !== 'v') return;   // horizontal: let the browser pan
  e.preventDefault();
  e.stopPropagation();          // keep xterm's own touch-scroll out of it
  const cell = term.element.clientHeight / term.rows;
  let moved = swipe.lastY - t.clientY;   // finger up => content scrolls down
  while (Math.abs(moved) >= cell) {
    const step = Math.sign(moved);
    term.element.dispatchEvent(new WheelEvent('wheel', {
      deltaY: step, deltaMode: WheelEvent.DOM_DELTA_LINE,
      clientX: t.clientX, clientY: t.clientY, bubbles: true, cancelable: true,
    }));
    moved -= step * cell;
    swipe.lastY -= step * cell;
  }
}, { capture: true, passive: false });

wrap.addEventListener('touchend', () => { swipe = null; }, { capture: true });

// ---- two-finger pinch = zoom (buttons keep their size), on browsers that let the page block
//      pinch zoom; elsewhere the browser's own zoom is used (see layout)

let pinch = null;
const fingerGap = t => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);

wrap.addEventListener('touchstart', e => {
  if (e.touches.length === 2) pinch = { gap: fingerGap(e.touches), mag };
}, { capture: true, passive: true });

wrap.addEventListener('touchmove', e => {
  if (!pinch || e.touches.length !== 2) return;
  if (pinchScale() !== 1) {     // the browser zooms: let it
    setMag(pinch.mag);
    pinch = null;
    return;
  }
  e.preventDefault();
  e.stopPropagation();
  setMag(pinch.mag * fingerGap(e.touches) / pinch.gap);
}, { capture: true, passive: false });

wrap.addEventListener('touchend', e => {
  if (e.touches.length < 2) pinch = null;
}, { capture: true });

// Anywhere else (buttons, gaps): a second finger never zooms the page.
document.addEventListener('touchmove', e => {
  if (e.touches.length > 1) e.preventDefault();
}, { passive: false });
document.addEventListener('gesturestart', e => e.preventDefault());   // Safari

// ============================================================================== sizing and layout

function setMag(m) {
  m = Math.max(0.1, Math.min(4, Math.round(m * 100) / 100));   // 10% .. 400%
  if (m === mag) return;
  mag = m;
  localStorage.webtermMag = m;
  term.options.fontSize = termFont();
  labels();
  queueFollow(true);
}

function setSize(c, r) {        // r = 0: rows fit the screen height
  cols = Math.max(20, Math.min(1000, Math.round(c)));
  fixedRows = r && Math.max(5, Math.min(500, Math.round(r)));
  localStorage.webtermCols = cols;
  localStorage.webtermRows = fixedRows || '';
  refit();
  queueFollow(true);            // centre the terminal if it fits the window, else the cursor
}

function labels() {
  sizeBtn.textContent = cols + '×' + term.rows;
  // what you see: own zoom x the browser's pinch zoom
  zoomBtn.textContent = Math.round(mag * pinchScale() * 100) + '%';
}

// Applies cols and rows (fixed, or what fits the height inside the margins at 100% zoom).
function refit() {
  const cs = getComputedStyle(wrap);
  const inner = wrap.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const cellH = term._core?._renderService?.dimensions?.css?.cell?.height;   // mag times taller
  const proposed = fit.proposeDimensions();
  const fitRows = cellH ? Math.floor(inner * mag / cellH) : proposed && proposed.rows;
  const rows = fixedRows || Math.max(5, fitRows || 24);
  term.resize(cols, rows);
  labels();
  recenterPending();
  fetch('resize?t=' + TOKEN, { method: 'POST', body: JSON.stringify({ cols, rows }) }).catch(() => {});
}

// Pins the terminal and the buttons to the *visible* screen (visualViewport), so they stay put
// when the soft keyboard opens or the browser scrolls the page.
let lastH = 0;
let refitTimer = 0;

function layout() {
  recenterPending();
  labels();                     // the zoom label follows the browser's pinch zoom
  if (applyZoom()) {            // page zoom changed: new font, refit
    term.options.fontSize = termFont();
    lastH = 0;
  }
  const h = vv ? vv.height : innerHeight;
  const w = vv ? vv.width : innerWidth;
  const top = vv ? vv.offsetTop : 0;
  const left = vv ? vv.offsetLeft : 0;

  // While pinch-zoomed the terminal stays where it is (the browser magnifies and pans it)
  // and is not refit.
  if (pinchScale() < 1.01) {
    Object.assign(main.style, {
      left: left + 'px', width: w + 'px', right: 'auto', top: top + 'px', height: h + 'px',
    });
    wrap.style.padding = `${Math.round(h * MARGIN)}px ${Math.round(w * MARGIN)}px`;
    if (h !== lastH) {
      lastH = h;
      clearTimeout(refitTimer);
      refitTimer = setTimeout(refit, 100);
    }
  }

  // buttons in a row, centred at the bottom
  const gap = 8 * zoom;
  const total = buttons.reduce((t, b) => t + b.offsetWidth, 0) + gap * (buttons.length - 1);
  let x = left + (w - total) / 2;
  for (const b of buttons) {
    b.style.left = x + 'px';
    b.style.top = (top + h - b.offsetHeight - gap) + 'px';
    x += b.offsetWidth + gap;
  }
  kbdBtn.classList.toggle('on', kbdOpen());
}

for (const target of [window, vv].filter(Boolean)) {
  target.addEventListener('resize', layout);
  target.addEventListener('scroll', layout);
}

// ============================================================================== start

setMouseMode(mouseMode);
setFollowMode(followMode);
layout();
connect();
term.focus();
