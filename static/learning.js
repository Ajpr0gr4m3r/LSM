"use strict";
class SenaMathPractice {
  constructor(random = Math.random) {
    this.random = random;
    this.total = 0;
    this.correct = 0;
  }
  next(mode = "add") {
    const operation =
      mode === "mixed" ? (this.random() < 0.5 ? "add" : "subtract") : mode;
    const a = Math.floor(this.random() * 11);
    const b = Math.floor(
      this.random() * (operation === "add" ? 11 - a : a + 1),
    );
    this.question = {
      a,
      b,
      operation,
      answer: operation === "add" ? a + b : a - b,
    };
    this.answered = false;
    return this.question;
  }
  check(value) {
    if (
      String(value).trim() === "" ||
      !Number.isInteger(Number(value)) ||
      Number(value) < 0 ||
      Number(value) > 10
    )
      return { valid: false };
    const correct = Number(value) === this.question.answer;
    if (!this.answered) {
      this.total++;
      this.correct += Number(correct);
      this.answered = true;
    }
    return { valid: true, correct };
  }
}
const mathPractice = new SenaMathPractice();
function learningNext() {
  const q = mathPractice.next($("learning-operation").value);
  $("learning-question").textContent =
    `${q.a} ${q.operation === "add" ? "+" : "−"} ${q.b} = ?`;
  $("learning-answer").value = "";
  $("learning-feedback").textContent = "";
  delete $("learning-feedback").dataset.state;
}
function learningOpen() {
  if (!mathPractice.question) learningNext();
}
function learningRead() {
  const q = mathPractice.question;
  automaticSpeech.enqueue(
    `¿Cuánto es ${q.a} ${q.operation === "add" ? "más" : "menos"} ${q.b}?`,
    "es-MX",
  );
}
if (typeof document !== "undefined") {
  const words = [
    "Uno",
    "Dos",
    "Tres",
    "Cuatro",
    "Cinco",
    "Seis",
    "Siete",
    "Ocho",
    "Nueve",
    "Diez",
  ];
  for (const [index, word] of words.entries()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "number-tile secondary";
    const numeral = document.createElement("strong");
    numeral.textContent = index + 1;
    const label = document.createElement("span");
    label.textContent = word;
    button.append(numeral, label);
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      automaticSpeech.enqueue(word, "es-MX");
      for (const tile of $("learning-numbers").children)
        tile.setAttribute("aria-pressed", String(tile === button));
      $("learning-number-status").textContent =
        `${index + 1} · ${word}. Abre la lección para ver su seña.`;
    });
    $("learning-numbers").append(button);
  }
  $("learning-open-video").addEventListener("click", () => {
    const host = $("learning-video");
    host.hidden = !host.hidden;
    if (host.hidden) {
      host.replaceChildren();
      return;
    }
    const frame = document.createElement("iframe");
    frame.title = "Números del 1 al 10 en Lengua de Señas Mexicana";
    frame.src = "https://www.youtube-nocookie.com/embed/j4N7CqYAM9o";
    frame.loading = "lazy";
    frame.allowFullscreen = true;
    frame.referrerPolicy = "strict-origin-when-cross-origin";
    host.append(frame);
  });
  $("learning-answer-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const result = mathPractice.check($("learning-answer").value);
    $("learning-feedback").textContent = !result.valid
      ? "Escribe un número entero entre 0 y 10."
      : result.correct
        ? "¡Correcto! Puedes pasar al siguiente ejercicio."
        : "Todavía no. Cuenta de nuevo y vuelve a intentarlo.";
    $("learning-feedback").dataset.state = !result.valid
      ? "invalid"
      : result.correct
        ? "correct"
        : "error";
    $("learning-score").textContent =
      `${mathPractice.correct} ${mathPractice.correct === 1 ? "acierto" : "aciertos"} en el primer intento de ${mathPractice.total} ${mathPractice.total === 1 ? "ejercicio" : "ejercicios"}`;
  });
  $("learning-next").addEventListener("click", learningNext);
  $("learning-read").addEventListener("click", learningRead);
  $("learning-operation").addEventListener("change", learningNext);
  document.addEventListener("sena:navigate", (event) => {
    if (event.detail.view !== "learning") {
      $("learning-video").replaceChildren();
      $("learning-video").hidden = true;
    }
  });
}

