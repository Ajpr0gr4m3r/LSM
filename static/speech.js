'use strict';

// Keep the active utterance alive and finish it before speaking the next sign.
// Gestiona la voz con una cola breve y sin cortar el mensaje que ya está sonando.
class SenaSpeechQueue {
  // Conserva el sintetizador y prepara la consulta de voces instaladas.
  // startTimeout: si la voz no empieza en ese tiempo, se da por fallida (Chrome y Safari a
  // veces se quedan «hablando» sin sonido y nunca avisan: sin esto la cola se bloqueaba).
  constructor(synthesis, Utterance, onError = () => {}, {startTimeout = 2500, baseDuration = 4000, perCharacter = 150} = {}) {
    this.synthesis = synthesis;
    this.Utterance = Utterance;
    this.onError = onError;
    Object.assign(this, {startTimeout, baseDuration, perCharacter});
    this.pending = [];
    this.current = null;
    this.waiting = false;
    this.locked = false;          // el navegador pidió un toque del usuario («not-allowed»)
    this.unlocked = false;        // ya hubo un toque en la página (ver senaUnlockSpeech)
    this.remoteFailed = false;    // una voz en línea falló (p. ej. sin internet): usar solo voces instaladas
    this.badVoices = new Set();   // voces que no sonaron en esta computadora
    this.lastVoice = null;
    // Some browsers load installed voices asynchronously. Query them early,
    // then again at playback time rather than caching an empty first result.
    synthesis?.getVoices?.();
    synthesis?.addEventListener?.('voiceschanged', () => synthesis.getVoices());
  }

  // Añade un texto no repetido y limita la cola para no acumular retraso de anuncios.
  enqueue(text, locale) {
    if (!text || !this.synthesis || !this.Utterance) return;
    if (this.current?.text === text && this.current.lang === locale) return;
    if (this.pending.some(item => item.text === text && item.locale === locale)) return;
    // Keep announcements near the live gesture instead of building a long lag.
    if (this.pending.length >= 4) this.pending.shift();
    this.pending.push({text, locale, attempt: 0});
    this.playNext();
  }

  // Primer toque o tecla en la página: Safari y Chrome solo dejan hablar después de
  // una acción del usuario. Una frase vacía y muda «abre» la voz para el resto de la visita.
  unlock() {
    if (!this.synthesis || !this.Utterance) return;
    try {
      const silent = new this.Utterance('');
      silent.volume = 0;
      this.synthesis.speak(silent);
    } catch (_) { /* sin voz en este navegador */ }
    this.locked = false;
    this.playNext();
  }

  // Voz instalada del idioma pedido; luego cualquiera del idioma. Se saltan las voces que
  // ya fallaron aquí y, si una voz en línea falló, todas las voces en línea. Sin voz
  // explícita (null) el navegador usa su voz predeterminada.
  chooseVoice(locale) {
    const normalize = lang => String(lang || '').replaceAll('_', '-').toLowerCase();
    const desired = normalize(locale);
    const base = desired.split('-')[0];
    const voices = (this.synthesis.getVoices?.() || [])
      .filter(v => !this.badVoices.has(v.voiceURI || v.name) && (!this.remoteFailed || v.localService));
    return voices.find(v => v.localService && normalize(v.lang) === desired)
      || voices.find(v => v.localService && normalize(v.lang).split('-')[0] === base)
      || voices.find(v => normalize(v.lang) === desired)
      || voices.find(v => normalize(v.lang).split('-')[0] === base)
      || null;
  }

