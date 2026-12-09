'use strict';

// Keep the active utterance alive and finish it before speaking the next sign.
// Gestiona la voz con una cola breve y sin cortar el mensaje que ya está sonando.
class SenaSpeechQueue {
  // Conserva el sintetizador y prepara la consulta de voces instaladas.
  constructor(synthesis, Utterance, onError = () => {}) {
    this.synthesis = synthesis;
    this.Utterance = Utterance;
    this.onError = onError;
    this.pending = [];
    this.current = null;
    this.waiting = false;
    // Some browsers load installed voices asynchronously. Query them early,
    // then again at playback time rather than caching an empty first result.
    synthesis?.getVoices();
  }

  // Añade un texto no repetido y limita la cola para no acumular retraso de anuncios.
  enqueue(text, locale) {
    if (!text || !this.synthesis || !this.Utterance) return;
    if (this.current?.text === text && this.current.lang === locale) return;
    if (this.pending.some(item => item.text === text && item.locale === locale)) return;
    // Keep announcements near the live gesture instead of building a long lag.
    if (this.pending.length >= 4) this.pending.shift();
    this.pending.push({text, locale});
    this.playNext();
  }

  // Selecciona voz e idioma y reproduce el siguiente mensaje al terminar el anterior.
  playNext() {
    if (this.current || this.waiting || !this.pending.length) return;
    const {text, locale} = this.pending.shift();
    const utterance = new this.Utterance(text);
    const normalize = lang => String(lang || '').replaceAll('_', '-').toLowerCase();
    const desired = normalize(locale);
    const base = desired.split('-')[0];
    const voices = this.synthesis.getVoices();
    const voice = voices.find(v => v.localService && normalize(v.lang) === desired)
      || voices.find(v => v.localService && normalize(v.lang).split('-')[0] === base)
      || voices.find(v => normalize(v.lang) === desired)
      || voices.find(v => normalize(v.lang).split('-')[0] === base);
    utterance.lang = locale;
    utterance.rate = 1;
    utterance.pitch = 1;
    if (voice) utterance.voice = voice;
    this.current = utterance;
    const finish = error => {
      if (this.current !== utterance) return;
      this.current = null;
      this.waiting = true;
      if (error && !['canceled', 'interrupted'].includes(error)) this.onError(error);
      // Starting synchronously inside onend can stall speech in WebKit.
      setTimeout(() => { this.waiting = false; this.playNext(); }, 60);
    };
    utterance.onend = () => finish();
    utterance.onerror = event => finish(event.error || 'unknown');
    try {
      if (this.synthesis.paused) this.synthesis.resume();
      this.synthesis.speak(utterance);
    } catch (error) {
      finish(error.message || 'unknown');
    }
  }
}

// A probability is not a confirmed sign. This gate only controls provisional
// speech; it never changes model thresholds, accuracy statistics or history.
class SenaCandidateSpeech {
  constructor({threshold = .6, windows = 3, stableMs = 250, releaseMs = 400} = {}) {
    Object.assign(this, {threshold, windows, stableMs, releaseMs});
    this.reset();
  }
  reset() {
    this.id = null; this.count = 0; this.since = 0; this.absentSince = null; this.lastId = null;
  }
  update(result, now, provisional = true) {
    if (result.inference_skipped || result.phase === 'tracking-gap') return null;
    if (!result.hands && !result.confirmed) {
      this.absentSince ??= now;
      this.id = null; this.count = 0;
      if (now - this.absentSince >= this.releaseMs) this.lastId = null;
      return null;
    }
    this.absentSince = null;
    // Nunca se lee una propuesta rechazada (la seña «más parecida»): solo la
    // confirmada o, si se activa la lectura provisional, una que ya pasó todos
    // los filtros y espera estabilidad.
    const sign = result.confirmed || (provisional && result.candidate);
    const confidence = Number(result.confirmed_confidence ?? result.confidence);
    const blocked = ['hand', 'rival', 'temporal', 'capture_quality'].includes(result.rejection_code);
    if (!sign?.id || !Number.isFinite(confidence) || confidence < this.threshold || confidence > 1 || (blocked && !result.confirmed)) {
      this.id = null; this.count = 0;
      return null;
    }
    if (sign.id !== this.id) { this.id = sign.id; this.count = 0; this.since = now; }
    this.count++;
    if (this.lastId === sign.id || (!result.confirmed && (this.count < this.windows || now - this.since < this.stableMs))) return null;
    this.lastId = sign.id;
    return {sign, confidence, provisional: !result.confirmed};
  }
}
