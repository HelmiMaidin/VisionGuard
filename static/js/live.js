"use strict";

// Live View receives JPEG frames already annotated by OpenCV + YOLOv8.
const videoPanel = document.querySelector('#sample-video-panel');
const videoImage = document.querySelector('#sample-video-feed');
const videoPlaceholder = document.querySelector('#sample-video-placeholder');
const placeholderDescription = videoPlaceholder.querySelector('p');
const placeholderInstructions = placeholderDescription?.innerHTML; // Trusted static template text.
const videoMessage = document.querySelector('#video-feedback');
const startVideoButton = document.querySelector('#start-video');
const playbackStatus = document.querySelector('#video-playback-status');
const aiStatus = document.querySelector('#video-ai-status');
const trackingStatus = document.querySelector('#video-tracking-status');
const lowLightSelect = document.querySelector('#low-light-mode');
const lowLightStatus = document.querySelector('#video-low-light-status');
const lowLightFeedback = document.querySelector('#low-light-feedback');
let sourceName = videoPanel.dataset.sourceName || 'Video Source';
let fileSource = videoPanel.dataset.fileSource === 'true';
let sourceRevision = Number.isSafeInteger(Number(videoPanel.dataset.sourceRevision)) ? Number(videoPanel.dataset.sourceRevision) : null;
let stopRequest = null;
let videoRequest = null;
let playbackGeneration = 0;
let playingSample = false;
let statusPoll = null;
const statusPollInterval = Math.max(1000, Number(videoPanel.dataset.statusPollInterval) || 2000);
// Three bounded signatures avoid replacing unchanged event-table DOM every poll.
const eventSignatures = new Map();
function eventsChanged(kind, events) {
  const signature = JSON.stringify(events);
  if (eventSignatures.get(kind) === signature) return false;
  eventSignatures.set(kind, signature);
  return true;
}
let confirmedLowLightMode = lowLightSelect?.value || 'auto';
const zoneEditor = window.ZoneEditor ? new window.ZoneEditor(videoPanel, videoImage) : null;
const cameraSelector = new window.CameraSelector(videoPanel);
videoPanel.addEventListener('zone-status', event => displayIntrusionStatus(event.detail));

