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
  if (typeof mathFrames === "function") {
    $("learning-figure").replaceChildren(q.operation === "add" ? mathSum(q.a, q.b) : mathFrames(q.a, q.b));
    mathKeypad($("learning-keypad"), 0, 10, (value) => {
      $("learning-answer").value = value;
      $("learning-answer-form").requestSubmit();
    });
    mathSignButton($("learning-sign-answer"), q.answer, `${q.a} ${q.operation === "add" ? "+" : "−"} ${q.b}`, "learning-practice-panel");
  }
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
      for (const tile of $("learning-numbers").children)
        tile.setAttribute("aria-pressed", String(tile === button));
      // Para alumnos sordos: cantidad con puntos, sin depender del sonido.
      $("learning-number-show").hidden = false;
      $("learning-number-digit").textContent = index + 1;
      $("learning-number-figure").replaceChildren(mathFrames(index + 1));
      $("learning-number-status").textContent =
        `${index + 1} · ${word}. Mira el video para ver su seña en LSM.`;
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
    if (result.valid) mathMark($("learning-keypad"), Number($("learning-answer").value), result.correct);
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
    const bar = lessonNode('span', undefined, 'lesson-progress');
    const fill = lessonNode('span'); fill.style.setProperty('--done', `${Math.round(earned / lesson.phrases.length * 100)}%`);
    bar.append(fill);
    tile.append(lessonNode('strong', lesson.title), lessonNode('span', lesson.goal, 'help'), bar,
      lessonNode('span', `${earned} de ${lesson.phrases.length} logradas · ${ready} para practicar`, 'lesson-count'));
    tile.addEventListener('click', () => openLesson(lesson.id));
    host.append(tile);
  }
  $('lessons-stars').textContent = total ? `Llevas ${total} ${total === 1 ? 'frase lograda' : 'frases logradas'}. ¡Sigue así!` : '';
  const missing = lessonBook.missing(labels);
  // Números para contestar con señas en Matemáticas.
  const known = lessonBook.known(labels);
  const mathKnown = new Set(mathModelLabels().map(label => SenaLessonBook.key(label.text)));
  const numbers = SENA_NUMBER_WORDS.slice(1).filter(word => !known.has(SenaLessonBook.key(word)) && !mathKnown.has(SenaLessonBook.key(word)));
  const chips = missing.map(item => lessonNode('li', `${item.text}${item.uses > 1 ? ` (${item.uses} frases)` : ''}`, 'chip'));
  if (numbers.length) chips.push(lessonNode('li', numbers.length === 10 ? 'Números Uno a Diez (Matemáticas)' : `${numbers.join(', ')} (Matemáticas)`, 'chip'));
  $('lessons-missing').replaceChildren(...(chips.length ? chips
    : [lessonNode('li', 'Todas las señas de las lecciones ya están en el modelo.', 'help')]));
}
// Para maestros (modo administrador): estado del modelo de números y reentrenamiento.
function renderMathModelAdmin() {
  const info = typeof state !== 'undefined' ? state?.math_model : null, box = $('math-model-admin');
  if (!box) return;
  box.hidden = !(info && 'available' in info);
  if (box.hidden) return;
  const test = info.test, other = info.otras_senas;
  $('math-model-status').textContent = info.available
    ? `Reconoce: ${info.labels.map(item => item.text).join(', ')}. En tomas reales de prueba confirmó bien ${test.aceptadas - test.falsas_aceptadas} de ${test.tomas}`
      + ` y mal ${test.falsas_aceptadas}; las demás dicen «Seña no encontrada».`
      + (other ? ` Otras señas del dataset confundidas con un número: ${(100 * other.tasa).toFixed(1)} %.` : '')
      + ' Nueve y Diez llevan movimiento y todavía no se leen.'
    : 'Todavía no hay modelo de números: entrena para habilitar «Contestar con señas».';
  $('math-model-train').disabled = !!info.training;
  $('math-model-train').textContent = info.training ? 'Entrenando…' : 'Generar 250 variaciones y entrenar';
  $('math-model-log').textContent = (info.log || []).join('\n');
}
function openLesson(id) {
  const lesson = lessonBook.lessons.find(item => item.id === id);
  if (!lesson) return;
  lessonOpenId = id;
  const labels = lessonLabels(), stars = lessonStars();
  $('lesson-title').textContent = lesson.title;
  $('lesson-goal').textContent = lesson.goal;
  const list = $('lesson-phrases');
  list.replaceChildren();
  lesson.phrases.forEach((phrase, index) => {
    const item = lessonNode('li', undefined, 'lesson-phrase');
    const head = lessonNode('p', phrase.text, 'lesson-phrase-text');
    if (stars[`${id}:${index}`]) { head.append(lessonNode('span', 'Lograda', 'lesson-done')); item.classList.add('is-done'); }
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
  const phraseText = practiceRun.title || lesson.phrases[practiceRun.phraseIndex].text;
  $('practice-back').textContent = practiceRun.math ? 'Volver a Matemáticas' : 'Volver a la lección';
  if (practiceRun.done) {
    $('practice-text').textContent = `¡Lo lograste! «${phraseText}»`;
    $('practice-progress').textContent = practiceRun.math ? 'Respuesta correcta. Vuelve a Matemáticas para otro ejercicio.'
      : 'Frase lograda. Vuelve a la lección para seguir con otra frase.';
    return;
  }
  $('practice-text').textContent = `Haz la seña: «${practiceRun.current.text}»`;
  $('practice-progress').textContent = practiceRun.mathModel
    ? `Ejercicio: ${phraseText}. Haz el número con una mano, a la altura del pecho, y sostenlo un momento. Activa la cámara si está apagada.`
    : `${practiceRun.math ? 'Ejercicio' : 'Frase'}: ${phraseText} · seña ${practiceRun.position + 1} de ${practiceRun.steps.length}. Activa la cámara si está apagada.`;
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
    const run = practiceRun;
    practiceRun = null; renderPractice();
    navigateStudio('learning').then(() => {
      if (run?.math) mathAfterSign(run);
      else if (run?.lessonId) openLesson(run.lessonId);
    });
  });
  $('practice-cancel').addEventListener('click', () => { practiceRun = null; renderPractice(); });
  document.addEventListener('sena:confirmed', event => {
    if (!practiceRun || practiceRun.done) return;
    const outcome = practiceRun.confirm(event.detail);
    if (outcome === 'done') {
      if (!practiceRun.math) saveLessonStar(practiceRun.lessonId, practiceRun.phraseIndex);
      automaticSpeech.enqueue('¡Muy bien!', 'es-MX');
    }
    if (outcome) renderPractice();
  });
  document.addEventListener('sena:navigate', event => {
    if (event.detail.view === 'learning') { if (lessonOpenId) openLesson(lessonOpenId); else renderLessonTiles(); renderMathModelAdmin(); }
    if (event.detail.view !== 'translator' && practiceRun?.done) { practiceRun = null; }
    renderPractice();
  });
}

