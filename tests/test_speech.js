'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const deployed = path.join(__dirname, '../static/speech.js');
const source = fs.readFileSync(fs.existsSync(deployed) ? deployed : path.join(__dirname, 'speech.js'), 'utf8');

// Reloj falso: cada temporizador guarda su retraso para ejecutarlo por nombre.
function harness() {
  const timers = [], spoken = [], errors = [], cancelled = [];
  const context = {
    setTimeout: (fn, ms) => { timers.push({fn, ms}); return timers.length; },
    clearTimeout: id => { if (timers[id - 1]) timers[id - 1].fn = null; },
  };
  vm.createContext(context);
  vm.runInContext(source + '\nthis.Queue = SenaSpeechQueue; this.Gate = SenaCandidateSpeech; this.message = senaSpeechErrorMessage;', context);
  const run = ms => {
    const timer = timers.find(t => t.fn && t.ms === ms);
    assert.ok(timer, `no hay temporizador de ${ms} ms`);
    const fn = timer.fn; timer.fn = null; fn();
  };
  return {context, timers, spoken, errors, cancelled, run};
}

// 1. Cola normal: sin cortes, sin repetir y con voces instaladas primero.
{
  const {context, spoken, errors, run} = harness();
  const remote = {lang: 'es-MX', localService: false};
  const local = {lang: 'es_ES', localService: true};
  let voices = [];
  const synthesis = {paused: false, getVoices: () => voices, speak: u => spoken.push(u), cancel: () => { throw Error('Should not cut speech'); }};
  class Utterance { constructor(text) { this.text = text; } }
  const queue = new context.Queue(synthesis, Utterance, error => errors.push(error));
  voices = [remote, local];
  queue.enqueue('Hola', 'es-MX');
  queue.enqueue('Hola', 'es-MX');
  queue.enqueue('Gracias', 'es-MX');
  assert.equal(spoken.length, 1);
  assert.equal(spoken[0].voice, local);
  assert.equal(queue.current, spoken[0]);
  spoken[0].onstart(); spoken[0].onend();
  assert.equal(spoken.length, 1);
  run(60);
  assert.equal(spoken[1].text, 'Gracias');
  // A repeated sign is allowed once the previous announcement has finished.
  spoken[1].onstart(); spoken[1].onend(); run(60);
  queue.enqueue('Hola', 'es-MX');
  assert.equal(spoken.length, 3);
  queue.enqueue('Adiós', 'es-MX');
  spoken[2].onerror({error: 'synthesis-failed'}); run(60);
  assert.equal(errors.length, 0, 'una voz que falla se cambia por otra antes de avisar');
  assert.equal(spoken[3].text, 'Hola', 'la seña que falló se repite');
  assert.notEqual(spoken[3].voice, local);
  // A browser delivering both callbacks must not release a different utterance.
  spoken[2].onend(); assert.equal(queue.current, spoken[3]);
  spoken[3].onstart(); spoken[3].onend(); run(60);
  assert.equal(spoken[4].text, 'Adiós');
}

// 2. La voz se queda muda sin avisar (Chrome/Safari): la seña se repite con otra voz y la cola NO se bloquea.
{
  const {context, spoken, errors, cancelled, run} = harness();
  const local = {lang: 'es-MX', localService: true, name: 'Paulina', voiceURI: 'paulina'};
  const synthesis = {paused: false, speaking: false, getVoices: () => [local], speak: u => spoken.push(u), cancel: () => cancelled.push(1)};
  class Utterance { constructor(text) { this.text = text; } }
  const queue = new context.Queue(synthesis, Utterance, error => errors.push(error));
  queue.enqueue('Sí', 'es-MX');
  queue.enqueue('No', 'es-MX');
  assert.equal(spoken[0].voice, local);
  run(3000);                       // nunca empezó a hablar
  assert.deepEqual(errors, [], 'primero se reintenta, sin molestar al usuario');
  assert.equal(cancelled.length, 1, 'cancelar desatasca el motor');
  run(60);
  assert.equal(spoken[1].text, 'Sí', 'la misma seña se repite…');
  assert.equal(spoken[1].voice, undefined, '…con la voz predeterminada del navegador');
  spoken[1].onstart(); spoken[1].onend(); run(60);
  assert.equal(spoken[2].text, 'No');
  assert.equal(spoken[2].voice, undefined, 'la voz que falló ya no se usa');
  // Empezó pero nunca terminó: se libera al vencer el tiempo máximo y se reintenta una vez.
  spoken[2].onstart();
  run(4000 + 150 * 'No'.length);
  assert.deepEqual(errors, ['timeout'], 'con la voz predeterminada ya no hay otra opción: se avisa');
  run(60);
  assert.equal(spoken.at(-1).text, 'No', 'un último intento después de desatascar el motor');
  spoken.at(-1).onstart(); spoken.at(-1).onend(); run(60);
  queue.enqueue('Gracias', 'es-MX');
  assert.equal(spoken.at(-1).text, 'Gracias');
}

