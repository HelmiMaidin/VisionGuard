// Small DOM simulation: no browser packages are needed. Run: node tests/test_live_controls.cjs
const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
const nodes = new Map();
function node(key) {
  if (!nodes.has(key)) nodes.set(key, {
    textContent: '', hidden: false, disabled: false, dataset: {}, attrs: {}, listeners: {}, children: [],
    querySelector(selector) { return node(key + selector); },
    append(child) { this.children.push(child); },
    replaceChildren() { this.children = []; },
    addEventListener(type, handler) { this.listeners[type] = handler; },
    setAttribute(key, value) { this.attrs[key] = value; },
    getAttribute(key) { return this.attrs[key]; },
    removeAttribute(key) { delete this.attrs[key]; },
    set src(value) { this.attrs.src = value; },
    get src() { return this.attrs.src; },
  });
  return nodes.get(key);
}
node('#sample-video-panel').dataset = {
  sourceName: 'Mac Camera', fileSource: 'false', startUrl: '/api/video/start',
  stopUrl: '/api/video/stop', statusUrl: '/api/video/status', feedUrl: '/video_feed', lowLightUrl: '/api/low-light',
};
node('#low-light-mode').value = 'auto';
let mode = 'auto';
let fail = false;
const requests = [];
const context = {
  document: { querySelector: node, createElement: () => node(Symbol()) }, window: { addEventListener() {}, CameraSelector: class { constructor() { this.select = { options: [0,1] }; } selectedIndex() { return 0; } setLocked() {} } },
  AbortController, AbortSignal, Date, setTimeout() { return 1; }, clearTimeout() {},
  async fetch(url, options = {}) {
    requests.push({ url, options });
    if (url === '/api/low-light') {
      if (fail) throw new Error('Connection unavailable');
      mode = JSON.parse(options.body).mode;
    }
    return { ok: true, async json() { return {
      low_light_mode: mode, scene_brightness: 48, low_light_enabled: mode !== 'off', low_light: mode === 'off' ? 'off' : 'active',
      success: true, source_revision: 1, stream_open: true, camera: 'connected', ai: 'active', tracking: 'active', tracker: 'BoT-SORT', reid: 'active',
      behaviour_monitoring: 'active', intrusion_status: 'normal', intrusion_person_ids: [], intrusion_events: [],
    }; } };
  },
};
vm.createContext(context);
const run = code => vm.runInContext(code, context);
run(fs.readFileSync('static/js/live.js', 'utf8'));
(async () => {
  node('#low-light-mode').value = 'on';
  await node('#low-light-mode').listeners.change();
  assert.equal(requests[0].url, '/api/low-light');
  assert.equal(requests[0].options.method, 'POST');
  assert.equal(mode, 'on');
  assert.equal(node('#video-low-light-status').textContent, 'Active');
  assert.equal(node('#video-brightness').textContent, 48);
  assert.equal(node('#low-light-mode').disabled, false);
  await run('startSampleVideo()');
  node('#sample-video-feed').listeners.load();
  const stream = node('#sample-video-feed').src;
  node('#low-light-mode').value = 'off';
  await node('#low-light-mode').listeners.change();
  assert.equal(node('#video-low-light-status').textContent, 'Off');
  assert.equal(node('#low-light-mode').value, 'off');
  assert.equal(node('#sample-video-feed').src, stream, 'Changing mode must not restart streaming');
  assert.equal(node('#video-playback-status').textContent, 'Running');
  assert.equal(node('#video-tracking-status').textContent, 'Active · BoT-SORT');
  assert.equal(node('#video-reid-status').textContent, 'Active · Native YOLO Features');
  assert.equal(node('#video-intrusion-status').textContent, 'Normal');
  const event = { timestamp: '2026-10-25T10:00:00+00:00', person_id: 7, event_type: 'Intrusion', camera: 'Test Camera', status: 'active' };
  run(`displayIntrusionStatus(${JSON.stringify({ behaviour_monitoring: 'active', intrusion_status: 'intrusion_detected', intrusion_person_ids: [7], intrusion_events: [event] })})`);
  assert.equal(node('#video-intrusion-status').textContent, 'INTRUSION DETECTED');
  assert.equal(node('#video-intrusion-status').dataset.intrusionActive, 'true');
  assert.equal(node('#video-intrusion-ids').textContent, '7');
  assert.equal(node('#intrusion-event-rows').children.length, 1);
  assert.equal(node('#intrusion-event-rows').children[0].children[1].textContent, 7);
  run('displayIntrusionStatus({behaviour_monitoring:"error",intrusion_status:"unavailable",intrusion_message:"Normal detection continues."})');
  assert.equal(node('#sample-video-feed').src, stream);
  const movementEvent = { timestamp:'2026-10-26T16:00:00+00:00', person_id:7, event_type:'Unusual Movement', movement_speed:420, camera:'Test Camera', status:'active' };
  run(`displayMovementStatus(${JSON.stringify({ movement_detection:'active', movement_threshold:300, movement_status:'detected', movement_person_ids:[7], movement_people:[{person_id:7,movement_speed:420,unusual:true}], movement_events:[movementEvent] })})`);
  assert.equal(node('#video-movement-status').textContent, 'UNUSUAL MOVEMENT DETECTED');
  assert.equal(node('#video-movement-ids').textContent, '7');
  assert.equal(node('#video-movement-threshold').textContent, '300 px/s');
  assert.match(node('#movement-people').textContent, /420.0 px\/s/);
  assert.equal(node('#movement-event-rows').children.length, 1);
  assert.equal(node('#sample-video-feed').src, stream);
  run('displayMovementStatus({movement_detection:"active",movement_status:"normal",movement_person_ids:[],movement_people:[]})');
  assert.equal(node('#video-movement-status').textContent, 'Normal');
  assert.equal(node('#video-intrusion-status').textContent, 'Unavailable');
  const loiteringEvent = { entry_time:'2026-10-26T10:00:00+00:00', detection_time:'2026-10-26T10:00:10+00:00', person_id:7, event_type:'Loitering', dwell_duration:10.2, camera:'Test Camera', status:'active' };
  run(`displayLoiteringStatus(${JSON.stringify({ loitering_detection:'active', loitering_threshold:10, loitering_status:'detected', people_currently_monitored:1, loitering_person_ids:[7], loitering_people:[{person_id:7,dwell_seconds:10.2,loitering:true}], loitering_events:[loiteringEvent] })})`);
  assert.equal(node('#video-loitering-status').textContent, 'LOITERING DETECTED');
  assert.equal(node('#video-loitering-threshold').textContent, '10 seconds');
  assert.equal(node('#video-loitering-ids').textContent, '7');
  assert.match(node('#loitering-dwell').textContent, /10.2s/);
  assert.equal(node('#loitering-event-rows').children.length, 1);
  assert.equal(node('#sample-video-feed').src, stream);
  node('#low-light-mode').value = 'auto';
  await node('#low-light-mode').listeners.change();
  assert.equal(mode, 'auto');
  assert.equal(node('#video-low-light-mode').textContent, 'Auto');
  run('displayLowLightStatus({low_light_mode:"auto",scene_brightness:112,low_light:"not_required"})');
  assert.equal(node('#video-low-light-status').textContent, 'Not Required');
  assert.equal(node('#video-brightness').textContent, 112);
  run('displayLowLightStatus({low_light_mode:"auto",scene_brightness:48,low_light:"fallback",low_light_message:"Using the normal camera frame."})');
  assert.equal(node('#video-low-light-status').textContent, 'Fallback · Normal Frame');
  assert.match(node('#low-light-feedback').textContent, /normal camera frame/);
  fail = true;
  node('#low-light-mode').value = 'off';
  await node('#low-light-mode').listeners.change();
  assert.equal(node('#low-light-mode').disabled, false);
  assert.equal(node('#low-light-mode').value, 'auto');
  assert.match(node('#low-light-feedback').textContent, /Could not confirm/);
  assert.equal(node('#sample-video-feed').src, stream);
  run('stopSampleVideo()');
  assert.equal(node('#sample-video-feed').src, undefined);
  assert.equal(node('#video-playback-status').textContent, 'Stopped');
  assert.equal(node('#video-behaviour-status').textContent, 'Stopped');
  assert.equal(node('#video-intrusion-status').dataset.intrusionActive, 'false');
  assert.equal(node('#video-loitering-status').textContent, 'Stopped');
  assert.equal(node('#video-monitored-people').textContent, 0);
  assert.equal(node('#video-movement-status').textContent, 'Stopped');
  console.log('PASS: low-light Auto/On/Off, brightness, actual enhancement status, selector feedback, error feedback, no stream/tracker reset, and Start/Stop (simulated DOM).');
})().catch(error => { console.error(error); process.exitCode = 1; });