// ── Matemáticas visuales para alumnos sordos ────────────────────────────────
const mathGames = typeof SenaMathGames !== 'undefined' ? new SenaMathGames() : null;
const mathCurrent = {};
// Marcos de diez: la forma más clara de ver una cantidad sin contar de uno en uno.
// «crossed» tacha los últimos puntos (restas).
function mathFrames(n, crossed = 0, tone = '') {
  const wrap = lessonNode('div', undefined, 'ten-frames');
  wrap.setAttribute('role', 'img');
  wrap.setAttribute('aria-label', crossed ? `${n} puntos, ${crossed} tachados` : `${n} puntos`);
  const frames = Math.max(1, Math.ceil(n / 10));
  for (let f = 0; f < frames; f++) {
    const frame = lessonNode('div', undefined, `ten-frame${tone ? ` ${tone}` : ''}`);
    for (let i = 0; i < 10; i++) {
      const index = f * 10 + i;
      const cell = lessonNode('span', undefined, 'ten-cell');
      if (index < n) cell.classList.add('is-dot');
      if (index < n && index >= n - crossed) cell.classList.add('is-crossed');
      frame.append(cell);
    }
    wrap.append(frame);
  }
  return wrap;
}
function mathSum(a, b) {
  const row = lessonNode('div', undefined, 'math-sum');
  row.append(mathFrames(a), lessonNode('span', '+', 'math-sign'), mathFrames(b, 0, 'is-second'));
  return row;
}
function mathKeypad(host, low, high, onPick, values = null) {
  host.replaceChildren();
  for (const value of values || Array.from({ length: high - low + 1 }, (_, i) => low + i)) {
    const button = lessonNode('button', String(value), 'math-key');
    button.type = 'button';
    button.dataset.value = value;
    button.addEventListener('click', () => onPick(value));
    host.append(button);
  }
}
function mathMark(host, value, correct) {
  for (const key of host.children) {
    if (Number(key.dataset.value) !== value) continue;
    key.classList.toggle('is-correct', correct);
    key.classList.toggle('is-wrong', !correct);
  }
}
function mathFeedback(id, correct, score, text) {
  const node = $(id);
  node.dataset.state = correct ? 'correct' : 'error';
  node.textContent = text || (correct ? '¡Correcto!' : 'Casi. Cuenta otra vez y vuelve a intentarlo.');
  $(id.replace('feedback', 'score')).textContent = `${score.correct} de ${score.total} al primer intento`;
}
// Números que reconoce el modelo de Matemáticas (math_lsm.py), aparte del modelo general.
function mathModelLabels() { return (typeof state !== 'undefined' && state?.math_model?.labels) || []; }
// Mientras un ejercicio espera la respuesta, la cámara lee solo números (app.js envía math: true).
function mathReadingActive() { return !!(practiceRun && practiceRun.mathModel && !practiceRun.done); }
// Contestar con señas: solo si un modelo reconoce ese número; si no, se contesta tocando.
function mathSignButton(button, answer, title, panel) {
  const word = SENA_NUMBER_WORDS[answer];
  const wanted = SenaLessonBook.key(word || '');
  const mathLabel = answer >= 1 && answer <= 10 ? mathModelLabels().find(item => SenaLessonBook.key(item.text) === wanted) : null;
  const label = mathLabel || (answer >= 1 && answer <= 10 && lessonBook ? lessonBook.known(lessonLabels()).get(wanted) : null);
  button.hidden = !label;
  button.onclick = !label ? null : () => {
    practiceRun = new SenaPracticeRun('matematicas', 0, [{ text: word, label }]);
    Object.assign(practiceRun, { math: true, mathModel: !!mathLabel, title: `${title} = ${answer}`, panel });
    renderPractice();
    navigateStudio('translator').then(() => {
      if (typeof translatorDirection === 'function' && $('translator-sign-pane').hidden) return translatorDirection(false);
    });
  };
}
function mathAfterSign(run) {
  const tab = document.querySelector(`[data-learning-panel="${run.panel}"]`);
  if (tab) tab.click();
  if (run.done && run.panel === 'learning-dictation-panel') {
    $('dictation-status').textContent = `¡Correcto! El alumno contestó con señas: ${run.title}.`;
  }
  if (run.done && run.panel === 'learning-count-panel') {
    const q = mathCurrent.count;
    mathFeedback('math-count-feedback', true, mathGames.record('count', q, true), '¡Correcto! Lo contestaste con señas.');
  }
  $(run.panel)?.scrollIntoView?.({ block: 'start' });
}
function mathCount() {
  const q = mathCurrent.count = mathGames.count(10);
  $('math-count-figure').replaceChildren(mathFrames(q.n));
  $('math-count-feedback').textContent = '';
  mathKeypad($('math-count-keypad'), 1, 10, value => {
    const correct = value === q.answer;
    mathMark($('math-count-keypad'), value, correct);
    mathFeedback('math-count-feedback', correct, mathGames.record('count', q, correct));
  });
  mathSignButton($('math-count-sign'), q.answer, '¿Cuántos puntos hay?', 'learning-count-panel');
}
function mathCompare() {
  const q = mathCurrent.compare = mathGames.compare(10);
  const host = $('math-compare-options');
  host.replaceChildren();
  for (const side of ['left', 'right']) {
    const button = lessonNode('button', undefined, 'math-compare-option');
    button.type = 'button';
    button.append(mathFrames(q[side]));
    button.addEventListener('click', () => {
      const correct = side === q.answer;
      button.classList.toggle('is-correct', correct);
      button.classList.toggle('is-wrong', !correct);
      mathFeedback('math-compare-feedback', correct, mathGames.record('compare', q, correct),
        correct ? `¡Correcto! ${q[q.answer]} es mayor que ${q[side === 'left' ? 'right' : 'left']}.` : 'Ese grupo tiene menos. Compara otra vez.');
    });
    host.append(button);
  }
  $('math-compare-feedback').textContent = '';
}
function mathMoney() {
  const q = mathCurrent.money = mathGames.money();
  const host = $('math-money-coins');
  host.replaceChildren();
  for (const value of q.coins) {
    const coin = lessonNode('span', `$${value}`, `coin coin-${value}`);
    coin.setAttribute('aria-label', `moneda de ${value} ${value === 1 ? 'peso' : 'pesos'}`);
    host.append(coin);
  }
  $('math-money-feedback').textContent = '';
  mathKeypad($('math-money-choices'), 0, 0, value => {
    const correct = value === q.answer;
    mathMark($('math-money-choices'), value, correct);
    mathFeedback('math-money-feedback', correct, mathGames.record('money', q, correct),
      correct ? `¡Correcto! Son ${q.answer} pesos.` : 'Casi. Suma moneda por moneda.');
  }, q.choices);
  for (const key of $('math-money-choices').children) key.textContent = `$${key.dataset.value}`;
}
if (typeof document !== 'undefined' && mathGames) {
  $('math-count-next').addEventListener('click', mathCount);
  $('math-compare-next').addEventListener('click', mathCompare);
  $('math-money-next').addEventListener('click', mathMoney);
  $('math-model-train').addEventListener('click', async () => {
    $('math-model-train').disabled = true;
    try { await api('/api/models/math-train', {}); } catch (error) { notice(error.message); }
    // El entrenamiento corre en otro proceso; aquí solo se consulta el avance.
    const timer = setInterval(async () => {
      await refresh(); renderMathModelAdmin();
      if (!state?.math_model?.training) { clearInterval(timer); renderLessonTiles(); }
    }, 3000);
  });
  mathCount(); mathCompare(); mathMoney();
  // El modelo activo puede cambiar: actualizar «Contestar con señas» sin cambiar el ejercicio.
  document.addEventListener('sena:navigate', event => {
    if (event.detail.view !== 'learning') return;
    const q = mathPractice.question;
    if (q) mathSignButton($('learning-sign-answer'), q.answer, `${q.a} ${q.operation === 'add' ? '+' : '−'} ${q.b}`, 'learning-practice-panel');
    mathSignButton($('math-count-sign'), mathCurrent.count.answer, '¿Cuántos puntos hay?', 'learning-count-panel');
  });
}

