'use strict';
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const context = vm.createContext({console, setTimeout, clearTimeout});
for (const name of ['speech', 'phrases', 'translator', 'learning'])
  vm.runInContext(fs.readFileSync(`${__dirname}/../static/${name}.js`, 'utf8'), context);
vm.runInContext('this.Gate=SenaCandidateSpeech;this.Translator=SenaVideoTranslator;this.MathPractice=SenaMathPractice;', context);
// La lectura provisional usa solo señas que pasaron los filtros (candidate).
const prediction = (id, confidence=.6) => ({hands:true, candidate:{id,text:id}, confidence});
const gate = new context.Gate();
// Una propuesta rechazada (la seña «más parecida») nunca se lee, aunque sea estable.
for (let i=0;i<10;i++) assert.equal(gate.update({hands:true, proposed_candidate:{id:'Hola',text:'Hola'}, confidence:.95},i*150),null);
gate.reset();
for (let i=0;i<10;i++) assert.equal(gate.update(prediction('Hola',.59),i*150),null);
assert.equal(gate.update(prediction('Hola'),2000),null);
assert.equal(gate.update(prediction('Hola'),2150),null);
assert.equal(gate.update(prediction('Hola'),2300).provisional,true);
assert.equal(gate.update({...prediction('Hola',.9),confirmed:{id:'Hola',text:'Hola'}},2400),null);
for(let i=0;i<8;i++) assert.equal(gate.update(prediction('Hola'),2500+i*150),null);
gate.update({hands:false},4000);gate.update({hands:false},4500);
gate.update(prediction('Hola'),4600);gate.update(prediction('Hola'),4750);
assert.equal(gate.update(prediction('Hola'),4900).sign.id,'Hola');
gate.reset();
for(let i=0;i<10;i++) assert.equal(gate.update(prediction(i%2?'A':'B',.99),i*200),null);
gate.reset();
assert.equal(gate.update({...prediction('A',.99),rejection_code:'hand'},0),null);
assert.equal(gate.update(prediction('A',Infinity),0),null);
assert.equal(gate.update(prediction('A',1.5),0),null);
const confirmed = {...prediction('Hola',.8),confirmed:{id:'Hola',text:'Hola'}};
assert.equal(gate.update(confirmed,100).provisional,false);
const translator = new context.Translator([
  {text:'Hola',url:'/hola.mp4'},{text:'¿Cómo estás?',url:'/como.mp4'},
  {text:'A',url:'/a.mp4'},{text:'Ñ',url:'/ñ.mp4'}]);
assert.equal(translator.plan('Hola, ¿cómo estás?').sequence.length,2);
assert.deepEqual(Array.from(translator.plan('Hola nombre desconocido').missing),['nombre','desconocido']);
assert.equal(translator.plan('ir a casa').sequence.length,0,'No debe deletrear artículos como letras');
assert.equal(translator.plan('letra Ñ').sequence[0].text,'Ñ');
assert.equal(translator.plan('A').sequence[0].text,'A');
let seed=42;
const practice = new context.MathPractice(()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296));
for(const mode of ['add','subtract','mixed']) for(let i=0;i<200;i++) {
  const q=practice.next(mode);assert.ok(q.answer>=0&&q.answer<=10);
  assert.equal(q.answer,q.operation==='add'?q.a+q.b:q.a-q.b);
}
practice.next();const total=practice.total;
assert.equal(practice.check('').valid,false);assert.equal(practice.total,total);
assert.equal(practice.check('1.5').valid,false);
assert.equal(practice.check(practice.question.answer).correct,true);
practice.check(practice.question.answer);assert.equal(practice.total,total+1);
console.log('OK: voz al 60 %, estabilidad, deduplicación, traducción sin inventar ni deletrear y 600 ejercicios válidos.');
