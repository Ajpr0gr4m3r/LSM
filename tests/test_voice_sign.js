'use strict';
// Voz a seña: preguntas de matemáticas dictadas → texto limpio y señas en orden;
// el micrófono avisa siempre qué pasó (permiso, silencio, sin internet).
const assert = require('node:assert/strict');
const path = require('node:path');
const {SenaSpokenMath, SenaSignIndex, SenaVoiceInput} = require(path.join(__dirname, '../static/voice_sign.js'));

const index = new SenaSignIndex(
  [{text: 'Hola', url: 'https://example.org/hola.mp4'}, {text: '¿Cómo estás?', url: 'https://example.org/c.mp4'}],
  ['Uno', 'Dos', 'Tres', 'Cuatro', 'Cinco', 'Seis', 'Siete', 'Ocho', 'Nueve', 'Diez', 'Más', 'Cuánto', 'Hola'],
);
const signs = parsed => parsed.tokens.map(t => `${t.label}:${t.found ? t.sign : 'NO'}`).join(' ');

// 1. La pregunta del ejemplo, dicha en palabras o como la escribe Chrome.
for (const said of ['¿Cuánto es dos más dos?', 'cuanto es 2 + 2', 'Cuánto es dos y dos', '¿cuánto son 2+2?']) {
  const parsed = SenaSpokenMath.parse(said, index);
  assert.equal(parsed.math, true, said);
  assert.equal(parsed.display, '¿Cuánto es 2 + 2?', said);
  assert.equal(parsed.result, 4, said);
  assert.equal(signs(parsed), 'Cuánto:Cuánto 2:Dos +:Más 2:Dos =:NO', said);
}

// 2. Restas, multiplicaciones, divisiones y números compuestos.
const cases = [
  ['cinco menos tres', '5 − 3 = ?', 2],
  ['¿Cuánto es tres por cuatro?', '¿Cuánto es 3 × 4?', 12],
  ['cuánto es 7 x 8', '¿Cuánto es 7 × 8?', 56],
  ['diez entre dos', '10 ÷ 2 = ?', 5],
  ['diez dividido entre dos', '10 ÷ 2 = ?', 5],
  ['cuánto es 10 - 4', '¿Cuánto es 10 − 4?', 6],
  ['veinticinco más treinta y dos', '25 + 32 = ?', 57],
  ['cuánto es ciento veinte menos veinte', '¿Cuánto es 120 − 20?', 100],
  ['cuánto es tres por cuatro más uno', '¿Cuánto es 3 × 4 + 1?', 13],
  ['dos más dos son cuatro', '2 + 2 = 4', 4],
  ['cuánto es cinco entre cero', '¿Cuánto es 5 ÷ 0?', null],
];
for (const [said, display, result] of cases) {
  const parsed = SenaSpokenMath.parse(said, index);
  assert.equal(parsed.display, display, said);
  assert.equal(parsed.result, result, said);
}

// 3. Señas que no existen: se marcan, no se inventan, y el resto sí aparece.
{
  const parsed = SenaSpokenMath.parse('cuánto es cinco menos tres', index);
  assert.equal(signs(parsed), 'Cuánto:Cuánto 5:Cinco −:NO 3:Tres =:NO');
  const big = SenaSpokenMath.parse('veinticinco más uno', index);
  assert.equal(big.tokens[0].found, false, 'el 25 no tiene toma grabada');
  assert.equal(big.tokens[2].sign, 'Uno');
}

// 4. Frase larga o coloquial: se extrae la operación y se listan las palabras sin seña.
{
  const parsed = SenaSpokenMath.parse('A ver niños, ¿cuánto es seis más uno?', index);
  assert.equal(parsed.display, '¿Cuánto es 6 + 1?');
  assert.deepEqual(parsed.missingWords, ['ver', 'niños']);
  assert.equal(parsed.original, 'A ver niños, ¿cuánto es seis más uno?');
}

