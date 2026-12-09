'use strict';
// Lecciones por situación para alumnos sordos de primaria y secundaria.
//
// Cada frase lleva las señas en el orden en que se hacen (glosa LSM). Las que el
// modelo activo ya reconoce se practican con la cámara; las demás quedan en la
// lista «por grabar» para el equipo. Para agregar una lección basta con añadir
// un objeto aquí: el resto (estrellas, lista por grabar, práctica) es automático.

const SENA_LESSONS = [
  {
    id: 'saludar', title: 'Saludar y presentarme',
    goal: 'Saluda, di tu nombre y pregunta el de la otra persona.',
    phrases: [
      { text: 'Hola, buenos días.', signs: ['Hola', 'Buenos días'] },
      { text: 'Buenas tardes.', signs: ['Buenas tardes'] },
      { text: 'Me llamo… (deletrea tu nombre).', signs: ['Me llamo'], spell: true },
      { text: '¿Cómo te llamas?', signs: ['¿Cómo te llamas?'] },
      { text: '¿Cómo estás?', signs: ['¿Cómo estás?'] },
      { text: 'Hola, ¿cómo estás?', signs: ['Hola', '¿Cómo estás?'] },
      { text: 'Bien, gracias.', signs: ['Bien', 'Gracias'] },
      { text: 'Yo bien, ¿y tú?', signs: ['Yo', 'Bien', 'Tú'] },
      { text: 'Mucho gusto.', signs: ['Mucho gusto'] },
      { text: 'Adiós.', signs: ['Adiós'] },
    ],
  },
  {
    id: 'escuela', title: 'En la escuela',
    goal: 'Pide ayuda al maestro y habla con tus compañeros.',
    phrases: [
      { text: 'Hoy voy a la escuela.', signs: ['Hoy', 'Ir', 'Escuela'] },
      { text: 'No sé.', signs: ['No', 'Saber'] },
      { text: '¿Me ayudas?', signs: ['Ayudar'] },
      { text: '¿Dónde está el baño?', signs: ['Baño', 'Dónde'] },
      { text: 'Perdón.', signs: ['Perdón'] },
      { text: 'Sí, ahora.', signs: ['Sí', 'Ahora'] },
    ],
  },
  {
    id: 'ubicacion', title: 'Llegar a un lugar',
    goal: 'Pregunta cómo llegar y di a dónde quieres ir.',
    phrases: [
      { text: '¿Dónde está mi casa?', signs: ['Casa', 'Dónde'] },
      { text: 'Quiero ir a la escuela.', signs: ['Querer', 'Ir', 'Escuela'] },
      { text: '¿Dónde está el hospital?', signs: ['Hospital', 'Dónde'] },
      { text: 'Me perdí. ¿Me ayuda?', signs: ['Perdido', 'Ayudar'] },
      { text: '¿Cuándo llega el camión?', signs: ['Camión', 'Cuándo'] },
    ],
  },
  {
    id: 'hospital', title: 'En el hospital',
    goal: 'Explica cómo te sientes y pide que te escriban.',
    phrases: [
      { text: 'Me duele aquí.', signs: ['Dolor'] },
      { text: 'Necesito un doctor.', signs: ['Necesitar', 'Doctor'] },
      { text: 'Soy sordo. Escríbame, por favor.', signs: ['Yo', 'Sordo', 'Escribir', 'Por favor'] },
      { text: 'Llame a mi mamá.', signs: ['Llamar', 'Mamá'] },
      { text: 'Tengo alergia.', signs: ['Tener', 'Alergia'] },
      { text: 'Estoy mal.', signs: ['Mal'] },
    ],
  },
  {
    id: 'ayuda', title: 'Pedir ayuda',
    goal: 'Pide ayuda rápido en una emergencia.',
    phrases: [
      { text: '¡Ayuda!', signs: ['Ayuda'] },
      { text: 'Llamen una ambulancia.', signs: ['Ambulancia'] },
      { text: 'Hubo un accidente.', signs: ['Accidente'] },
      { text: 'Llamen a la policía.', signs: ['Policía'] },
      { text: 'Estoy bien.', signs: ['Bien'] },
    ],
  },
  {
    id: 'comer', title: 'Comer y comprar',
    goal: 'Pide comida y pregunta precios.',
    phrases: [
      { text: 'Tengo hambre.', signs: ['Tener', 'Hambre'] },
      { text: 'Quiero comer.', signs: ['Querer', 'Comer'] },
      { text: '¿Cuánto cuesta?', signs: ['Cuánto'] },
      { text: 'Quiero comprar.', signs: ['Querer', 'Comprar'] },
      { text: 'Gracias.', signs: ['Gracias'] },
    ],
  },
];

