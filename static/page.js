// The page: choose a photo, show the corners, let the user drag them, show the scan.
// All image processing happens on the server, in scanner.py.

const $ = (id) => document.getElementById(id);

let file = null;       // the photo as the user gave it
let paper = [];        // the corners of the paper: four [x, y] pairs from 0 to 1, clockwise
let size = '';         // the chosen size, or '' for free size
let frame = null;      // the part of the paper to keep when a size is chosen
let style = 'bw';
let lastRequest = 0;   // the number of the newest request

/** Shows one sentence to the user. Kinds: info, warning, error. */
function say(text, kind = 'info') {
  $('message').textContent = text;
  $('message').className = kind;
  $('message').hidden = !text;
}

async function send(address, fields) {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  let response;
  try {
    response = await fetch(address, { method: 'POST', body: form });
  } catch {
    throw new Error('The server does not answer. Is app.py still running?');
  }
  const answer = await response.json().catch(() => ({ error: 'The server had a problem.' }));
  if (!response.ok) throw new Error(answer.error);
  return answer;
}

function showSteps(steps) {
  for (const [name, picture] of Object.entries(steps)) {
    document.querySelector(`[data-step="${name}"]`).src = picture;
  }
}

/** Steps 1 to 3: the server looks for the paper. Then the first scan is made. */
async function openPhoto(newFile) {
  const request = ++lastRequest;
  say('Looking for the paper…');
  try {
    const answer = await send('/api/find', { photo: newFile });
    if (request !== lastRequest) return; // the user already chose another photo
    file = newFile;
    paper = answer.corners;
    $('photo-image').src = answer.photo;
    await $('photo-image').decode(); // the size of the photo is needed for the frame
    if (request !== lastRequest) return;
    showSteps(answer.steps);
    $('work').hidden = false;
    fitFrame();
    drawCorners();
    if (answer.found) say('Paper found. Check the corners.');
    else say('I could not find the paper. Drag the four corners to it.', 'warning');
    await makeScan();
  } catch (error) {
    if (request === lastRequest) say(error.message, 'error');
  }
}

/** Steps 4 to 6: the server makes the scan from the corners. */
async function makeScan() {
  const request = ++lastRequest;
  $('scan').classList.add('busy');
  try {
    const answer = await send('/api/scan', {
      photo: file, corners: JSON.stringify(corners()), style, ratio: ratio() ?? '',
    });
    if (request !== lastRequest) return; // a newer scan is on its way
    $('scan-image').src = answer.png;
    $('scan-size').textContent = `Size: ${answer.width} × ${answer.height} pixels`;
    $('save-png').href = answer.png;
    $('save-pdf').href = answer.pdf;
    showSteps(answer.steps);
    if ($('message').className === 'error') say('');
  } catch (error) {
    if (request === lastRequest) say(error.message, 'error');
  } finally {
    if (request === lastRequest) $('scan').classList.remove('busy');
  }
}

// ---------------------------------------------------------------- corners and size
//
// Free size: the four handles are the corners of the paper.
// Fixed size: the handles are the corners of a frame that lies on the paper. The frame is saved in
// "page" numbers, from 0 to 1 on the flat paper. toPhoto and toPage translate between page and photo.

const HINTS = {
  free: 'Drag a corner if it is not in the right place.',
  fixed: 'Drag the frame to move it. Drag a corner to change how big it is.',
};
const SMALLEST = 0.15; // the frame cannot be smaller than 15% of the page

/** True if the corners make a simple shape and go clockwise. */
function isShape(points) {
  return points.every(([x, y], i) => {
    const [bx, by] = points[(i + 1) % 4];
    const [cx, cy] = points[(i + 2) % 4];
    return (bx - x) * (cy - by) - (by - y) * (cx - bx) > 0.0005;
  });
}

/** The 3 x 3 perspective matrix that puts a square page (0 to 1) onto the paper in the photo. */
function pageMatrix([[x0, y0], [x1, y1], [x2, y2], [x3, y3]]) {
  const [ax, ay, bx, by] = [x1 - x2, y1 - y2, x3 - x2, y3 - y2];
  const [sx, sy] = [x0 - x1 + x2 - x3, y0 - y1 + y2 - y3];
  const all = ax * by - bx * ay;
  const g = (sx * by - bx * sy) / all;
  const h = (ax * sy - sx * ay) / all;
  return [x1 - x0 + g * x1, x3 - x0 + h * x3, x0, y1 - y0 + g * y1, y3 - y0 + h * y3, y0, g, h, 1];
}

