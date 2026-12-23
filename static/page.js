// The page: choose a photo, show the corners, let the user drag them, show the scan.
// All image processing happens on the server, in scanner.py.

const $ = (id) => document.getElementById(id);

let file = null;       // the photo as the user gave it
let corners = [];      // four [x, y] pairs from 0 to 1, clockwise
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
    corners = answer.corners;
    $('photo-image').src = answer.photo;
    showSteps(answer.steps);
    $('work').hidden = false;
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
    const answer = await send('/api/scan', { photo: file, corners: JSON.stringify(corners), style });
    if (request !== lastRequest) return; // a newer scan is on its way
    $('scan-image').src = answer.png;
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

// ---------------------------------------------------------------- corners

const handles = [0, 1, 2, 3].map((number) => {
  const handle = document.createElement('button');
  handle.type = 'button';
  handle.className = 'corner';
  handle.setAttribute('aria-label', `Corner ${number + 1}. Move it with the arrow keys.`);
  $('photo').append(handle);

  const moveTo = (x, y) => {
    corners[number] = [Math.min(1, Math.max(0, x)), Math.min(1, Math.max(0, y))];
    drawCorners();
  };
  handle.addEventListener('pointerdown', (event) => {
    event.preventDefault();
    handle.focus();
    handle.setPointerCapture(event.pointerId); // keep following, also outside the photo
  });
  handle.addEventListener('pointermove', (event) => {
    if (!handle.hasPointerCapture(event.pointerId)) return;
    const box = $('photo-image').getBoundingClientRect();
    moveTo((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  });
  handle.addEventListener('pointerup', makeScan);
  handle.addEventListener('keydown', (event) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!step) return;
    event.preventDefault();
    const [x, y] = corners[number];
    moveTo(x + step[0] * 0.005, y + step[1] * 0.005);
  });
  handle.addEventListener('keyup', (event) => { if (event.key.startsWith('Arrow')) makeScan(); });
  return handle;
});

function drawCorners() {
  corners.forEach(([x, y], number) => {
    handles[number].style.left = `${x * 100}%`;
    handles[number].style.top = `${y * 100}%`;
  });
  $('shape').setAttribute('points', corners.map(([x, y]) => `${x * 100},${y * 100}`).join(' '));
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
$('turn').addEventListener('click', () => {
  // The last corner becomes the first one, so the page turns 90 degrees clockwise.
  corners.unshift(corners.pop());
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