// 5. Lo que no es una operación: cada palabra o frase del catálogo, y las demás marcadas.
{
  const parsed = SenaSpokenMath.parse('Hola, ¿cómo estás? maestra', index);
  assert.equal(parsed.math, false);
  assert.equal(signs(parsed), 'Hola:Hola ¿Cómo estás?:¿Cómo estás? maestra:NO');
  assert.equal(SenaSpokenMath.parse('', index).tokens.length, 0);
  // Con video para «Hola» y «¿Cómo estás?» se prefieren esos videos a una toma combinada.
  const both = new SenaSignIndex([{text: 'Hola', url: 'u'}, {text: '¿Cómo estás?', url: 'v'}], ['Hola, ¿cómo estás?']);
  assert.equal(signs(SenaSpokenMath.parse('Hola cómo estás', both)), 'Hola:Hola ¿Cómo estás?:¿Cómo estás?');
  assert.equal(signs(SenaSpokenMath.parse('Hola cómo estás', new SenaSignIndex([], ['Hola, ¿cómo estás?']))), 'Hola, ¿cómo estás?:Hola, ¿cómo estás?');
  // Sin catálogo (no cargó) igual hay texto y fichas, todas «no encontrada».
  const empty = SenaSpokenMath.parse('¿Cuánto es dos más dos?', new SenaSignIndex());
  assert.equal(empty.display, '¿Cuánto es 2 + 2?');
  assert.ok(empty.tokens.length === 5 && empty.tokens.every(t => !t.found));
}

// 6. Micrófono: resultado final, alternativas y mensajes de error.
function fakeRecognition() {
  const made = [];
  class Recognition {
    constructor() { made.push(this); this.started = false; }
    start() { this.started = true; this.onstart?.(); }
    stop() { this.stopped = true; }
  }
  return {Recognition, made};
}
const result = (alternatives, isFinal = true) => {
  const list = alternatives.map(([transcript, confidence]) => ({transcript, confidence}));
  return Object.assign(list, {isFinal});
};
{
  const {Recognition, made} = fakeRecognition();
  const states = [], finals = [], interims = [];
  const voice = new SenaVoiceInput({Recognition, onState: (m, s) => states.push([m, s]),
    onFinal: (t, c) => finals.push([t, c]), onInterim: t => interims.push(t)});
  assert.equal(voice.start(), true);
  assert.equal(made[0].lang, 'es-MX');
  assert.equal(states.at(-1)[1], 'listening');
  made[0].onresult({results: [result([['cuánto es dos', .5]], false)]});
  assert.deepEqual(interims, ['cuánto es dos']);
  // La primera alternativa no es operación; la segunda sí: se elige la segunda.
  made[0].onresult({results: [result([['cuanto es dos mas dios', .6], ['cuánto es dos más dos', .55]])]});
  assert.deepEqual(finals, [['cuánto es dos más dos', .55]]);
  assert.equal(voice.listening, false);
  assert.equal(states.at(-1)[1], 'idle');
}
for (const [error, expected] of [['not-allowed', 'permiso'], ['no-speech', 'No se escuchó'], ['network', 'internet'], ['audio-capture', 'micrófono']]) {
  const {Recognition, made} = fakeRecognition();
  const states = [];
  const voice = new SenaVoiceInput({Recognition, onState: (m, s) => states.push([m, s])});
  voice.start();
  made[0].onerror({error});
  assert.ok(states.at(-1)[0].includes(expected), `${error}: ${states.at(-1)[0]}`);
  assert.equal(states.at(-1)[1], 'error');
}
{
  // Terminó sin oír nada: se dice, no se queda callado.
  const {Recognition, made} = fakeRecognition();
  const states = [];
  const voice = new SenaVoiceInput({Recognition, onState: (m, s) => states.push([m, s])});
  voice.start();
  made[0].onend();
  assert.ok(states.at(-1)[0].includes('No se escuchó'));
  // Navegador sin reconocimiento de voz.
  const none = new SenaVoiceInput({Recognition: null, onState: (m, s) => states.push([m, s])});
  assert.equal(none.start(), false);
  assert.ok(states.at(-1)[0].includes('Chrome o Edge'));
}
console.log('voz a seña: ok');