function apply([a, b, c, d, e, f, g, h, i], x, y) {
  const w = g * x + h * y + i;
  return [(a * x + b * y + c) / w, (d * x + e * y + f) / w];
}

const toPhoto = (x, y) => apply(pageMatrix(paper), x, y);

function toPage(x, y) {
  const [a, b, c, d, e, f, g, h, i] = pageMatrix(paper);
  // The inverse matrix. The common factor is not needed: it disappears in the division by w.
  return apply([e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f,
    d * h - e * g, b * g - a * h, a * e - b * d], x, y);
}

/** Width divided by height of the flat paper. The server measures it in the same way, in scanner.py. */
function paperRatio() {
  const { naturalWidth: width, naturalHeight: height } = $('photo-image');
  const side = (i, j) => Math.hypot((paper[i][0] - paper[j][0]) * width, (paper[i][1] - paper[j][1]) * height);
  return Math.max(side(0, 1), side(3, 2)) / Math.max(side(0, 3), side(1, 2));
}

/** The chosen size as a number, or null for free size. A4 follows the paper: standing or lying. */
function ratio() {
  if (!size) return null;
  if (size === 'a4') return paperRatio() > 1 ? Math.SQRT2 : 1 / Math.SQRT2;
  const [width, height = 1] = size.split('/').map(Number);
  return width / height;
}

/** Put the biggest frame of the chosen size in the middle of the paper. */
function fitFrame() {
  if (!size) return;
  const shape = ratio() / paperRatio(); // width divided by height, in page numbers
  const [w, h] = shape > 1 ? [1, 1 / shape] : [shape, 1];
  frame = { x: (1 - w) / 2, y: (1 - h) / 2, w, h };
}

/** The four points that the user sees, and that the server receives. */
function corners() {
  if (!size) return paper;
  const { x, y, w, h } = frame;
  return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]].map(([u, v]) => toPhoto(u, v).map((value) => limit(value)));
}

const limit = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));

function moveCorner(number, x, y) {
  if (!size) {
    paper[number] = [limit(x), limit(y)];
  } else {
    // The opposite corner stays in its place, and the shape stays the same.
    const [u, v] = toPage(x, y);
    const right = number === 1 || number === 2;
    const down = number > 1;
    const [oldX, oldY] = [right ? frame.x : frame.x + frame.w, down ? frame.y : frame.y + frame.h];
    const shape = frame.w / frame.h;
    const most = Math.min(right ? 1 - oldX : oldX, (down ? 1 - oldY : oldY) * shape);
    const wanted = Math.max(right ? u - oldX : oldX - u, (down ? v - oldY : oldY - v) * shape);
    const w = limit(wanted, Math.min(most, SMALLEST * Math.max(1, shape)), most);
    const h = w / shape;
    frame = { x: right ? oldX : oldX - w, y: down ? oldY : oldY - h, w, h };
  }
  drawCorners();
}

function moveFrame(x, y) {
  frame.x = limit(x, 0, 1 - frame.w);
  frame.y = limit(y, 0, 1 - frame.h);
  drawCorners();
}

/** Where the mouse or finger is, as a part of the photo from 0 to 1. */
function place(event) {
  const box = $('photo-image').getBoundingClientRect();
  return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height];
}

/** Calls onMove while the user drags the element, and makes a new scan at the end. */
function draggable(element, onStart, onMove) {
  element.addEventListener('pointerdown', (event) => {
    event.preventDefault();
    element.setPointerCapture(event.pointerId); // keep following, also outside the photo
    onStart(event);
  });
  element.addEventListener('pointermove', (event) => {
    if (element.hasPointerCapture(event.pointerId)) onMove(event);
  });
  element.addEventListener('pointerup', makeScan);
}