function updateSourceInfo(data) {
  if (Number.isSafeInteger(data.source_revision)) sourceRevision = data.source_revision;
  if (data.source) {
    sourceName = data.source;
    videoPanel.dataset.sourceName = sourceName;
    for (const [selector, text] of [['#video-source-name', sourceName], ['#live-camera-heading', 'Live View · ' + sourceName],
      ['#video-source-badge', sourceName.toUpperCase() + ' · YOLOv8'], ['#camera-source-description', 'CAM 01 / ' + sourceName]]) {
      const node = document.querySelector(selector); if (node) node.textContent = text;
    }
    const stage = videoImage.parentElement;
    if (stage?.dataset) stage.dataset.cameraLabel = 'CAM 01 / ' + sourceName.toUpperCase();
    const heading = videoPlaceholder.querySelector?.('h3');
    if (heading && (!playingSample || !videoImage.hidden)) heading.textContent = 'YOLOv8 · ' + sourceName;
  }
  if (Object.hasOwn(data, 'camera_index')) {
    fileSource = data.camera_index === null && data.source === 'Sample Video';
    videoPanel.dataset.fileSource = String(fileSource);
  }
}
function showProcessedPreview() {
  if (!playingSample) return;
  videoImage.hidden = false;
  videoPlaceholder.hidden = true;
  playbackStatus.textContent = 'Running';
  document.querySelector('#video-camera-status').textContent = 'Connected';
  aiStatus.textContent = 'YOLOv8 Active';
}
function displayVideoStatus(data) {
  updateSourceInfo(data);
  if (data.source) document.querySelector('#video-source-name').textContent = data.source;
  document.querySelector('#video-camera-status').textContent = data.camera === 'connected' ? 'Connected' : data.camera === 'waiting' ? 'Waiting' : 'Not Connected';
  document.querySelector('#video-resolution').textContent = data.resolution || '—';
  document.querySelector('#video-fps').textContent = data.fps || '—';
  const states = { not_started: 'Not Started', ready: 'YOLOv8 Ready', active: 'YOLOv8 Active', error: 'YOLOv8 Error' };
  aiStatus.textContent = states[data.ai] || 'Unknown';
  const trackingStates = { not_started: 'Not Started', ready: 'Starting', active: `Active · ${data.tracker || 'BoT-SORT'}`, error: 'Error · Detection Only' };
  if (trackingStatus) trackingStatus.textContent = trackingStates[data.tracking] || 'Not Started';
  const reidStatus = document.querySelector('#video-reid-status');
  if (reidStatus) reidStatus.textContent = { active: 'Active · Native YOLO Features', not_started: 'Ready · Native YOLO Features', waiting_for_detections: 'Waiting for Detections', unavailable: 'Unavailable · Motion Tracking Only' }[data.reid] || 'Not Started';
  displayLowLightStatus(data);
  displayIntrusionStatus(data);
}
function displayIntrusionStatus(data) {
  if (zoneEditor && typeof data.zone_revision === 'number' && data.zone_revision < zoneEditor.revision) return;
  zoneEditor?.update(data);
  displayIntrusionDebug(data);
  const monitoring = document.querySelector('#video-behaviour-status');
  if (!monitoring || !data.behaviour_monitoring) return;
  const modes = { stopped: 'Stopped', active: 'Active · Intrusion, Loitering & Movement', error: 'Error · Detection Continues', waiting_for_tracking: 'Waiting for Tracking', not_started: 'Not Started' };
  monitoring.textContent = modes[data.behaviour_monitoring] || 'Unknown';
  const status = document.querySelector('#video-intrusion-status');
  const active = data.intrusion_status === 'intrusion_detected';
  const states = { stopped: 'Stopped', normal: 'Normal', intrusion_detected: 'INTRUSION DETECTED', unavailable: 'Unavailable', not_started: 'Not Started' };
  status.textContent = states[data.intrusion_status] || 'Unknown';
  status.dataset.intrusionActive = String(active);
  document.querySelector('#video-intrusion-ids').textContent = data.intrusion_person_ids?.join(', ') || '—';
  document.querySelector('#intrusion-feedback').textContent = data.intrusion_message || (active
    ? 'A tracked person is inside the restricted zone. Staying inside does not create repeated entry events.'
    : data.behaviour_monitoring === 'active' ? 'No tracked person is currently visible inside the restricted zone.'
    : data.zone_configuring ? 'Monitoring paused for restricted-zone setup.'
    : !data.monitoring_enabled ? 'Preview only. Save a restricted zone, then click Start Monitoring.'
    : 'Intrusion monitoring needs a running video and working tracking IDs.');
  if (Array.isArray(data.intrusion_events)) renderIntrusionEvents(data.intrusion_events);
  displayLoiteringStatus(data);
  displayMovementStatus(data);
}
function displayIntrusionDebug(data) {
  const output = document.querySelector('#intrusion-debug');
  if (!output || !data.intrusion_debug || output.closest('details')?.open === false) return;
  const debug = data.intrusion_debug;
  const values = list => list ? list.map(value => Number(value).toFixed(3)).join(', ') : 'Not set';
  const lines = [
    `Monitoring: ${debug.monitoring_enabled ? 'ON' : 'OFF'}; setup: ${debug.zone_configuring ? 'ON' : 'OFF'}.`,
    `Saved zone [left, top, right, bottom], normalized: ${values(debug.zone_normalized)}.`,
  ];
  const bounds = zoneEditor?.imageBounds();
  if (bounds) lines.push(`Displayed video: ${bounds.width.toFixed(1)} × ${bounds.height.toFixed(1)} CSS pixels; empty margins excluded.`);
  if (!debug.sessions?.length) lines.push('No active camera stream.');
  for (const session of debug.sessions || []) {
    lines.push(`OpenCV frame: ${session.frame ? session.frame.width + ' × ' + session.frame.height : 'Waiting'}; tracker: ${session.tracking_available ? 'AVAILABLE' : 'UNAVAILABLE'}.`);
    lines.push(`Zone in frame pixels: ${values(session.zone_pixels)}.`);
    if (Array.isArray(session.zone_polygon)) lines.push(`Polygon: ${session.zone_polygon.map(point => '[' + values(point) + ']').join(' → ')}; boundary is inside.`);
    if (!session.people.length) lines.push('No person detections reaching intrusion on the latest frame.');
    for (const person of session.people) {
      const confidence = person.confidence == null ? 'N/A' : (person.confidence * 100).toFixed(0) + '%';
      lines.push(`Person ID ${person.person_id ?? 'MISSING / INVALID (skipped)'}: box ${values(person.bounding_box)}; bottom-centre X/Y ${values(person.bottom_centre)}; ${person.inside == null ? 'NOT EVALUATED' : person.inside ? 'INSIDE' : 'OUTSIDE'}; confidence ${confidence}.`);
      lines.push(`Polygon result: ${person.polygon_result ?? 'N/A'}; action: ${person.action || 'observed'}; entry suppressed while already inside: ${person.suppressed_by_state ? 'YES' : 'NO'}.${person.skipped_reason ? ' Reason: ' + person.skipped_reason : ''}`);
    }
    if (session.last_intrusion) {
      const event = session.last_intrusion;
      lines.push(`Last intrusion: ID ${event.person_id}; event ${event.event_id}; storage at creation: ${event.storage} (saved includes its linked alert).`);
    }
    if (session.error) lines.push(session.error);
  }
  const text = lines.join('\n');
  if (output.dataset.signature === text) return;
  output.dataset.signature = text;
  output.replaceChildren();
  for (const line of lines) {
    const span = document.createElement('span');
    span.textContent = line;
    output.append(span, document.createElement('br'));
  }
}
function displayMovementStatus(data) {
  if (!data.movement_detection) return;
  const modes = { stopped: 'Stopped', active: 'Active', error: 'Error', waiting_for_tracking: 'Waiting for Tracking' };
  document.querySelector('#video-movement-detection').textContent = modes[data.movement_detection] || 'Not Started';
  if (data.movement_threshold != null) document.querySelector('#video-movement-threshold').textContent = `${data.movement_threshold} px/s`;
  const status = document.querySelector('#video-movement-status');
  status.textContent = { detected: 'UNUSUAL MOVEMENT DETECTED', normal: 'Normal', stopped: 'Stopped', unavailable: 'Unavailable' }[data.movement_status] || 'Not Started';
  status.dataset.detected = String(data.movement_status === 'detected');
  document.querySelector('#video-movement-ids').textContent = data.movement_person_ids?.join(', ') || '—';
  document.querySelector('#movement-feedback').textContent = data.movement_message || (data.movement_detection === 'stopped'
    ? 'Movement monitoring stopped. Start Monitoring after saving a zone.'
    : 'Person movement across the full image: consecutive fast readings confirm one event; sustained normal movement resets it. Pixels per second, not real-world speed.');
  document.querySelector('#movement-people').textContent = data.movement_people?.length
    ? data.movement_people.map(person => `Person ID ${person.person_id} · ${person.movement_speed == null ? 'Measuring' : Number(person.movement_speed).toFixed(1) + ' px/s'} · ${person.unusual ? 'UNUSUAL MOVEMENT' : 'Normal'}`).join(' | ')
    : 'No movement readings yet.';
  if (Array.isArray(data.movement_events) && eventsChanged('movement', data.movement_events)) {
    const body = document.querySelector('#movement-event-rows'); body.replaceChildren();
    for (const event of data.movement_events.length ? data.movement_events : [null]) {
      const row = document.createElement('tr');
      const values = event ? [new Date(event.timestamp).toLocaleString(), event.person_id, event.event_type, `${event.movement_speed} px/s`, event.camera, event.status.replaceAll('_', ' ')] : ['No unusual movement events in server memory.'];
      for (const value of values) { const cell = document.createElement('td'); cell.textContent = value; if (!event) cell.colSpan = 6; row.append(cell); }
      body.append(row);
    }
  }
}
function displayLoiteringStatus(data) {
  if (!data.loitering_detection) return;
  const states = { stopped: 'Stopped', active: 'Active', error: 'Error', waiting_for_tracking: 'Waiting for Tracking' };
  document.querySelector('#video-loitering-detection').textContent = states[data.loitering_detection] || 'Not Started';
  document.querySelector('#video-loitering-threshold').textContent = `${data.loitering_threshold ?? '—'} seconds`;
  document.querySelector('#video-monitored-people').textContent = data.people_currently_monitored || 0;
  const status = document.querySelector('#video-loitering-status');
  status.textContent = { detected: 'LOITERING DETECTED', normal: 'Normal', stopped: 'Stopped', unavailable: 'Unavailable' }[data.loitering_status] || 'Not Started';
  status.dataset.detected = String(data.loitering_status === 'detected');
  document.querySelector('#video-loitering-ids').textContent = data.loitering_person_ids?.join(', ') || '—';
  document.querySelector('#loitering-feedback').textContent = data.loitering_message || 'One loitering event per stay. Leaving the zone resets the timer.';
  document.querySelector('#loitering-dwell').textContent = data.loitering_people?.length
    ? data.loitering_people.map(person => `Person ID ${person.person_id} · Dwell: ${Number(person.dwell_seconds).toFixed(1)}s${person.loitering ? ' · LOITERING' : ''}`).join(' | ')
    : 'No tracked people currently monitored inside the zone.';
  if (Array.isArray(data.loitering_events) && eventsChanged('loitering', data.loitering_events)) {
    const body = document.querySelector('#loitering-event-rows'); body.replaceChildren();
    const rows = data.loitering_events.length ? data.loitering_events : [null];
    for (const event of rows) {
      const row = document.createElement('tr');
      const values = event ? [new Date(event.entry_time).toLocaleString(), new Date(event.detection_time).toLocaleString(), event.person_id, event.event_type, `${event.dwell_duration}s`, event.camera, event.status.replaceAll('_', ' ')] : ['No loitering events in server memory.'];
      for (const value of values) { const cell = document.createElement('td'); cell.textContent = value; if (!event) cell.colSpan = 7; row.append(cell); }
      body.append(row);
    }
  }
}
function renderIntrusionEvents(events) {
  if (!eventsChanged('intrusion', events)) return;
  const body = document.querySelector('#intrusion-event-rows');
  if (!body) return;
  body.replaceChildren();
  if (!events.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 5;
    cell.textContent = 'No intrusion events in server memory.';
    row.append(cell); body.append(row);
    return;
  }
  for (const event of events) {
    const row = document.createElement('tr');
    const values = [new Date(event.timestamp).toLocaleString(), event.person_id, event.event_type, event.camera, event.status.replaceAll('_', ' ')];
    for (const value of values) {
      const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
    }
    body.append(row);
  }
}
function displayLowLightStatus(data) {
  if (!lowLightSelect || !['auto', 'on', 'off'].includes(data.low_light_mode) || lowLightSelect.disabled) return;
  confirmedLowLightMode = data.low_light_mode;
  lowLightSelect.value = confirmedLowLightMode;
  document.querySelector('#video-low-light-mode').textContent = confirmedLowLightMode === 'auto' ? 'Auto' : confirmedLowLightMode === 'on' ? 'On' : 'Off';
  document.querySelector('#video-brightness').textContent = data.scene_brightness ?? '—';
  const states = { active: 'Active', off: 'Off', not_required: 'Not Required', waiting: data.scene_brightness == null ? 'Waiting for Frames' : 'Assessing Scene', fallback: 'Fallback · Normal Frame' };
  lowLightStatus.textContent = states[data.low_light] || 'Unknown';
  const descriptions = {
    auto: 'Auto checks original-frame brightness and adjusts enhancement without resetting tracking.',
    on: 'On enhances every frame before YOLO. Use Auto to avoid unnecessary brightening.',
    off: 'Off sends the normal camera frame to YOLO. Brightness is still measured.',
  };
  lowLightFeedback.textContent = data.low_light_message || `${descriptions[confirmedLowLightMode]} A normal webcam cannot see in complete darkness.`;
}
async function changeLowLightMode() {
  const mode = lowLightSelect.value;
  lowLightSelect.disabled = true;
  lowLightFeedback.textContent = 'Updating low-light mode…';
  try {
    const response = await fetch(videoPanel.dataset.lowLightUrl, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }), cache: 'no-store', signal: AbortSignal.timeout(10000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not change low-light mode.');
    lowLightSelect.disabled = false;
    displayLowLightStatus(data);
  } catch (error) {
    lowLightSelect.value = confirmedLowLightMode;
    lowLightFeedback.textContent = `Could not confirm the setting: ${error.message} Check Flask and refresh to see the current mode.`;
  } finally {
    lowLightSelect.disabled = false;
  }
}
lowLightSelect?.addEventListener('change', changeLowLightMode);
function stopSampleVideo(message = null) {
  if (message === null) message = fileSource ? 'Video stopped. Press Start Video to play again from the beginning.' : 'Camera stopped. Press Start Camera to reconnect.';
  playbackGeneration++;
  videoRequest?.abort(); // Intentional Stop/page-exit cancellation, not a startup failure.
  videoRequest = null;
  clearTimeout(statusPoll);
  statusPoll = null;
  playingSample = false;
  const debug = document.querySelector('#intrusion-debug');
  if (debug) { debug.textContent = 'Camera stopped. Start Camera to get fresh intrusion diagnostics.'; delete debug.dataset.signature; }
  videoImage.removeAttribute('src');
  videoImage.hidden = true;
  zoneEditor?.previewStopped();
  videoPlaceholder.hidden = false;
  const placeholderHeading = videoPlaceholder.querySelector('h3');
  if (placeholderHeading) placeholderHeading.textContent = 'YOLOv8 · ' + sourceName;
  if (placeholderDescription) placeholderDescription.innerHTML = placeholderInstructions;
  startVideoButton.disabled = false;
  startVideoButton.setAttribute('aria-pressed', 'false');
  cameraSelector.setLocked(false);
  playbackStatus.textContent = 'Stopped';
  if (lowLightStatus) lowLightStatus.textContent = 'Waiting for Frames';
  const brightness = document.querySelector('#video-brightness');
  if (brightness) brightness.textContent = '—';
  if (trackingStatus) trackingStatus.textContent = 'Stopped';
  const reid = document.querySelector('#video-reid-status');
  if (reid) reid.textContent = 'Ready · Native YOLO Features';
  displayLoiteringStatus({ loitering_detection: 'stopped', loitering_status: 'stopped',
    loitering_threshold: Number.parseFloat(document.querySelector('#video-loitering-threshold')?.textContent) || null,
    loitering_people: [], loitering_person_ids: [] });
  displayMovementStatus({ movement_detection: 'stopped', movement_status: 'stopped', movement_people: [], movement_person_ids: [] });
  const intrusionStatus = document.querySelector('#video-intrusion-status');
  if (intrusionStatus) {
    intrusionStatus.textContent = 'Stopped';
    intrusionStatus.dataset.intrusionActive = 'false';
    document.querySelector('#video-behaviour-status').textContent = 'Stopped';
    document.querySelector('#video-intrusion-ids').textContent = '—';
    document.querySelector('#intrusion-feedback').textContent = 'Monitoring stopped. Temporary events update while video runs.';
  }
  if (!fileSource) document.querySelector('#video-camera-status').textContent = 'Waiting';
  if (aiStatus.textContent === 'YOLOv8 Active') aiStatus.textContent = 'YOLOv8 Ready';
  videoMessage.textContent = message;
}
async function stopCamera(message = null) {
  if (stopRequest) return stopRequest;
  stopSampleVideo('Stopping camera and waiting for release…');
  playbackStatus.textContent = 'Stopping';
  cameraSelector.setLocked(true);
  startVideoButton.disabled = true;
  const button = document.querySelector('#stop-video'); button.disabled = true;
  let confirmed = false;
  stopRequest = (async () => {
    try {
      const response = await fetch(videoPanel.dataset.stopUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        body: JSON.stringify({ source_revision: sourceRevision ?? 0 }), signal: AbortSignal.timeout(15000)
      });
      const data = await response.json();
      updateSourceInfo(data);
      if (!response.ok) throw new Error(data.error || 'Could not confirm camera release.');
      updateSourceInfo(data); displayIntrusionStatus(data);
      confirmed = true;
      playbackStatus.textContent = 'Stopped';
      videoMessage.textContent = message || 'Camera stopped and released. Press Start Camera to reconnect.';
      return true;
    } catch (error) {
      // The stop response can fail or time out after the server has released the
      // capture. Read cached state before leaving Start Camera disabled.
      try {
        const statusResponse = await fetch(videoPanel.dataset.statusUrl, {
          cache: 'no-store', signal: AbortSignal.timeout(5000)
        });
        if (statusResponse.ok) {
          const status = await statusResponse.json();
          updateSourceInfo(status);
          if (status.stream_open === false) {
            confirmed = true;
            displayIntrusionStatus(status);
            playbackStatus.textContent = 'Stopped';
            videoMessage.textContent = 'Camera release confirmed. Press Start Camera to reconnect.';
            return true;
          }
        }
      } catch { /* Keep controls locked if camera release cannot be confirmed. */ }
      playbackStatus.textContent = 'Stop Not Confirmed';
      videoMessage.textContent = error.message + ' Press Stop Camera again before starting again.';
      return false;
    }
  })();
  try { return await stopRequest; }
  finally {
    stopRequest = null; button.disabled = false;
    startVideoButton.disabled = !confirmed;
    cameraSelector.setLocked(!confirmed);
    if (confirmed && cameraSelector.select.options.length <= 1) cameraSelector.refresh();
  }
}
async function checkStreamStatus(generation) {
  try {
    const response = await fetch(videoPanel.dataset.statusUrl, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
    if (!response.ok) throw new Error('Status unavailable');
    const data = await response.json();
    if (generation !== playbackGeneration) return;
    displayVideoStatus(data);
    if (data.camera === 'not_connected') {
      await stopCamera('Camera disconnected or unavailable. ' + (data.message || 'Check the USB connection and camera permission, then retry.'));
      document.querySelector('#video-camera-status').textContent = 'Disconnected';
      return;
    }
    if (data.stream_open === false && playingSample) {
      await stopCamera('Camera stopped. Press Start Camera to reconnect.');
      return;
    }
    if (data.ai === 'error') {
      await stopCamera(data.ai_message || 'YOLOv8 detection failed. Check the model and try again.');
      aiStatus.textContent = 'YOLOv8 Error';
      return;
    }
    if (playingSample && data.ai === 'active') {
      // Backend marks AI active only after it has encoded the first JPEG.
      // This also covers browsers that delay the MJPEG image load event.
      showProcessedPreview();
      videoMessage.textContent = data.tracking === 'error'
        ? (data.tracking_message || 'Tracker unavailable. Detection continues without tracking IDs.')
        : data.reid_message || `YOLOv8 Active · ${data.tracking === 'active' ? (data.tracker || 'BoT-SORT') + ' IDs, labels, and confidence scores' : 'starting tracker'} · ${fileSource ? 'sample video loops automatically' : sourceName + ' live feed'}.`;
    }
  } catch {
    if (generation !== playbackGeneration) return;
    await stopCamera('Cannot reach the video server. Check Flask is running, then retry Stop Camera.');
    aiStatus.textContent = 'Unavailable';
    return;
  }
  if (generation === playbackGeneration && playingSample) {
    statusPoll = setTimeout(() => checkStreamStatus(generation), statusPollInterval);
  }
}
async function startSampleVideo() {
  if (stopRequest || videoRequest || playingSample) { videoMessage.textContent = 'Stop the current camera and wait before starting another.'; return; }
  if (cameraSelector.busy) { videoMessage.textContent = 'Please wait for camera discovery to finish.'; return; }
  let selectedIndex;
  try { selectedIndex = cameraSelector.selectedIndex(); }
  catch (error) { videoMessage.textContent = error.message; return; }
  stopSampleVideo('Starting selected camera…');
  const generation = playbackGeneration;
  const controller = new AbortController();
  videoRequest = controller;
  const startupTimeoutMs = 120000; // Generous local-camera deadline; model is already prepared.
  const requestedAt = Date.now();
  let responseReceived = false;
  let timedOut = false;
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, startupTimeoutMs);
  startVideoButton.disabled = true;
  cameraSelector.setLocked(true);
  playbackStatus.textContent = 'Starting Camera…';
  document.querySelector('#video-camera-status').textContent = 'Starting…';
  try {
    const response = await fetch(videoPanel.dataset.startUrl, {
      method: 'POST', cache: 'no-store', signal: controller.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ camera_index: selectedIndex })
    });
    responseReceived = true;
    const data = await response.json().catch(error => {
      // Preserve cancellation so the catch below can explain its actual cause.
      if (controller.signal.aborted || error.name === 'AbortError') throw error;
      throw new Error(`Camera server returned HTTP ${response.status} without valid JSON. Check the Flask terminal for the startup error.`);
    });
    clearTimeout(timeout); // Only the startup request/body is subject to this deadline.
    if (generation !== playbackGeneration) return;
    if (!response.ok || data.success !== true) {
      updateSourceInfo(data);
      const failure = new Error(data.error || data.message || `Camera startup failed (HTTP ${response.status}).`);
      failure.aiError = data.ai === 'error';
      throw failure;
    }
    displayVideoStatus(data);
    playingSample = true;
    // Keep visible feedback until a real processed frame exists, not an empty grid.
    videoPlaceholder.hidden = false;
    videoImage.hidden = true;
    const heading = videoPlaceholder.querySelector('h3');
    if (heading) heading.textContent = 'Preparing camera preview…';
    if (placeholderDescription) placeholderDescription.textContent = 'Camera connected. Waiting for the first processed video frame; behaviour monitoring remains stopped.';
    startVideoButton.setAttribute('aria-pressed', 'true');
    videoMessage.textContent = 'Starting processed video… Waiting for YOLOv8 inference.';
    videoImage.src = videoPanel.dataset.feedUrl + '?play=' + Date.now()
      + (sourceRevision === null ? '' : '&source_revision=' + encodeURIComponent(sourceRevision));
    statusPoll = setTimeout(() => checkStreamStatus(generation), 1000);
  } catch (error) {
    if (generation !== playbackGeneration) return;
    // Classify BEFORE cleanup: cleanup intentionally aborts this controller too.
    const interrupted = controller.signal.aborted || error.name === 'AbortError';
    const elapsedSeconds = Math.round((Date.now() - requestedAt) / 1000);
    const message = timedOut
      ? 'Camera startup timed out after 120 seconds. Flask did not finish opening the selected camera. Check the Flask terminal and macOS camera permission before retrying; the server may still be finishing the previous request.'
      : interrupted
        ? `Camera startup request was interrupted after ${elapsedSeconds} seconds. Check the Flask terminal and connection, then retry Start Camera.`
        : error instanceof TypeError && !responseReceived
          ? 'Cannot reach the camera startup API. Check Flask is running at this address and inspect its terminal for errors.'
          : error.message || 'Cannot start detection. Check the model, USB connection and camera permission.';
    stopSampleVideo(message);
    playbackStatus.textContent = 'Error';
    document.querySelector('#video-camera-status').textContent = 'Error';
    aiStatus.textContent = error.aiError ? 'YOLOv8 Error' : 'Unavailable';
  } finally {
    clearTimeout(timeout);
    if (generation === playbackGeneration) {
      startVideoButton.disabled = playingSample; videoRequest = null;
      cameraSelector.setLocked(playingSample);
    }
  }
}
startVideoButton.addEventListener('click', startSampleVideo);
document.querySelector('#stop-video').addEventListener('click', () => stopCamera());
videoImage.addEventListener('load', () => {
  showProcessedPreview();
});
videoImage.addEventListener('error', async () => {
  if (!playingSample) return;
  const generation = playbackGeneration;
  let message = 'The processed stream stopped. Check the video source, camera permission, and YOLO model, then press Start Camera.';
  try {
    const response = await fetch(videoPanel.dataset.statusUrl, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
    const data = await response.json();
    if (generation !== playbackGeneration) return;
    message = data.ai_message || (data.camera !== 'connected' ? data.message : message);
  } catch { /* Keep the useful stream error if the server is unavailable. */ }
  if (generation !== playbackGeneration) return;
  await stopCamera('Camera disconnected or unavailable. ' + message);
});
window.addEventListener('pagehide', () => stopSampleVideo());
