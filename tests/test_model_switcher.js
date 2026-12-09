'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/studio.js'),'utf8');
const code=source.slice(source.indexOf('function modelSwitchBlocked()'),source.indexOf('// Explica etapas de rechazo'));
const versions=[{version:'a'.repeat(32),created_at:'2026-12-01T12:00:00Z',labels:[{id:'a'},{id:'b'}],test_accuracy:.8,active:true},
 {version:'b'.repeat(32),created_at:'2026-12-08T12:00:00Z',labels:[{id:'c'},{id:'d'}],test_accuracy:.85,active:false}];
function harness(){
 const elements=new Map(),events=[];
 const c={console,Date,language:'lsm',state:{user:{studio_admin:true},job:null},currentView:'recognition',studioBusy:false,
 recording:false,countdown:false,batch:{active:false},savingDraft:false,versionLoad:null,versionDataLanguage:'lsm',versionSerial:0,
 versionData:structuredClone(versions),events,
 $:id=>{if(!elements.has(id))elements.set(id,{dataset:{},value:'',hidden:false,disabled:false,open:false,
   addEventListener(type,fn){this[type]=fn;},replaceChildren(...items){this.items=items;},setAttribute(){},removeAttribute(){},
   showModal(){this.open=true;},close(){this.open=false;}});return elements.get(id);},
 makeOption:(value,text)=>({value,text}),renderVersions(){events.push('versions');},notice:(message)=>events.push(message),
 stopCamera:async()=>events.push('stop'),refresh:async()=>events.push('refresh'),
 api:async(path,payload)=>{events.push([path,payload]);return {versions:structuredClone(versions)};}};
 vm.createContext(c);vm.runInContext(code,c);return c;
}
test('selector follows active version and leaves Apply disabled until a different choice',()=>{
 const c=harness();c.renderModelSwitcher(false);
 assert.equal(c.$('model-version-select').value,versions[0].version);
 assert.equal(c.$('model-switcher-apply').disabled,true);
 c.$('model-version-select').value=versions[1].version;c.renderModelSwitcher(false);
 assert.equal(c.$('model-switcher-apply').disabled,false);
 assert.match(c.$('model-switcher-status').textContent,/85.0/);
});
test('visitor cannot load the private list or use the selector',async()=>{
 const c=harness();c.state.user.studio_admin=false;c.renderModelSwitcher();await c.loadVersions();
 assert.equal(c.$('model-switcher').hidden,true);assert.equal(c.events.length,0);
});
test('capture and training prevent switching without stopping or activating',()=>{
 for(const field of ['recording','countdown','savingDraft','training','batch']){
  const c=harness();if(field==='training')c.state.job={state:'running'};else if(field==='batch')c.batch.active=true;else c[field]=true;
  c.askActivateVersion(versions[1]);assert.equal(c.$('version-dialog').open,false);
  assert.equal(c.events.some(event=>Array.isArray(event)),false);
 }
});
test('activation is explicit, stops camera before changing, and refreshes model state',async()=>{
 const c=harness();c.askActivateVersion(versions[1]);
 assert.equal(c.$('version-dialog').open,true);assert.equal(c.events.length,0);
 await c.$('version-dialog-accept').onclick();
 assert.equal(c.events[0],'stop');assert.equal(c.events[1][0],'/api/models/activate');
 assert.equal(c.events[1][1].version,versions[1].version);
 assert(c.events.includes('refresh'));assert.equal(c.studioBusy,false);
 assert.equal(c.$('version-dialog').open,false);
});
test('changing language while confirmation is open prevents applying a version to the wrong profile',async()=>{
 const c=harness();c.askActivateVersion(versions[1]);c.language='lsm_frases';
 await c.$('version-dialog-accept').onclick();assert.equal(c.events.length,0);
 assert.equal(c.$('version-dialog-error').hidden,false);
});
test('slow response from previous profile cannot overwrite the current version list',async()=>{
 const c=harness();let finish;c.api=()=>new Promise(resolve=>finish=resolve);
 const request=c.loadVersions();c.language='lsm_frases';finish({versions});await request;
 assert.equal(c.versionDataLanguage,'lsm');assert.equal(c.events.includes('versions'),false);
});
