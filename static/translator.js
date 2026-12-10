'use strict';

class SenaVideoTranslator {
  constructor(entries = []) {
    this.entries = entries.filter(entry => entry.text && entry.url);
  }
  plan(text) {
    const key = SenaPhrasebook.key(text);
    const requestedLetter = key.match(/^letra ([a-zñ])$/);
    if (requestedLetter) {
      const entry = this.entries.find(item => SenaPhrasebook.key(item.text) === requestedLetter[1]);
      return {sequence: entry ? [entry] : [], missing: entry ? [] : [text]};
    }
    const exact = this.entries.find(entry => SenaPhrasebook.key(entry.text) === key);
    if (exact) return {sequence: [exact], missing: []};
    const candidates = this.entries.filter(entry => !SenaPhrasebook.isLetter(entry.text))
      .map(entry => ({entry, words: SenaPhrasebook.key(entry.text).split(' ')}))
      .sort((a, b) => b.words.length-a.words.length);
    const words = key.split(' ').filter(Boolean), sequence = [], missing = [];
    for (let i = 0; i < words.length;) {
      const match = candidates.find(item => item.words.every((word, offset) => words[i+offset] === word));
      if (match) { sequence.push(match.entry); i += match.words.length; }
      else missing.push(words[i++]);
    }
    return {sequence, missing};
  }
}

const accessibleSpeech = new SenaCandidateSpeech();
function resetAccessibleSpeech() { accessibleSpeech.reset(); $('speech-live-status').textContent = ''; delete $('speech-live-status').dataset.sign; }
function handleAccessibleSpeech(result) {
  if (!['recognition', 'translator'].includes(currentView) || $('transcript-voice').value === 'off') return;
  const eachSign = currentView === 'translator' || transcriptSpeaksEachSign();
  if (!eachSign) return;
  const reading = accessibleSpeech.update(result, performance.now(), $('speech-provisional').checked);
  if (!reading) {
    const current = result.candidate || result.proposed_candidate;
    const previous = $('speech-live-status');
    if (previous.dataset.sign && (!result.hands || current?.id !== previous.dataset.sign)) {
      previous.textContent = ''; delete previous.dataset.sign;
    }
    return;
  }
  lastSpoken = reading.sign.text;
  $('speak').disabled = !window.speechSynthesis;
  $('speech-live-status').dataset.sign = reading.sign.id;
  $('speech-live-status').textContent = `${reading.provisional ? 'Lectura provisional' : 'Lectura confirmada'}: ${reading.sign.text} · ${Math.round(reading.confidence*100)} %`;
  automaticSpeech.enqueue(reading.sign.text, profile()?.locale || 'es-MX');
}

let translatorEntries = null, translatorLoading = null, translatorPlan = [], translatorPosition = 0;
let translatorRecorded = [], translatorCatalogError = '';
const translatorSigns = new Map();
// Toma grabada de una seña (una sola petición por seña; se reutiliza en Aprendizaje).
function translatorFetchSign(text) {
  const key = typeof senaKey === 'function' ? senaKey(text) : String(text);
  if (!translatorSigns.has(key)) {
    const request = api('/api/translator/landmarks', {text}).catch(error => { translatorSigns.delete(key); throw error; });
    translatorSigns.set(key, request);
  }
  return translatorSigns.get(key);
}
// Índice de lo que sí se puede mostrar: videos del catálogo y tomas grabadas.
function translatorIndex() { return new SenaSignIndex(translatorEntries || [], translatorRecorded || []); }
async function translatorOpen() {
  if (!$('translator-voice-pane').hidden) await translatorLoad();
}
async function translatorLoad() {
  if (translatorEntries) return;
  if (translatorLoading) return translatorLoading;
  $('translator-status').textContent = 'Cargando las demostraciones disponibles…';
  translatorLoading = (async () => {
    try {
      const response = await api('/api/translator/catalog', {language});
      translatorEntries = response.entries || [];
      translatorRecorded = response.recorded || [];
      translatorCatalogError = '';
      $('translator-status').textContent = `${translatorRecorded.length} señas grabadas y ${translatorEntries.length} videos disponibles. Puedes escribir o usar el micrófono.`;
    } catch (error) {
      // Antes, sin catálogo «Mostrar señas» no hacía nada. Ahora se muestra el texto y cada
      // palabra se marca «Seña no encontrada»; se reintenta en la siguiente pregunta.
      translatorEntries = null; translatorRecorded = [];
      translatorCatalogError = `No se pudo cargar el catálogo de señas (${error.message}). Se muestra el texto; vuelve a intentarlo.`;
      $('translator-status').textContent = translatorCatalogError;
    } finally { translatorLoading = null; }
  })();
  return translatorLoading;
}
function translatorStop() {
  translatorPlan = [];
  $('translator-video').pause();
  translatorVoice.stop();
  $('translator-microphone').textContent = 'Usar micrófono';
}
async function translatorDirection(voice) {
  translatorStop();
  await stopCamera();
  $('translator-sign-pane').hidden = voice;
  $('translator-voice-pane').hidden = !voice;
  for (const [id, active] of [['translator-to-voice', !voice], ['translator-to-sign', voice]]) {
    $(id).className = active ? 'primary' : 'secondary';
    $(id).setAttribute('aria-pressed', String(active));
  }
  accessibleSpeech.reset();
  if (voice) await translatorLoad();
}
function translatorPlay(position) {
  const entry = translatorPlan[position];
  if (!entry) { $('translator-status').textContent = 'Secuencia terminada. Puedes repetir cualquier seña.'; return; }
  translatorPosition = position;
  const video = $('translator-video');
  video.hidden = false; video.src = entry.url;
  $('translator-current').textContent = `${position+1} / ${translatorPlan.length} · ${entry.text}`;
  $('translator-credit').replaceChildren();
  const link = document.createElement('a');
  link.textContent = entry.credit || 'Fuente de la demostración';
  link.href = entry.source_url; link.target = '_blank'; link.rel = 'noopener noreferrer';
  $('translator-credit').append(link);
  video.play().catch(() => { $('translator-status').textContent = 'Pulsa reproducir en el video para comenzar.'; });
}
const translatorStrip = typeof document !== 'undefined' && typeof SenaSignStrip !== 'undefined'
  ? new SenaSignStrip($('translator-signs'), {fetchSign: translatorFetchSign, playVideo: entry => translatorPlayEntry(entry)})
  : null;
