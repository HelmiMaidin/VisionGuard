// Geometry and interaction checks without a browser dependency.
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
const nodes = new Map();
const drawing = { setTransform() {}, clearRect() {}, fillRect() {}, strokeRect() {}, fillText() {} };
function node(id) {
  if (!nodes.has(id)) nodes.set(id, { style:{}, dataset:{}, listeners:{}, disabled:false, hidden:false,
    textContent:'', clientLeft:1, clientTop:1,
    addEventListener(type, fn) { this.listeners[type] = fn; },
    dispatchEvent(event) { this.listeners[event.type]?.(event); },
    getContext() { return drawing; }, setPointerCapture() {}, hasPointerCapture() { return true; }, releasePointerCapture() {},
    getBoundingClientRect() { return {left:0,top:0,width:1000,height:600}; },
  });
  return nodes.get(id);
}
const panel = node('panel'), image = node('image'), stage = node('stage');
image.parentElement = stage;
image.hidden = false;
image.naturalWidth = 1920; image.naturalHeight = 1080;
let imageBox = {left:100,top:50,width:800,height:400}; // Horizontal letterboxing.
image.getBoundingClientRect = () => imageBox;
let state = { restricted_zone:'not_set', restricted_zone_coordinates:null, monitoring_enabled:false, zone_configuring:false };
panel.dataset = { zoneState:JSON.stringify(state), zoneSetupUrl:'/setup', zoneUrl:'/zone', monitorStartUrl:'/start', monitorStopUrl:'/stop' };
let fail = false;
const requests = [];
const context = {
  window:{ devicePixelRatio:2, addEventListener() {} },
  document:{ querySelector:s => node(s.replace(/^#/,'')), getElementById:node, addEventListener() {} },
  ResizeObserver:class { observe() {} }, CustomEvent:class { constructor(type, options) { this.type=type;this.detail=options.detail; } },
  AbortSignal,
  async fetch(url, options) {
    requests.push({url,options});
    if (fail) throw new Error('Connection unavailable');
    if (url === '/setup') state = {...state, zone_configuring:true, monitoring_enabled:false};
    if (url === '/zone' && options.method === 'POST') state = {...state, restricted_zone_coordinates:JSON.parse(options.body).zone, restricted_zone:'ready', zone_configuring:false, monitoring_enabled:false};
    if (url === '/zone' && options.method === 'DELETE') state = {...state, restricted_zone_coordinates:null, restricted_zone:'not_set', zone_configuring:false, monitoring_enabled:false};
    if (url === '/start') state = {...state, monitoring_enabled:true, restricted_zone:'active'};
    if (url === '/stop') state = {...state, monitoring_enabled:false, restricted_zone:'ready'};
    return {ok:true,json:async () => state};
  },
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('static/js/zone_editor.js','utf8'), context);
const editor = new context.window.ZoneEditor(panel,image);
const close = (a,b) => assert(Math.abs(a-b)<1e-8, `${a} != ${b}`);
function drag(start,end) {
  const bounds = editor.imageBounds();
  const event = p => ({clientX:bounds.left+p[0]*bounds.width,clientY:bounds.top+p[1]*bounds.height,pointerId:1,button:0,preventDefault(){}});
  editor.pointerDown(event(start));editor.pointerMove(event(end));editor.pointerUp(event(end));
}
(async () => {
  await editor.start();
  assert.match(node('zone-feedback').textContent,/set a restricted zone first/);
  assert.equal(requests.length,0);
  await editor.beginSetup();
  assert(editor.editing);
  editor.update({ ...state, zone_revision: 4 });
  editor.update({ restricted_zone_coordinates:null, restricted_zone:'not_set', zone_configuring:false, monitoring_enabled:false, zone_revision:3 });
  assert(editor.editing, 'A delayed poll must not cancel a newer setup action');
  const bounds = editor.imageBounds();
  close(bounds.width,400*1920/1080); close(bounds.left,100+(800-bounds.width)/2);
  drag([.8,.9],[.2,.3]); // Dragging in reverse also works.
  [.2,.3,.8,.9].forEach((value,i) => close(editor.draft[i],value));
  assert.equal(node('save-zone').disabled,false);
  await editor.start();
  assert.equal(state.monitoring_enabled,false);
  await editor.save();
  [.2,.3,.8,.9].forEach((value,i) => close(state.restricted_zone_coordinates[i],value));
  assert.equal(editor.editing,false);
  assert.equal(node('zone-canvas').hidden,true); // Saved zone is now drawn by OpenCV.
  assert.match(node('zone-feedback').textContent,/Restricted Zone Saved/);
  assert.equal(state.monitoring_enabled,false);
  await editor.start(); assert(state.monitoring_enabled);
  await editor.beginSetup(); assert.equal(state.monitoring_enabled,false);
  imageBox = {left:0,top:0,width:1200,height:900}; // Fullscreen-like vertical letterboxing.
  editor.layout();
  close(editor.imageBounds().height,675); close(editor.imageBounds().top,112.5);
  drag([.1,.2],[.6,.8]);
  [.1,.2,.6,.8].forEach((value,i) => close(editor.draft[i],value));
  const before = [...editor.draft];
  imageBox = {left:10,top:20,width:400,height:300};
  editor.layout();
  before.forEach((value,i) => close(editor.draft[i],value));
  assert.equal(node('zone-canvas').width,800); // HiDPI affects drawing sharpness, not saved coordinates.
  fail = true;
  await editor.save();
  assert(editor.editing); assert(editor.draft); assert.equal(node('save-zone').disabled,false);
  assert.match(node('zone-feedback').textContent,/Connection unavailable/);
  fail = false;
  await editor.save();
  await editor.stop(); assert.equal(state.monitoring_enabled,false);
  await editor.clear(); assert.equal(editor.savedZone,null);
  await editor.beginSetup();
  drag([.5,.5],[.501,.501]);
  assert.equal(editor.draft,null); assert.equal(node('save-zone').disabled,true);
  drag([.1,.1],[1.2,1.2]);
  close(editor.draft[2],1);close(editor.draft[3],1);
  // Losing preview between pointerdown and pointerup cancels safely.
  const lostBounds = editor.imageBounds();
  editor.pointerDown({ pointerId:99, button:0, clientX:lostBounds.left+10, clientY:lostBounds.top+10, preventDefault() {} });
  image.hidden = true;
  editor.pointerUp({ pointerId:99, clientX:20, clientY:20 });
  assert.equal(editor.anchor,null); assert.equal(editor.draft,null);
  image.hidden = false;
  editor.previewStopped();assert.equal(editor.editing,false);
  image.hidden=true;
  await editor.beginSetup();assert.match(node('zone-feedback').textContent,/camera preview first/);
  console.log('PASS: setup/save/start/stop/clear, reverse drag, normalized coordinates, letterboxing, resize/fullscreen geometry, HiDPI, clipping, tiny-zone rejection, and network-error recovery (simulated DOM).');
})().catch(error => {console.error(error);process.exitCode=1;});
