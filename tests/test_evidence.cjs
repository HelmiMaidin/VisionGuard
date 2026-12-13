// Shared evidence dialog contract used by Reports, History and Alerts.
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
class Node {
  constructor() { this.dataset={}; this.children=[]; this.open=false; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
}
const dialog=new Node(), placeholder=new Node(), heading=new Node(), description=new Node();
dialog.querySelector=s=>s==='h2'?heading:placeholder;
dialog.showModal=()=>{dialog.open=true;};
const listeners={}; const location={href:'http://localhost:5050/reports',origin:'http://localhost:5050'};
const context={URL,location,window:{},HTMLImageElement:Node,document:{
 querySelector:s=>s==='#snapshot-dialog'?dialog:description,
 createElement:()=>new Node(), addEventListener:(name,fn)=>{listeners[name]=fn;}
}};
vm.runInNewContext(fs.readFileSync('static/js/evidence.js','utf8'),context);
const api=context.window.VisionGuardEvidence;
const path='/evidence/intrusion_20261213_120000_track7_'+'a'.repeat(32)+'.jpg';
assert.equal(api.safeURL(path),'http://localhost:5050'+path);
for(const invalid of ['https://untrusted.invalid'+path,path+'?token=x','/etc/passwd','/static/snapshots/test.jpg',path+'#x'])assert.equal(api.safeURL(invalid),null);
listeners.click({target:{closest:()=>({dataset:{evidenceUrl:path,evidenceDescription:'Intrusion · ID 7'}})}});
assert.equal(dialog.open,true); assert.equal(placeholder.children[0].src,'http://localhost:5050'+path);
assert.equal(description.textContent,'Intrusion · ID 7');
const img=placeholder.children[0]; img.hasAttribute=()=>true; img.closest=()=>null; img.replaceWith=node=>{img.replacement=node;};
listeners.error({target:img});assert.equal(img.replacement.textContent,'No evidence');
console.log('PASS: shared evidence modal, safe same-origin path, missing image feedback and external image rejection.');

const enhancedPath=path.replace('.jpg','_enhanced.jpg');
assert.equal(api.safeURL(enhancedPath),'http://localhost:5050'+enhancedPath);
api.open(enhancedPath,'Enhanced viewing copy');
assert.equal(heading.textContent,'Enhanced Evidence');
api.open(path,'Original'); assert.equal(heading.textContent,'Original Evidence');
const group=api.preview(path,'Fixture',enhancedPath);
assert.equal(group.children.length,2);
assert.equal(group.children[1].textContent,'Enhanced Evidence');
assert.equal(group.children[1].dataset.evidenceUrl,'http://localhost:5050'+enhancedPath);
