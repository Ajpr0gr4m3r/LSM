'use strict';
// Lecciones: qué frases se pueden practicar, qué falta grabar y cómo avanza un reto.
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { SENA_LESSONS, SenaLessonBook, SenaPracticeRun } = require('../static/lessons.js');

const labels = [{ id: 'hola', text: 'Hola' }, { id: 'bd', text: 'Buenos días' }, { id: 'gracias', text: 'Gracias' }];

test('una frase se practica solo si el modelo conoce todas sus señas', () => {
  const book = new SenaLessonBook();
  const saludar = SENA_LESSONS.find(l => l.id === 'saludar');
  assert.ok(book.practicable(saludar.phrases[0], labels));            // Hola, buenos días
  assert.ok(!book.practicable(saludar.phrases.find(p => p.text === 'Bien, gracias.'), labels)); // Bien (falta)
  assert.equal(book.plan(saludar.phrases[0], labels)[1].label.id, 'bd');
});

test('la lista por grabar no incluye señas ya entrenadas y cuenta usos', () => {
  const missing = new SenaLessonBook().missing(labels);
  assert.ok(!missing.some(m => m.text === 'Hola'));
  const ayudar = missing.find(m => m.text === 'Ayudar');
  assert.ok(ayudar && ayudar.uses >= 2);
});

test('el reto avanza seña por seña y termina', () => {
  const book = new SenaLessonBook();
  const run = new SenaPracticeRun('saludar', 0, book.plan(SENA_LESSONS[0].phrases[0], labels));
  assert.equal(run.confirm({ id: 'gracias', text: 'Gracias' }), null);   // no era la esperada
  assert.equal(run.confirm({ id: 'hola', text: 'Hola' }), 'next');
  assert.equal(run.confirm({ id: 'bd', text: 'Buenos días' }), 'done');
  assert.ok(run.done);
});

test('una seña compuesta del modelo cubre las señas de la frase', () => {
  const book = new SenaLessonBook();
  const phrase = SENA_LESSONS[0].phrases.find(p => p.text === 'Hola, ¿cómo estás?');
  const known = [...labels, { id: 'ce', text: '¿Cómo estás?' }];
  const run = new SenaPracticeRun('saludar', 0, book.plan(phrase, known));
  assert.equal(run.confirm({ id: 'hce', text: 'Hola, ¿cómo estás?' }), 'done');
});

const { SenaMathGames, SENA_NUMBER_WORDS } = require('../static/lessons.js');

test('las lecciones no usan calcomanías (emoji)', () => {
  const text = JSON.stringify(SENA_LESSONS);
  assert.ok(!/\p{Extended_Pictographic}/u.test(text));
});

test('matemáticas: contar, comparar y dinero dan ejercicios válidos', () => {
  let seed = 7;
  const games = new SenaMathGames(() => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296));
  for (let i = 0; i < 300; i++) {
    const count = games.count(10);
    assert.ok(count.n >= 1 && count.n <= 10 && count.answer === count.n);
    const compare = games.compare(10);
    assert.notEqual(compare.left, compare.right);
    assert.equal(compare.answer, compare.left > compare.right ? 'left' : 'right');
    const money = games.money();
    assert.ok(money.coins.length >= 2 && money.coins.every(c => [1, 2, 5, 10].includes(c)));
    assert.equal(money.answer, money.coins.reduce((a, b) => a + b, 0));
    assert.ok(money.answer <= 20);
    assert.equal(money.choices.length, 4);
    assert.ok(money.choices.includes(money.answer));
    assert.equal(new Set(money.choices).size, 4);
  }
  assert.equal(SENA_NUMBER_WORDS[7], 'Siete');
});

test('matemáticas: solo el primer intento cuenta como acierto', () => {
  const games = new SenaMathGames(() => .3);
  const q = games.count();
  games.record('count', q, false);
  const score = games.record('count', q, true);
  assert.deepEqual(score, { correct: 0, total: 1 });
});
