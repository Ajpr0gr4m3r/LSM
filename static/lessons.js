'use strict';
// Lecciones por situación para alumnos sordos de primaria y secundaria.
//
// Cada frase lleva las señas en el orden en que se hacen (glosa LSM). Las que el
// modelo activo ya reconoce se practican con la cámara; las demás quedan en la
// lista «por grabar» para el equipo. Para agregar una lección basta con añadir
// un objeto aquí: el resto (estrellas, lista por grabar, práctica) es automático.

const SENA_LESSONS = [
  {
    id: 'saludar', icon: '👋', title: 'Saludar y presentarme',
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
    id: 'escuela', icon: '🏫', title: 'En la escuela',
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
    id: 'ubicacion', icon: '🗺️', title: 'Llegar a un lugar',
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
    id: 'hospital', icon: '🏥', title: 'En el hospital',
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
    id: 'ayuda', icon: '🆘', title: 'Pedir ayuda',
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
    id: 'comer', icon: '🍎', title: 'Comer y comprar',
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

if (typeof module !== 'undefined') module.exports = { SENA_LESSONS, SenaLessonBook, SenaPracticeRun };