// ── Pregunta dictada (voz a seña para el alumno) ─────────────────────────────
// El profesor dice «¿Cuánto es dos más dos?»: se muestra «¿Cuánto es 2 + 2?», los puntos de
// cada número (hasta 20) y una ficha por seña (toma grabada o «Seña no encontrada»).
let dictationParsed = null, dictationHeard = '', dictationConfidence = null;
const dictationStrip = typeof document !== 'undefined' && typeof SenaSignStrip !== 'undefined' && $('dictation-result')
  ? new SenaSignStrip($('dictation-result'), {
      fetchSign: text => translatorFetchSign(text),
      playVideo: entry => window.open(entry.url, '_blank', 'noopener'),
    })
  : null;
function dictationFigure(parsed) {
  const host = $('dictation-figure');
  host.replaceChildren();
  if (!parsed?.math || typeof mathFrames !== 'function') return;
  const parts = parsed.tokens.filter(token => token.kind !== 'word');
  const numbers = parts.filter(token => token.kind === 'number').map(token => Number(token.label));
  if (!numbers.length || numbers.some(n => !Number.isInteger(n) || n < 0 || n > 20)) return;
  for (const token of parts) {
    if (token.label === '=') break;
    host.append(token.kind === 'number' ? mathFrames(Number(token.label)) : lessonNode('span', token.label, 'dictation-operator'));
  }
}
async function dictationShow(heard = '', confidence = null) {
  dictationVoice.stop();
  const text = $('dictation-input').value.trim();
  if (!text) { $('dictation-status').textContent = 'Di o escribe una pregunta, por ejemplo «¿Cuánto es dos más dos?».'; return; }
  $('dictation-status').textContent = `Buscando las señas de «${text}»…`;
  await translatorLoad();
  dictationParsed = SenaSpokenMath.parse(text, translatorIndex());
  dictationHeard = typeof heard === 'string' ? heard : '';
  dictationConfidence = confidence;
  dictationStrip.render(dictationParsed, {heard: dictationHeard, confidence});
  dictationFigure(dictationParsed);
  const answer = $('dictation-answer');
  answer.hidden = !(dictationParsed.math && dictationParsed.result !== null);
  // El alumno puede contestar con la cámara si un modelo reconoce ese número (1–10).
  const result = dictationParsed.math ? dictationParsed.result : null;
  if (Number.isInteger(result) && result >= 1 && result <= 10) mathSignButton($('dictation-sign'), result, dictationParsed.display, 'learning-dictation-panel');
  else $('dictation-sign').hidden = true;
  answer.textContent = 'Mostrar resultado';
  const missing = dictationParsed.tokens.filter(token => !token.found).length;
  $('dictation-status').textContent = translatorCatalogError || (dictationParsed.math
    ? `Pregunta lista: ${dictationParsed.tokens.length - missing} de ${dictationParsed.tokens.length} señas disponibles.`
    : 'No parece una operación: se muestran las señas de cada palabra.');
}
const dictationVoice = typeof SenaVoiceInput === 'undefined' ? {stop() {}, toggle() {}} : new SenaVoiceInput({
  onInterim: text => {
    if (typeof document === 'undefined') return;
    $('dictation-input').value = text.slice(0, SENA_VOICE_CONFIG.maxChars);
    $('dictation-status').textContent = `Escuchando: «${text}»`;
  },
  onFinal: (text, confidence) => {
    $('dictation-input').value = text.slice(0, SENA_VOICE_CONFIG.maxChars);
    void dictationShow(text, confidence);
  },
  onState: (message, state) => {
    if (typeof document === 'undefined') return;
    if (message) $('dictation-status').textContent = message;
    $('dictation-microphone').textContent = state === 'listening' ? 'Dejar de escuchar' : 'Dictar con el micrófono';
  },
});
if (typeof document !== 'undefined' && dictationStrip && $('dictation-show')) {
  $('dictation-show').addEventListener('click', () => dictationShow());
  $('dictation-input').addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); void dictationShow(); } });
  $('dictation-microphone').addEventListener('click', () => dictationVoice.toggle());
  $('dictation-answer').addEventListener('click', () => {
    if (!dictationParsed) return;
    const showing = $('dictation-answer').textContent === 'Ocultar resultado';
    dictationStrip.render(dictationParsed, {heard: dictationHeard, confidence: dictationConfidence, showResult: !showing});
    $('dictation-answer').textContent = showing ? 'Mostrar resultado' : 'Ocultar resultado';
  });
  document.addEventListener('sena:navigate', event => { if (event.detail.view !== 'learning') dictationVoice.stop(); });
}
