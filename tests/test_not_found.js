'use strict';
// Regla: sin coincidencia clara el Traductor dice «Seña no encontrada»; nunca muestra la seña más parecida.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const { test } = require('node:test');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');

function load() {
  const elements = new Map();
  const $ = id => { if (!elements.has(id)) elements.set(id, { value: '', textContent: '', disabled: false }); return elements.get(id); };
  const shown = [];
  const context = {
    $, profile: () => ({ model: true }), resetResult() {}, renderAlternatives(items) { shown.push(...items); }, renderHistory() {},
    sessionConfirmedText: () => 'Confirmando…', window: { speechSynthesis: {} }, history: [], lastSpoken: null,
    lastConfirmationId: null, checks: 0, correct: 0, speak() {},
  };
  vm.createContext(context);
  vm.runInContext(source.slice(source.indexOf('function showPrediction('), source.indexOf('// Dibuja las confirmaciones')), context);
  return { context, $, shown };
}
const rejected = { hands: true, candidate: null, confirmed: null, confidence: .97, stability: 0,
  proposed_candidate: { id: 'gracias', text: 'Gracias' }, rejection_code: 'rival', rejection_reason: 'La forma se parece a otra seña.',
  alternatives: [{ id: 'gracias', text: 'Gracias', confidence: .97 }] };

test('una propuesta rechazada nunca se muestra como resultado', () => {
  const { context, $, shown } = load();
  for (let i = 0; i < 12; i++) {
    context.showPrediction(rejected);
    assert.doesNotMatch($('result-word').textContent, /Gracias/);
  }
  assert.equal($('result-word').textContent, 'Seña no encontrada');
  assert.equal($('confidence').textContent, '—');
  assert.deepEqual(shown, []);   // sin «otras coincidencias» para el público
});

test('a mitad de una seña se observa, no se declara «no encontrada»', () => {
  const { context, $ } = load();
  for (let i = 0; i < 3; i++) context.showPrediction(rejected);
  assert.equal($('result-word').textContent, 'Observando el gesto…');
  context.showPrediction({ ...rejected, proposed_candidate: null, rejection_code: null, candidate: { id: 'hola', text: 'Hola' }, stability: 1 });
  for (let i = 0; i < 7; i++) context.showPrediction(rejected);
  assert.equal($('result-word').textContent, 'Observando el gesto…');
});