function translatorPlayEntry(entry) {
  const position = translatorPlan.indexOf(entry);
  if (position < 0) translatorPlan = [entry];
  translatorPlay(Math.max(0, position));
}
// Texto → (matemáticas) → fichas de señas. Siempre deja algo visible: el texto, cada seña o
// «Seña no encontrada» en la palabra que no exista.
async function translatorTranslate(heard = '', confidence = null) {
  translatorVoice.stop();
  const text = $('translator-input').value.trim();
  if (!text) { $('translator-status').textContent = 'Escribe o di un mensaje primero.'; return; }
  $('translator-status').textContent = `Buscando las señas de «${text}»…`;
  await translatorLoad();
  const parsed = SenaSpokenMath.parse(text, translatorIndex());
  translatorStrip.render(parsed, {heard: typeof heard === 'string' ? heard : '', confidence});
  document.querySelector('.translation-empty')?.setAttribute('hidden', '');
  translatorPlan = parsed.tokens.filter(token => token.video).map(token => token.video);
  const missing = parsed.tokens.filter(token => !token.found).map(token => token.label);
  $('translator-missing').textContent = missing.length
    ? `Sin seña en el catálogo: ${[...new Set(missing)].join(', ')}. Se marcan «Seña no encontrada».` : '';
  $('translator-sequence').replaceChildren(...translatorPlan.map((entry, i) => {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'chip'; button.textContent = entry.text;
    button.addEventListener('click', () => translatorPlay(i)); return button;
  }));
  const found = parsed.tokens.length - missing.length;
  $('translator-status').textContent = translatorCatalogError
    || `${parsed.math ? 'Pregunta de matemáticas. ' : ''}${found} de ${parsed.tokens.length} señas disponibles.`;
  if (translatorPlan.length) translatorPlay(0);
  else { $('translator-video').pause(); $('translator-video').hidden = true; $('translator-current').textContent = ''; }
}
// El micrófono usa SenaVoiceInput: estados claros, sin bloquear la cámara ni la página.
// Sin voice_sign.js (pruebas aisladas) queda un micrófono inactivo en vez de romper la página.
const translatorVoice = typeof SenaVoiceInput === 'undefined' ? {stop() {}, toggle() {}} : new SenaVoiceInput({
  onInterim: text => {
    $('translator-input').value = text.slice(0, SENA_VOICE_CONFIG.maxChars);
    $('translator-status').textContent = `Escuchando: «${text}»`;
  },
  onFinal: (text, confidence) => {
    $('translator-input').value = text.slice(0, SENA_VOICE_CONFIG.maxChars);
    void translatorTranslate(text, confidence);
  },
  onState: (message, state) => {
    if (typeof document === 'undefined') return;
    if (message) $('translator-status').textContent = message;
    $('translator-microphone').textContent = state === 'listening' ? 'Dejar de escuchar' : 'Usar micrófono';
  },
});
function translatorMicrophone() { translatorVoice.toggle(); }

if (typeof document !== 'undefined') {
  $('translator-to-voice').addEventListener('click', () => translatorDirection(false));
  $('translator-to-sign').addEventListener('click', () => translatorDirection(true));
  $('translator-translate').addEventListener('click', () => translatorTranslate());
  $('translator-microphone').addEventListener('click', translatorMicrophone);
  $('translator-stop').addEventListener('click', () => { translatorStop(); $('translator-status').textContent = 'Reproducción y micrófono detenidos.'; });
  $('translator-video').addEventListener('ended', () => translatorPlay(translatorPosition+1));
  $('translator-video').addEventListener('error', () => { $('translator-status').textContent = 'No se pudo cargar este video. Puedes consultar su fuente o elegir otra seña.'; });
  for (const text of ['Hola', '¿Cómo estás?', 'Gracias', 'Me llamo', 'Necesito ayuda', '¿Puedes repetir?']) {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'chip'; button.textContent = text;
    button.addEventListener('click', () => { $('translator-input').value = text; void translatorTranslate(); });
    $('translator-quick').append(button);
  }
  document.addEventListener('sena:navigate', event => { accessibleSpeech.reset(); if (event.detail.view !== 'translator') translatorStop(); });
  // Por defecto solo se leen señas confirmadas.
  $('speech-provisional').checked = localStorage.getItem('sena-provisional-speech') === 'true';
  if (localStorage.getItem('sena-speech-60-enabled') !== '1') {
    if ($('transcript-voice').value !== 'off') {
      $('transcript-voice').value = 'sign'; localStorage.setItem('sena-transcript-voice', 'sign');
    }
    localStorage.setItem('sena-speech-60-enabled', '1');
  }
  $('speech-provisional').addEventListener('change', () => {
    accessibleSpeech.reset(); localStorage.setItem('sena-provisional-speech', String($('speech-provisional').checked));
    if ($('speech-provisional').checked) { $('transcript-voice').value = 'sign'; localStorage.setItem('sena-transcript-voice', 'sign'); }
  });
}
