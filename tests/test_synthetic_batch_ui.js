'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/synthetic.js'),'utf8');
function harness(){
 const elements=new Map(),calls=[];
 const create=()=>({value:'',checked:true,disabled:false,dataset:{},textContent:'',events:{},children:[],
   addEventListener(event,fn){this.events[event]=fn;},append(...children){this.children.push(...children);},replaceChildren(...children){this.children=children;}});
 const c={Set,Number,console,currentView:'synthetic',window:{confirm:()=>true},clearTimeout(){},setTimeout(){},
  document:{createElement:create,addEventListener(){}},notice(message){c.error=message;},
  $:id=>{if(!elements.has(id))elements.set(id,create());return elements.get(id);},
  syntheticRequest:async(path,body)=>{calls.push([path,body]);if(path.endsWith('batch-options'))return {options:[{id:'hola',text:'Hola',samples:4,eligible:true},{id:'a',text:'A',samples:2,eligible:true},{id:'empty',text:'Vacía',samples:0,eligible:false}]};return {batch:{id:'job',state:'running',rows:[],saved:0,completed:0}};}};
 vm.createContext(c);vm.runInContext(source.slice(source.indexOf('const syntheticBatch =')),c);
 vm.runInContext('this.batch=syntheticBatch',c);c.calls=calls;
 c.$('synthetic-batch-count').value='250';c.$('synthetic-batch-level').value='equilibrado';c.$('synthetic-batch-seed').value='42';return c;
}
test('all Dataset uses actual label IDs, excludes empty classes, and preserves distance option',async()=>{
 const c=harness();await c.syntheticBatchLoad();await c.syntheticBatchStart(true);
 const request=c.calls.find(([route])=>route.endsWith('batch-start'));
 assert.deepEqual(Array.from(request[1].labels),['hola','a']);assert.equal(request[1].count,250);assert.equal(request[1].distance,true);
});
test('multiple selections do not collapse into the last sign name',async()=>{
 const c=harness();await c.syntheticBatchLoad();c.batch.selected.add('hola');c.batch.selected.add('a');await c.syntheticBatchStart(false);
 assert.equal(c.calls.find(([route])=>route.endsWith('batch-start'))[1].labels.length,2);
});
test('cancelled confirmation never starts a job',async()=>{
 const c=harness();await c.syntheticBatchLoad();c.window.confirm=()=>false;await c.syntheticBatchStart(true);
 assert.equal(c.calls.some(([route])=>route.endsWith('batch-start')),false);
});
test('old server explains restart instead of pretending the Dataset is empty or a job is running',async()=>{
 const c=harness();c.syntheticRequest=async()=>{throw Object.assign(new Error('Ruta no encontrada.'),{status:404});};
 await c.syntheticBatchLoad();c.syntheticBatchRenderSelection();await c.syntheticBatchRefresh();
 assert.match(c.$('synthetic-batch-selection').textContent,/Reinicia web_app.py/);
 assert.match(c.$('synthetic-batch-status').textContent,/Reinicia web_app.py/);
 assert.doesNotMatch(c.$('synthetic-batch-status').textContent,/puede seguir/);
 assert.equal(c.$('synthetic-batch-all').disabled,true);
});
test('successful refresh clears an obsolete route error when no batch exists',async()=>{
 const c=harness();c.$('synthetic-batch-status').textContent='Ruta no encontrada.';
 c.syntheticRequest=async()=>({batch:null});await c.syntheticBatchRefresh();
 assert.match(c.$('synthetic-batch-status').textContent,/Listo para generar/);
});