class SenaLessonBook {
  constructor(lessons = SENA_LESSONS) { this.lessons = lessons; }
  static key(text) {
    return String(text || '').toLocaleLowerCase('es-MX').normalize('NFD').replace(/[̀-ͯ¿?¡!.,]/g, '').trim();
  }
  // Señas del modelo activo (texto → etiqueta) para saber qué se puede practicar.
  known(labels = []) {
    return new Map(labels.map(label => [SenaLessonBook.key(label.text), label]));
  }
  // Para cada seña de una frase: la etiqueta del modelo o null si falta grabarla.
  plan(phrase, labels) {
    const known = this.known(labels);
    return phrase.signs.map(text => ({ text, label: known.get(SenaLessonBook.key(text)) || null }));
  }
  practicable(phrase, labels) {
    return this.plan(phrase, labels).every(item => item.label);
  }
  // Señas que faltan grabar para todas las lecciones, con cuántas frases las usan.
  missing(labels) {
    const known = this.known(labels), counts = new Map();
    for (const lesson of this.lessons) for (const phrase of lesson.phrases) for (const text of phrase.signs)
      if (!known.has(SenaLessonBook.key(text))) counts.set(text, (counts.get(text) || 0) + 1);
    return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'es')).map(([text, uses]) => ({ text, uses }));
  }
}

// Reto en curso: avanza seña por seña cuando el Traductor confirma la esperada.
class SenaPracticeRun {
  constructor(lessonId, phraseIndex, steps) {
    this.lessonId = lessonId; this.phraseIndex = phraseIndex; this.steps = steps; this.position = 0;
  }
  get current() { return this.steps[this.position] || null; }
  get done() { return this.position >= this.steps.length; }
  // Devuelve 'next' si acertó y aún faltan señas, 'done' al terminar, null si no era la esperada.
  // Una seña compuesta del modelo («Hola, ¿cómo estás?») cubre varias señas seguidas.
  confirm(sign) {
    const current = this.current;
    if (!current || !sign) return null;
    const said = SenaLessonBook.key(sign.text);
    let covered = 0;
    if (sign.id === current.label.id || said === SenaLessonBook.key(current.text)) covered = 1;
    else {
      let joined = '';
      for (let i = this.position; i < this.steps.length && !covered; i++) {
        joined = `${joined} ${SenaLessonBook.key(this.steps[i].text)}`.trim();
        if (i > this.position && joined === said) covered = i - this.position + 1;
      }
    }
    if (!covered) return null;
    this.position += covered;
    return this.done ? 'done' : 'next';
  }
}

// ── Matemáticas para alumnos sordos ─────────────────────────────────────────
// Todo se resuelve con la vista: puntos en marcos de diez, monedas dibujadas y
// botones grandes. No depende del sonido. Si el modelo activo reconoce el
// número, también se puede contestar con la seña.
const SENA_NUMBER_WORDS = ['Cero', 'Uno', 'Dos', 'Tres', 'Cuatro', 'Cinco', 'Seis', 'Siete', 'Ocho', 'Nueve', 'Diez'];

class SenaMathGames {
  constructor(random = Math.random) {
    this.random = random;
    this.scores = {};
  }
  int(low, high) { return low + Math.floor(this.random() * (high - low + 1)); }
  // Cuatro opciones distintas cercanas a la respuesta, en orden ascendente.
  choices(answer, low, high, count = 4) {
    const options = new Set([answer]);
    for (let spread = 1; options.size < count && spread <= high - low; spread++)
      for (const value of [answer - spread, answer + spread])
        if (value >= low && value <= high && options.size < count && this.random() < .8) options.add(value);
    for (let value = low; options.size < count && value <= high; value++) options.add(value);
    return [...options].sort((a, b) => a - b);
  }
  count(max = 10) {
    const n = this.int(1, max);
    return { kind: 'count', n, answer: n };
  }
  compare(max = 10) {
    const left = this.int(1, max);
    let right = this.int(1, max - 1);
    if (right >= left) right += 1;
    return { kind: 'compare', left, right, answer: left > right ? 'left' : 'right' };
  }
  // Monedas mexicanas de 1, 2, 5 y 10 pesos; el total no pasa de 20.
  money() {
    const coins = [];
    const pieces = this.int(2, 4);
    while (coins.length < pieces) {
      const value = [1, 2, 5, 10][this.int(0, 3)];
      if (coins.reduce((sum, c) => sum + c, 0) + value <= 20) coins.push(value);
      else if (coins.length >= 2) break;
    }
    coins.sort((a, b) => b - a);
    const answer = coins.reduce((sum, c) => sum + c, 0);
    return { kind: 'money', coins, answer, choices: this.choices(answer, 1, 20) };
  }
  // Solo el primer intento cuenta como acierto; se puede reintentar sin límite.
  record(kind, question, correct) {
    const score = this.scores[kind] || (this.scores[kind] = { correct: 0, total: 0 });
    if (!question.answered) {
      score.total += 1;
      score.correct += Number(correct);
      question.answered = true;
    }
    return score;
  }
}

if (typeof module !== 'undefined') module.exports = { SENA_LESSONS, SenaLessonBook, SenaPracticeRun, SenaMathGames, SENA_NUMBER_WORDS };