// ── Lecciones por situación ──────────────────────────────────────────────────
const lessonBook = typeof SenaLessonBook !== 'undefined' ? new SenaLessonBook() : null;
let lessonOpenId = null, practiceRun = null;
function lessonLabels() { return (typeof profile === 'function' && profile()?.model?.labels) || []; }
function lessonStars() { try { return JSON.parse(localStorage.getItem('sena-lesson-stars') || '{}'); } catch (_) { return {}; } }
function saveLessonStar(lessonId, phraseIndex) {
  const stars = lessonStars(); stars[`${lessonId}:${phraseIndex}`] = true;
  try { localStorage.setItem('sena-lesson-stars', JSON.stringify(stars)); } catch (_) {}
}
function lessonNode(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function renderLessonTiles() {
  if (!lessonBook) return;
  const labels = lessonLabels(), stars = lessonStars(), host = $('lesson-tiles');
  host.replaceChildren();
  let total = 0;
  for (const lesson of lessonBook.lessons) {
    const earned = lesson.phrases.filter((_, i) => stars[`${lesson.id}:${i}`]).length;
    const ready = lesson.phrases.filter(p => lessonBook.practicable(p, labels)).length;
    total += earned;
    const tile = lessonNode('button', undefined, 'lesson-tile');
    tile.type = 'button'; tile.setAttribute('role', 'listitem');
    tile.append(lessonNode('span', lesson.icon, 'lesson-icon'), lessonNode('strong', lesson.title),
      lessonNode('span', `${'⭐'.repeat(earned) || '☆'} · ${ready} de ${lesson.phrases.length} frases para practicar`, 'help'));
    tile.addEventListener('click', () => openLesson(lesson.id));
    host.append(tile);
  }
  $('lessons-stars').textContent = total ? `Llevas ${total} ${total === 1 ? 'estrella' : 'estrellas'}. ¡Sigue así!` : '';
  const missing = lessonBook.missing(labels);
  $('lessons-missing').replaceChildren(...(missing.length
    ? missing.map(item => lessonNode('li', `${item.text}${item.uses > 1 ? ` (${item.uses} frases)` : ''}`, 'chip'))
    : [lessonNode('li', 'Todas las señas de las lecciones ya están en el modelo.', 'help')]));
}
function openLesson(id) {
  const lesson = lessonBook.lessons.find(item => item.id === id);
  if (!lesson) return;
  lessonOpenId = id;
  const labels = lessonLabels(), stars = lessonStars();
  $('lesson-title').textContent = `${lesson.icon} ${lesson.title}`;
  $('lesson-goal').textContent = lesson.goal;
  const list = $('lesson-phrases');
  list.replaceChildren();
  lesson.phrases.forEach((phrase, index) => {
    const item = lessonNode('li', undefined, 'lesson-phrase');
    const head = lessonNode('p', `${stars[`${id}:${index}`] ? '⭐ ' : ''}${phrase.text}`, 'lesson-phrase-text');
    const signs = lessonNode('div', undefined, 'chips');
    for (const step of lessonBook.plan(phrase, labels))
      signs.append(lessonNode('span', step.label ? step.text : `${step.text} · por grabar`, step.label ? 'chip' : 'chip chip-muted'));
    if (phrase.spell) signs.append(lessonNode('span', '+ deletrea tu nombre', 'chip chip-muted'));
    const actions = lessonNode('div', undefined, 'input-row');
    const practice = lessonNode('button', 'Practicar con la cámara', 'primary');
    practice.type = 'button';
    practice.disabled = !lessonBook.practicable(phrase, labels);
    if (practice.disabled) practice.title = 'Faltan señas por grabar para esta frase.';
    practice.addEventListener('click', () => startPractice(id, index));
    const show = lessonNode('button', 'Mostrar', 'secondary'); show.type = 'button';
    show.addEventListener('click', () => showPhrase(phrase.text));
    const listen = lessonNode('button', 'Escuchar', 'text-button'); listen.type = 'button';
    listen.addEventListener('click', () => automaticSpeech.enqueue(phrase.text, 'es-MX'));
    actions.append(practice, show, listen);
    item.append(head, signs, actions);
    list.append(item);
  });
  $('lesson-tiles').hidden = true;
  $('lesson-detail').hidden = false;
  $('lesson-detail').scrollIntoView?.({ block: 'start' });
}
function closeLesson() {
  lessonOpenId = null;
  $('lesson-detail').hidden = true;
  $('lesson-tiles').hidden = false;
  renderLessonTiles();
}
function showPhrase(text) {
  $('show-phrase-text').textContent = text;
  $('show-phrase-dialog').showModal();
}
function renderPractice() {
  const banner = $('practice-banner');
  if (!practiceRun) { banner.hidden = true; return; }
  banner.hidden = false;
  const lesson = lessonBook.lessons.find(item => item.id === practiceRun.lessonId);
  const phrase = lesson.phrases[practiceRun.phraseIndex];
  if (practiceRun.done) {
    $('practice-text').textContent = `¡Lo lograste! ⭐ «${phrase.text}»`;
    $('practice-progress').textContent = 'Ganaste una estrella. Vuelve a la lección para seguir con otra frase.';
    return;
  }
  $('practice-text').textContent = `Haz la seña: «${practiceRun.current.text}»`;
  $('practice-progress').textContent = `Frase: ${phrase.text} · seña ${practiceRun.position + 1} de ${practiceRun.steps.length}. Activa la cámara si está apagada.`;
}
function startPractice(lessonId, phraseIndex) {
  const lesson = lessonBook.lessons.find(item => item.id === lessonId);
  const steps = lessonBook.plan(lesson.phrases[phraseIndex], lessonLabels());
  if (!steps.every(step => step.label)) return;
  practiceRun = new SenaPracticeRun(lessonId, phraseIndex, steps);
  renderPractice();
  // El reto siempre es de seña a voz, aunque el Traductor se hubiera dejado en «Voz a seña».
  navigateStudio('translator').then(() => {
    if (typeof translatorDirection === 'function' && $('translator-sign-pane').hidden) return translatorDirection(false);
  });
}
if (typeof document !== 'undefined' && lessonBook) {
  $('lesson-close').addEventListener('click', closeLesson);
  $('show-phrase-close').addEventListener('click', () => $('show-phrase-dialog').close());
  $('show-phrase-speak').addEventListener('click', () => automaticSpeech.enqueue($('show-phrase-text').textContent, 'es-MX'));
  $('practice-back').addEventListener('click', () => {
    const lessonId = practiceRun?.lessonId;
    practiceRun = null; renderPractice();
    navigateStudio('learning').then(() => { if (lessonId) openLesson(lessonId); });
  });
  $('practice-cancel').addEventListener('click', () => { practiceRun = null; renderPractice(); });
  document.addEventListener('sena:confirmed', event => {
    if (!practiceRun || practiceRun.done) return;
    const outcome = practiceRun.confirm(event.detail);
    if (outcome === 'done') {
      saveLessonStar(practiceRun.lessonId, practiceRun.phraseIndex);
      automaticSpeech.enqueue('¡Muy bien!', 'es-MX');
    }
    if (outcome) renderPractice();
  });
  document.addEventListener('sena:navigate', event => {
    if (event.detail.view === 'learning') { if (lessonOpenId) openLesson(lessonOpenId); else renderLessonTiles(); }
    if (event.detail.view !== 'translator' && practiceRun?.done) { practiceRun = null; }
    renderPractice();
  });
}