// 2b. Safari atorado: dice que «está hablando» pero nunca empieza. Igual se desatasca.
{
  const {context, spoken, errors, cancelled, run} = harness();
  const synthesis = {paused: false, speaking: true, getVoices: () => [], speak: u => spoken.push(u), cancel: () => { cancelled.push(1); synthesis.speaking = false; }};
  class Utterance { constructor(text) { this.text = text; } }
  const queue = new context.Queue(synthesis, Utterance, error => errors.push(error));
  queue.enqueue('Hola', 'es-MX');
  run(3000);
  assert.equal(cancelled.length, 1);
  run(60);
  assert.equal(spoken.at(-1).text, 'Hola', 'la seña se repite después de desatascar');
}

// 3. Una voz en línea sin internet: se repite una vez con una voz instalada.
{
  const {context, spoken, errors, run} = harness();
  const remote = {lang: 'es-MX', localService: false, name: 'Google español'};
  const local = {lang: 'en-US', localService: true, name: 'David'};
  const spanishLocal = {lang: 'es-ES', localService: true, name: 'Helena'};
  let voices = [remote, local];
  const synthesis = {paused: false, speaking: false, getVoices: () => voices, speak: u => spoken.push(u), cancel: () => {}};
  class Utterance { constructor(text) { this.text = text; } }
  const queue = new context.Queue(synthesis, Utterance, error => errors.push(error));
  queue.enqueue('Hola', 'es-MX');
  assert.equal(spoken[0].voice, remote);
  spoken[0].onerror({error: 'network'}); run(60);
  assert.equal(errors.length, 0, 'el primer fallo de una voz en línea no se reporta: se reintenta');
  assert.equal(spoken[1].text, 'Hola');
  assert.notEqual(spoken[1].voice, remote);
  voices = [remote, local, spanishLocal];
  spoken[1].onstart(); spoken[1].onend(); run(60);
  queue.enqueue('Gracias', 'es-MX');
  assert.equal(spoken[2].voice, spanishLocal);
  assert.match(context.message('not-allowed'), /Toca cualquier botón/);
  assert.match(context.message('no-start'), /Probar voz/);
}

// 3b. El navegador exige un toque antes de hablar: la seña espera y suena tras el toque.
{
  const {context, spoken, errors, run} = harness();
  const synthesis = {paused: false, speaking: false, getVoices: () => [], speak: u => spoken.push(u), cancel: () => {}};
  class Utterance { constructor(text) { this.text = text; } }
  const queue = new context.Queue(synthesis, Utterance, error => errors.push(error));
  queue.enqueue('Hola', 'es-MX');
  spoken[0].onerror({error: 'not-allowed'}); run(60);
  assert.deepEqual(errors, ['not-allowed']);
  queue.enqueue('Gracias', 'es-MX');
  assert.equal(spoken.length, 1, 'bloqueada: no insiste hasta que el usuario toque');
  queue.unlock();
  assert.equal(spoken[1].text, 'Hola', 'la seña pendiente suena dentro del toque');
  assert.equal(spoken.length, 2, 'sin frases vacías');
}

// 4. Una seña CONFIRMADA se lee aunque su probabilidad sea baja (ya pasó los umbrales calibrados).
{
  const {context} = harness();
  const gate = new context.Gate();
  const confirmed = gate.update({hands: true, confirmed: {id: 'u', text: 'U'}, confidence: .52, confirmed_confidence: .52}, 0, false);
  assert.equal(confirmed?.sign.text, 'U');
  const provisional = new context.Gate();
  for (let t = 0; t < 1000; t += 100)
    assert.equal(provisional.update({hands: true, candidate: {id: 'u', text: 'U'}, confidence: .52}, t, true), null);
}
console.log('Voz: cola sin interrupciones, voces instaladas primero, recuperación cuando la voz se queda muda, reintento sin internet y lectura de toda seña confirmada.');