const handles = [0, 1, 2, 3].map((number) => {
  const handle = document.createElement('button');
  handle.type = 'button';
  handle.className = 'corner';
  handle.setAttribute('aria-label', `Corner ${number + 1}. Move it with the arrow keys.`);
  $('photo').append(handle);
  draggable(handle, () => handle.focus(), (event) => moveCorner(number, ...place(event)));
  handle.addEventListener('keydown', (event) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!step) return;
    event.preventDefault();
    const [x, y] = corners()[number];
    moveCorner(number, x + step[0] * 0.005, y + step[1] * 0.005);
  });
  handle.addEventListener('keyup', (event) => { if (event.key.startsWith('Arrow')) makeScan(); });
  return handle;
});

let grab = [0, 0]; // where inside the frame the user took it
draggable($('shape'), (event) => {
  if (!size) return;
  const [u, v] = toPage(...place(event));
  grab = [u - frame.x, v - frame.y];
}, (event) => {
  if (!size) return;
  const [u, v] = toPage(...place(event));
  moveFrame(u - grab[0], v - grab[1]);
});

function drawCorners() {
  const points = corners();
  points.forEach(([x, y], number) => {
    handles[number].style.left = `${x * 100}%`;
    handles[number].style.top = `${y * 100}%`;
  });
  const text = points.map(([x, y]) => `${x * 100},${y * 100}`);
  $('shape').setAttribute('points', text.join(' '));
  $('outside').setAttribute('d', `M0,0H100V100H0Z M${text.join('L')}Z`);
  $('photo').classList.toggle('fixed', Boolean(size));
  $('corner-hint').textContent = size ? HINTS.fixed : HINTS.free;
}

/** Choose a size: '' (free), 'a4', or a fraction such as '16/9'. */
function setSize(newSize) {
  if (newSize && !isShape(paper)) {
    say('Put the four corners on the paper first.', 'error');
    return false;
  }
  size = newSize;
  document.querySelectorAll('[data-ratio]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.ratio === size));
  fitFrame();
  drawCorners();
  return true;
}

// ---------------------------------------------------------------- buttons

$('choose').addEventListener('click', () => $('file').click());
$('file').addEventListener('change', () => {
  if ($('file').files[0]) openPhoto($('file').files[0]);
  $('file').value = ''; // so the same photo can be chosen again
});
document.querySelectorAll('[data-sample]').forEach((button) => button.addEventListener('click', async () => {
  const response = await fetch(`/samples/${button.dataset.sample}.jpg`);
  openPhoto(await response.blob());
}));
document.querySelectorAll('[data-style]').forEach((button) => button.addEventListener('click', () => {
  style = button.dataset.style;
  document.querySelectorAll('[data-style]').forEach((b) => b.setAttribute('aria-pressed', b === button));
  makeScan();
}));
document.querySelectorAll('[data-ratio]').forEach((button) => button.addEventListener('click', () => {
  if (setSize(button.dataset.ratio)) makeScan();
}));
$('turn').addEventListener('click', () => {
  // The last corner becomes the first one, so the page turns 90 degrees clockwise.
  paper.unshift(paper.pop());
  fitFrame();
  drawCorners();
  makeScan();
});

document.addEventListener('dragover', (event) => event.preventDefault());
document.addEventListener('drop', (event) => {
  event.preventDefault();
  if (event.dataTransfer.files[0]) openPhoto(event.dataTransfer.files[0]);
});

// ---------------------------------------------------------------- camera

$('camera').addEventListener('click', async () => {
  try {
    $('video').srcObject = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1920 }, height: { ideal: 1080 }, facingMode: 'environment' },
    });
    $('camera-window').showModal();
  } catch {
    say('The camera is not available. Allow it in the browser, or choose a photo.', 'error');
  }
});
$('shoot').addEventListener('click', () => {
  const canvas = document.createElement('canvas');
  canvas.width = $('video').videoWidth;
  canvas.height = $('video').videoHeight;
  if (!canvas.width) return; // the camera is still starting
  canvas.getContext('2d').drawImage($('video'), 0, 0);
  $('camera-window').close();
  canvas.toBlob(openPhoto, 'image/jpeg', 0.95);
});
$('close-camera').addEventListener('click', () => $('camera-window').close());
$('camera-window').addEventListener('close', () => {
  $('video').srcObject?.getTracks().forEach((track) => track.stop()); // the camera light goes off
  $('video').srcObject = null;
});
