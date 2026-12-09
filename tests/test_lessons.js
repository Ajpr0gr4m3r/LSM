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
