'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('La lectura anterior se limpia cuando cambia la propuesta o desaparecen las manos', () => {
  let reading = {sign: {id: 'hola', text: 'Hola'}, confidence: .82, provisional: true};
  const elements = {
    'transcript-voice': {value: 'sign'}, 'speech-provisional': {checked: true},
    'speech-live-status': {textContent: '', dataset: {}}, speak: {},
  };
  const spoken = [];
  const context = {
    SenaCandidateSpeech: class {update() {return reading;} reset() {}},
    currentView: 'translator', $: id => elements[id], performance: {now: () => 0},
    window: {speechSynthesis: {}}, profile: () => ({locale: 'es-MX'}),
    automaticSpeech: {enqueue: text => spoken.push(text)}, lastSpoken: '',
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/translator.js'), 'utf8'), context);
  context.handleAccessibleSpeech({hands: true, candidate: {id: 'hola'}});
  assert.match(elements['speech-live-status'].textContent, /Hola/);
  reading = null;
  context.handleAccessibleSpeech({hands: true, proposed_candidate: {id: 'gracias'}});
  assert.equal(elements['speech-live-status'].textContent, '');
  elements['speech-live-status'].dataset.sign = 'hola';
  elements['speech-live-status'].textContent = 'Hola';
  context.handleAccessibleSpeech({hands: false});
  assert.equal(elements['speech-live-status'].textContent, '');
  assert.deepEqual(spoken, ['Hola']);
});
