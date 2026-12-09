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
let translatorRecognition = null;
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
      $('translator-status').textContent = `${translatorEntries.length} demostraciones disponibles. Puedes escribir o usar el micrófono.`;
    } catch (error) { $('translator-status').textContent = error.message; }
    finally { translatorLoading = null; }
  })();
  return translatorLoading;
}
function translatorStop() {
  translatorPlan = [];
  $('translator-video').pause();
  if (translatorRecognition) { translatorRecognition.abort(); translatorRecognition = null; }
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
async function translatorTranslate() {
  await translatorLoad();
  if (!translatorEntries || currentView !== 'translator' || $('translator-voice-pane').hidden) return;
  if (translatorRecognition) { translatorRecognition.abort(); translatorRecognition = null; }
  const text = $('translator-input').value.trim();
  if (!text) { $('translator-status').textContent = 'Escribe o di un mensaje primero.'; return; }
  const plan = new SenaVideoTranslator(translatorEntries).plan(text);
  translatorPlan = plan.sequence;
  $('translator-missing').textContent = plan.missing.length
    ? `Aún sin demostración: ${[...new Set(plan.missing)].join(', ')}. Estas palabras no se reproducirán.` : '';
  $('translator-sequence').replaceChildren(...plan.sequence.map((entry, i) => {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'chip'; button.textContent = entry.text;
    button.addEventListener('click', () => translatorPlay(i)); return button;
  }));
  if (plan.sequence.length) translatorPlay(0);
  else { $('translator-video').pause(); $('translator-video').hidden = true; $('translator-current').textContent = ''; $('translator-status').textContent = 'Todavía no hay una demostración para ese mensaje.'; }
}
function translatorMicrophone() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) { $('translator-status').textContent = 'Este navegador no admite reconocimiento de voz. Escribe el mensaje o usa Chrome o Edge.'; return; }
  if (translatorRecognition) { translatorRecognition.stop(); return; }
  const recognition = new Recognition();
  translatorRecognition = recognition;
  recognition.lang = 'es-MX'; recognition.continuous = false; recognition.interimResults = true;
  recognition.onstart = () => { $('translator-microphone').textContent = 'Dejar de escuchar'; $('translator-status').textContent = 'Escuchando…'; };
  recognition.onresult = event => {
    if (translatorRecognition !== recognition || currentView !== 'translator') return;
    const text = Array.from(event.results, result => result[0].transcript).join(' ');
    $('translator-input').value = text.slice(0, 300);
    if (event.results[event.results.length-1].isFinal) { recognition.stop(); void translatorTranslate(); }
  };
  recognition.onerror = event => {
    if (event.error === 'aborted') return;
    $('translator-status').textContent = event.error === 'not-allowed' ? 'Permite el micrófono en tu navegador o escribe el mensaje.'
      : event.error === 'no-speech' ? 'No se escuchó una frase. Pulsa el micrófono para intentarlo otra vez.'
        : 'No se pudo reconocer la voz. Revisa la conexión o escribe el mensaje.';
  };
  recognition.onend = () => { if (translatorRecognition === recognition) translatorRecognition = null; $('translator-microphone').textContent = 'Usar micrófono'; };
  try { recognition.start(); } catch (_) { translatorRecognition = null; $('translator-status').textContent = 'No se pudo iniciar el micrófono. Puedes escribir el mensaje.'; }
}

if (typeof document !== 'undefined') {
  $('translator-to-voice').addEventListener('click', () => translatorDirection(false));
  $('translator-to-sign').addEventListener('click', () => translatorDirection(true));
  $('translator-translate').addEventListener('click', translatorTranslate);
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