  // Selecciona voz e idioma y reproduce el siguiente mensaje al terminar el anterior.
  playNext() {
    if (this.current || this.waiting || this.locked || !this.pending.length) return;
    const item = this.pending.shift();
    const {text, locale} = item;
    const utterance = new this.Utterance(text);
    const voice = item.attempt >= 2 ? null : this.chooseVoice(locale);
    utterance.lang = locale;
    utterance.rate = 1;
    utterance.pitch = 1;
    utterance.volume = 1;
    if (voice) utterance.voice = voice;
    this.lastVoice = voice;
    this.current = utterance;
    let started = false, startTimer = null, endTimer = null;
    const clear = () => {
      if (typeof clearTimeout === 'function') { clearTimeout(startTimer); clearTimeout(endTimer); }
    };
    const finish = error => {
      if (this.current !== utterance) return;
      clear();
      this.current = null;
      this.waiting = true;
      if (error === 'not-allowed') {
        // Falta un toque del usuario: la seña espera y suena en cuanto toque la página.
        this.locked = true;
        this.pending.unshift(item);
        this.onError(error);
      } else if (error && !['canceled', 'interrupted'].includes(error)) {
        if (item.attempt < 2) {
          // Otra oportunidad con otra voz (o la predeterminada): la seña no se pierde.
          if (voice) {
            this.badVoices.add(voice.voiceURI || voice.name);
            if (!voice.localService) this.remoteFailed = true;
          }
          this.pending.unshift({...item, attempt: voice ? item.attempt + 1 : 2});
          if (!voice) this.onError(error);
        } else {
          this.onError(error);
        }
      }
      // Starting synchronously inside onend can stall speech in WebKit.
      setTimeout(() => { this.waiting = false; this.playNext(); }, 60);
    };
    // Si se dio por fallida, primero se libera la cola y después se cancela el motor
    // (cancelar también desatasca un motor que se quedó «hablando» en silencio).
    const abandon = reason => {
      if (this.current !== utterance) return;
      finish(reason);
      try { this.synthesis.cancel?.(); } catch (_) { /* el motor ya no responde */ }
    };
    utterance.onstart = () => { started = true; };
    utterance.onend = () => finish();
    utterance.onerror = event => finish(event.error || 'unknown');
    try {
      if (this.synthesis.paused) this.synthesis.resume();
      this.synthesis.speak(utterance);
    } catch (error) {
      finish(error.message || 'unknown');
      return;
    }
    startTimer = setTimeout(() => {
      if (!started && !this.synthesis.speaking) abandon('no-start');
    }, this.startTimeout);
    endTimer = setTimeout(() => abandon('timeout'), this.baseDuration + this.perCharacter * text.length);
  }
}

// Abre la voz con el primer toque, clic o tecla de la página, y de nuevo si el
// navegador la vuelve a bloquear.
function senaUnlockSpeech(queue) {
  if (typeof document === 'undefined' || typeof document.addEventListener !== 'function' || !queue) return;
  const unlock = () => {
    if (queue.unlocked && !queue.locked) return;
    queue.unlocked = true;
    queue.unlock();
  };
  for (const type of ['pointerdown', 'keydown', 'touchend']) document.addEventListener(type, unlock, true);
}

// Mensaje claro para cada falla de la voz del navegador.
function senaSpeechErrorMessage(error) {
  if (error === 'not-allowed') return 'El navegador bloqueó la voz. Toca cualquier botón de la página y vuelve a intentar.';
  if (error === 'network') return 'La voz en línea necesita internet. Instala una voz en español en tu computadora para usarla sin conexión.';
  if (error === 'no-start' || error === 'timeout' || error === 'synthesis-failed' || error === 'audio-hardware')
    return 'La voz no respondió. Revisa el volumen y la salida de audio; en Windows, instala una voz en español (Configuración → Hora e idioma → Voz). Usa «Probar voz» en Configuración → Audio.';
  return 'No se pudo reproducir la voz. Revisa el sonido y los permisos del navegador.';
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
    // Una seña confirmada ya pasó los umbrales calibrados del modelo: se lee siempre.
    // El umbral de aquí solo aplica a la lectura provisional (antes de confirmar).
    const weak = !result.confirmed && (!Number.isFinite(confidence) || confidence < this.threshold || confidence > 1);
    if (!sign?.id || weak || (blocked && !result.confirmed)) {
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
