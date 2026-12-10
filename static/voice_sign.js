'use strict';
// Voz a seña: voz → texto → (matemáticas) → fichas de señas que el alumno VE.
//
// Por qué no se veía nada antes (translator.js):
//  1. Si el catálogo de demostraciones no cargaba, «Mostrar señas» terminaba sin hacer nada.
//  2. Solo se mostraban palabras con VIDEO; en matemáticas no hay videos de números ni de
//     «más», así que «¿Cuánto es dos más dos?» dejaba la pantalla vacía.
//  3. «dos», «2» y «más» no se normalizaban: la búsqueda nunca coincidía.
// Ahora siempre se muestra el texto reconocido, la pregunta limpia («¿Cuánto es 2 + 2?») y una
// ficha por palabra o símbolo: video si hay, si no una toma REAL del Dataset dibujada como
// esqueleto de manos; si no existe ninguna, la ficha dice «Seña no encontrada». Nunca se
// inventa una seña ni se deja la pantalla en blanco.
//
// El reconocimiento de voz del navegador (Web Speech API) trabaja fuera del hilo de la página
// y avisa por eventos: no frena la cámara ni la interfaz, en Windows ni en Mac. Necesita
// Chrome o Edge (Safari lo tiene parcial) y casi siempre internet.

const SENA_VOICE_CONFIG = {
  lang: 'es-MX',
  minConfidence: 0.35,   // Por debajo se muestra igual, con el aviso «¿Dijiste…?».
  silenceMs: 8000,       // Sin oír nada en este tiempo se detiene y lo dice.
  maxAlternatives: 3,    // Se prefiere la alternativa que sí es una operación.
  maxChars: 300,
  notFound: 'Seña no encontrada',
  landmarksRoute: '/api/translator/landmarks',
};

const SENA_SPOKEN_NUMBERS = {
  cero: 0, un: 1, uno: 1, una: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7,
  ocho: 8, nueve: 9, diez: 10, once: 11, doce: 12, trece: 13, catorce: 14, quince: 15,
  dieciseis: 16, diecisiete: 17, dieciocho: 18, diecinueve: 19, veinte: 20, veintiun: 21,
  veintiuno: 21, veintiuna: 21, veintidos: 22, veintitres: 23, veinticuatro: 24, veinticinco: 25,
  veintiseis: 26, veintisiete: 27, veintiocho: 28, veintinueve: 29,
};
const SENA_TENS = {treinta: 30, cuarenta: 40, cincuenta: 50, sesenta: 60, setenta: 70, ochenta: 80, noventa: 90};
const SENA_HUNDREDS = {
  cien: 100, ciento: 100, doscientos: 200, doscientas: 200, trescientos: 300, trescientas: 300,
  cuatrocientos: 400, quinientos: 500, seiscientos: 600, setecientos: 700, ochocientos: 800, novecientos: 900,
};
// Nombre de la seña de cada número (como en el Dataset). Del 11 en adelante normalmente no hay
// toma grabada: su ficha dirá «Seña no encontrada» en lugar de inventarla.
const SENA_NUMBER_SIGNS = ['Cero', 'Uno', 'Dos', 'Tres', 'Cuatro', 'Cinco', 'Seis', 'Siete', 'Ocho', 'Nueve', 'Diez',
  'Once', 'Doce', 'Trece', 'Catorce', 'Quince', 'Dieciséis', 'Diecisiete', 'Dieciocho', 'Diecinueve', 'Veinte'];
const SENA_OPERATORS = {
  '+': {sign: 'Más', word: 'más'}, '−': {sign: 'Menos', word: 'menos'}, '×': {sign: 'Por', word: 'por'},
  '÷': {sign: 'Entre', word: 'entre'}, '=': {sign: 'Igual', word: 'igual'},
};
// Palabras que solo forman la pregunta («¿cuánto es…?») y no van como seña aparte.
const SENA_QUESTION_WORDS = new Set(['cuanto', 'cuanta', 'cuantos', 'cuantas', 'cual', 'que']);
const SENA_FILLER = new Set(['es', 'son', 'da', 'dan', 'el', 'la', 'los', 'las', 'resultado', 'de', 'del', 'a', 'al']);

function senaKey(text) {
  return String(text ?? '').toLocaleLowerCase('es-MX').replaceAll('ñ', '\u0000').normalize('NFD')
    .replace(/[̀-ͯ]/g, '').replaceAll('\u0000', 'ñ').replace(/[¿?¡!.,;:«»"()]/g, ' ')
    .replace(/\s+/g, ' ').trim();
}

// Índice de señas disponibles: videos del catálogo y tomas grabadas del Dataset.
class SenaSignIndex {
  constructor(entries = [], recorded = []) {
    this.videos = new Map();
    this.recorded = new Map();
    for (const entry of entries || []) if (entry?.text && entry?.url) this.videos.set(senaKey(entry.text), entry);
    for (const text of recorded || []) if (text) this.recorded.set(senaKey(text), text);
    this.longest = Math.max(1, ...[...this.videos.keys(), ...this.recorded.keys()].map(k => k.split(' ').length));
  }
  find(text) {
    const key = senaKey(text);
    const video = this.videos.get(key) || null;
    const recorded = this.recorded.get(key) || null;
    return video || recorded ? {text: recorded || video.text, video, recorded: !!recorded} : null;
  }
  has(text) { return !!this.find(text); }
}

class SenaSpokenMath {
  // Convierte lo dicho en {display, expression, tokens, result, math, extra}.
  static parse(text, index = new SenaSignIndex()) {
    const original = String(text ?? '').replace(/\s+/g, ' ').trim().slice(0, SENA_VOICE_CONFIG.maxChars);
    const words = SenaSpokenMath.words(original);
    const items = SenaSpokenMath.items(words);
    const chain = SenaSpokenMath.chain(items);
    if (!chain) return SenaSpokenMath.phrase(original, words, index);
    const before = items.slice(0, chain.start), after = items.slice(chain.end);
    const question = /[¿?]/.test(original) || before.some(item => item.kind === 'word' && SENA_QUESTION_WORDS.has(item.key))
      || (chain.answer === null && before.some(item => item.key === 'es' || item.key === 'son'));
    const expression = chain.parts.map(p => p.kind === 'number' ? String(p.value) : p.symbol).join(' ');
    const result = SenaSpokenMath.evaluate(chain.parts);
    const display = question ? `¿Cuánto es ${expression}?`
      : chain.answer !== null ? `${expression} = ${chain.answer}` : `${expression} = ?`;
    const tokens = [];
    if (question) tokens.push(SenaSpokenMath.token('word', 'Cuánto', 'Cuánto', index));
    for (const part of chain.parts) {
      tokens.push(part.kind === 'number'
        ? SenaSpokenMath.token('number', String(part.value), SENA_NUMBER_SIGNS[part.value] || String(part.value), index)
        : SenaSpokenMath.token('operator', part.symbol, SENA_OPERATORS[part.symbol].sign, index));
    }
    tokens.push(SenaSpokenMath.token('operator', '=', SENA_OPERATORS['='].sign, index));
    if (chain.answer !== null)
      tokens.push(SenaSpokenMath.token('number', String(chain.answer), SENA_NUMBER_SIGNS[chain.answer] || String(chain.answer), index));
    // Palabras fuera de la operación: las que tienen seña se muestran; las demás se listan.
    const extra = [], extraTokens = [];
    for (const item of [...before, ...after]) {
      if (item.kind !== 'word' || SENA_QUESTION_WORDS.has(item.key) || SENA_FILLER.has(item.key)) continue;
      const found = index.find(item.text);
      if (found) extraTokens.push(SenaSpokenMath.token('word', item.text, found.text, index));
      else extra.push(item.text);
    }
    return {math: true, original, display, expression, result, tokens: [...extraTokens, ...tokens], missingWords: extra};
  }

  static words(text) {
    const spaced = String(text)
      .replace(/(\d)\s*[x×*]\s*(?=\d)/gi, '$1 por ')
      .replace(/(\d)\s*[-−–]\s*(?=\d)/g, '$1 menos ')
      .replace(/[+]/g, ' más ').replace(/[÷/]/g, ' entre ').replace(/[=]/g, ' igual ')
      .replace(/[×*]/g, ' por ').replace(/[−–]/g, ' menos ');
    return spaced.split(/\s+/).map(raw => raw.replace(/^[¿¡"«(]+|[?!.,;:"»)]+$/g, '')).filter(Boolean)
      .map(raw => ({text: raw, key: senaKey(raw)}));
  }

  // Números (en palabra o cifra), operadores y palabras sueltas.
  static items(words) {
    const items = [];
    for (let i = 0; i < words.length;) {
      const number = SenaSpokenMath.number(words, i);
      if (number) { items.push({kind: 'number', value: number.value, text: number.text, key: senaKey(number.text)}); i = number.next; continue; }
      const {key, text} = words[i];
      const next = words[i + 1]?.key;
      if (key === 'mas' || key === 'sumado') { items.push({kind: 'op', symbol: '+', text, key}); i += key === 'sumado' && next === 'a' ? 2 : 1; continue; }
      if (key === 'menos') { items.push({kind: 'op', symbol: '−', text, key}); i++; continue; }
      if (key === 'por' || key === 'x' || key === 'veces') { items.push({kind: 'op', symbol: '×', text, key}); i++; continue; }
      if (key === 'multiplicado' || key === 'multiplicada') { items.push({kind: 'op', symbol: '×', text, key}); i += next === 'por' ? 2 : 1; continue; }
      if (key === 'entre') { items.push({kind: 'op', symbol: '÷', text, key}); i++; continue; }
      if (key === 'dividido' || key === 'dividida') { items.push({kind: 'op', symbol: '÷', text, key}); i += next === 'entre' || next === 'por' ? 2 : 1; continue; }
      if (key === 'igual') { items.push({kind: 'op', symbol: '=', text, key}); i += next === 'a' ? 2 : 1; continue; }
      items.push({kind: 'word', text, key}); i++;
    }
    // «y» entre dos números («dos y dos») = más; «son» antes del último número = igual.
    return items.map((item, i) => {
      if (item.kind === 'word' && item.key === 'y' && items[i - 1]?.kind === 'number' && items[i + 1]?.kind === 'number')
        return {kind: 'op', symbol: '+', text: item.text, key: 'y'};
      return item;
    });
  }

  static number(words, start) {
    const digit = words[start].key.match(/^\d{1,6}$/);
    if (digit) return {value: Number(digit[0]), text: words[start].text, next: start + 1};
    let i = start, value = 0, used = false;
    const key = j => words[j]?.key;
    if (key(i) in SENA_HUNDREDS) { value += SENA_HUNDREDS[key(i)]; i++; used = true; }
    if (key(i) in SENA_TENS) {
      value += SENA_TENS[key(i)]; i++; used = true;
      if (key(i) === 'y' && key(i + 1) in SENA_SPOKEN_NUMBERS && SENA_SPOKEN_NUMBERS[key(i + 1)] < 10 && SENA_SPOKEN_NUMBERS[key(i + 1)] > 0) {
        value += SENA_SPOKEN_NUMBERS[key(i + 1)]; i += 2;
      }
    } else if (key(i) in SENA_SPOKEN_NUMBERS && !(used && SENA_SPOKEN_NUMBERS[key(i)] === 0)) {
      // «un»/«una» solos no son número si no hay operación cerca: lo decide chain().
      value += SENA_SPOKEN_NUMBERS[key(i)]; i++; used = true;
    }
    if (!used) return null;
    return {value, text: words.slice(start, i).map(w => w.text).join(' '), next: i};
  }

  // La primera cadena número (op número)+ [= número].
  static chain(items) {
    for (let start = 0; start < items.length; start++) {
      if (items[start].kind !== 'number') continue;
      const parts = [items[start]];
      let i = start + 1;
      while (items[i]?.kind === 'op' && items[i].symbol !== '=' && items[i + 1]?.kind === 'number') {
        parts.push(items[i], items[i + 1]); i += 2;
      }
      if (parts.length < 3) continue;
      let answer = null;
      const isEquals = it => it && ((it.kind === 'op' && it.symbol === '=') || (it.kind === 'word' && (it.key === 'son' || it.key === 'es' || it.key === 'da')));
      if (isEquals(items[i]) && items[i + 1]?.kind === 'number') { answer = items[i + 1].value; i += 2; }
      return {start, end: i, parts: parts.map(p => p.kind === 'number' ? p : {kind: 'operator', symbol: p.symbol}), answer};
    }
    return null;
  }

  static evaluate(parts) {
    // Primero × y ÷, luego + y −, como en la escuela.
    const values = [parts[0].value], ops = [];
    for (let i = 1; i < parts.length; i += 2) {
      const op = parts[i].symbol, b = parts[i + 1].value;
      if (op === '×') values.push(values.pop() * b);
      else if (op === '÷') { if (b === 0) return null; values.push(values.pop() / b); }
      else { ops.push(op); values.push(b); }
    }
    let total = values[0];
    ops.forEach((op, i) => { total = op === '+' ? total + values[i + 1] : total - values[i + 1]; });
    return Number.isFinite(total) ? Math.round(total * 1000) / 1000 : null;
  }

  static token(kind, label, sign, index) {
    const found = index.find(sign);
    return {kind, label, sign: found ? found.text : sign, found: !!found, video: found?.video || null, recorded: !!found?.recorded};
  }

  // Frase que no es operación: palabras y frases del catálogo, de la más larga a la más corta.
  static phrase(original, words, index) {
    const tokens = [];
    for (let i = 0; i < words.length;) {
      // Primero lo que tiene VIDEO (la demostración más clara), luego las tomas grabadas.
      let matched = null;
      for (const usable of [text => index.find(text)?.video, text => index.has(text)]) {
        for (let n = Math.min(index.longest, words.length - i); n >= 1 && !matched; n--) {
          const text = words.slice(i, i + n).map(w => w.text).join(' ');
          if (usable(text)) matched = {text, n};
        }
        if (matched) break;
      }
      if (matched) {
        const token = SenaSpokenMath.token('word', matched.text, matched.text, index);
        tokens.push({...token, label: token.sign}); i += matched.n; continue;
      }
      const number = SenaSpokenMath.number(words, i);
      if (number) {
        tokens.push(SenaSpokenMath.token('number', String(number.value), SENA_NUMBER_SIGNS[number.value] || String(number.value), index));
        i = number.next; continue;
      }
      tokens.push(SenaSpokenMath.token('word', words[i].text, words[i].text, index)); i++;
    }
    return {math: false, original, display: original, expression: null, result: null, tokens, missingWords: []};
  }
}

// Micrófono → texto, con estados claros y sin bloquear la página.
class SenaVoiceInput {
  constructor({onInterim = () => {}, onFinal = () => {}, onState = () => {}, config = SENA_VOICE_CONFIG,
    Recognition = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null} = {}) {
    Object.assign(this, {onInterim, onFinal, onState, config, Recognition});
    this.recognition = null; this.timer = null; this.heard = false;
  }
  get supported() { return !!this.Recognition; }
  get listening() { return !!this.recognition; }
  toggle() { return this.listening ? this.stop() : this.start(); }
  stop(message = '') {
    clearTimeout(this.timer);
    const recognition = this.recognition;
    this.recognition = null;
    if (recognition) { try { recognition.stop(); } catch (_) { /* ya terminó */ } }
    if (recognition || message) this.onState(message, 'idle');
  }
  start() {
    if (!this.supported) {
      this.onState('Este navegador no reconoce voz. Usa Chrome o Edge, o escribe la pregunta.', 'error');
      return false;
    }
    const recognition = new this.Recognition();
    this.recognition = recognition; this.heard = false;
    recognition.lang = this.config.lang; recognition.continuous = false;
    recognition.interimResults = true; recognition.maxAlternatives = this.config.maxAlternatives;
    const silence = () => {
      clearTimeout(this.timer);
      this.timer = setTimeout(() => {
        if (this.recognition === recognition) this.stop('No se escuchó nada. Pulsa el micrófono y habla cerca de él.');
      }, this.config.silenceMs);
    };
    recognition.onstart = () => { this.onState('Escuchando… habla ahora.', 'listening'); silence(); };
    recognition.onresult = event => {
      if (this.recognition !== recognition) return;
      silence(); this.heard = true;
      const last = event.results[event.results.length - 1];
      const text = Array.from(event.results, result => result[0].transcript).join(' ').trim();
      if (!last.isFinal) { this.onInterim(text); return; }
      // Entre las alternativas, la que sí es una operación («2 + 2» frente a «dos más dos»).
      const prefix = Array.from(event.results).slice(0, -1).map(r => r[0].transcript).join(' ');
      const options = Array.from({length: last.length}, (_, i) => last[i]);
      const best = options.find(o => SenaSpokenMath.chain(SenaSpokenMath.items(SenaSpokenMath.words(o.transcript)))) || options[0];
      const finalText = `${prefix} ${best.transcript}`.trim();
      const confidence = Number(best.confidence);
      this.stop();
      this.onFinal(finalText, Number.isFinite(confidence) && confidence > 0 ? confidence : null);
    };
    recognition.onerror = event => {
      if (event.error === 'aborted') return;
      const messages = {
        'not-allowed': 'El navegador no tiene permiso para el micrófono. Permítelo (ícono del candado) o escribe la pregunta.',
        'service-not-allowed': 'El navegador no permite el reconocimiento de voz aquí. Escribe la pregunta.',
        'audio-capture': 'No se encontró un micrófono. Conéctalo o escribe la pregunta.',
        'no-speech': 'No se escuchó una frase. Pulsa el micrófono e inténtalo otra vez.',
        network: 'El reconocimiento de voz necesita internet. Revisa la conexión o escribe la pregunta.',
        'language-not-supported': 'El navegador no reconoce español de México. Escribe la pregunta.',
      };
      this.stop();
      this.onState(messages[event.error] || 'No se pudo reconocer la voz. Escribe la pregunta.', 'error');
    };
    recognition.onend = () => {
      if (this.recognition !== recognition) return;
      this.stop(this.heard ? '' : 'No se escuchó nada. Pulsa el micrófono e inténtalo otra vez.');
    };
    try { recognition.start(); return true; } catch (_) {
      this.recognition = null;
      this.onState('No se pudo iniciar el micrófono. Escribe la pregunta.', 'error');
      return false;
    }
  }
}

// Dibuja una toma grabada (cuerpo superior y manos) en un lienzo, en bucle.
const SENA_HAND_EDGES = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
const SENA_BODY_EDGES = [[1, 2], [1, 3], [3, 5], [2, 4], [4, 6]];   // índices dentro de POSE_POINTS

function senaDrawSign(canvas, data, frameIndex) {
  const context = canvas.getContext('2d');
  const {width, height} = canvas;
  context.clearRect(0, 0, width, height);
  // Tomas de solo manos (números): la otra mano descansa a la cintura; se dibuja solo la que
  // señala para que se vea grande.
  const hands = data._hands || (data._hands = (() => {
    const hasPose = data.frames.some(f => f.pose?.some(Boolean));
    const meanY = side => {
      const ys = data.frames.flatMap(f => f[side] ? [f[side][0][1]] : []);
      return ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : null;
    };
    const left = meanY('left'), right = meanY('right');
    if (hasPose || left === null || right === null) return ['left', 'right'];
    if (left > right + .15) return ['right'];
    if (right > left + .15) return ['left'];
    return ['left', 'right'];
  })());
  const box = data._box || (data._box = (() => {
    let minX = 1, minY = 1, maxX = 0, maxY = 0;
    for (const frame of data.frames) for (const group of [frame.pose, ...hands.map(side => frame[side])])
      for (const p of group || []) if (p) { minX = Math.min(minX, p[0]); minY = Math.min(minY, p[1]); maxX = Math.max(maxX, p[0]); maxY = Math.max(maxY, p[1]); }
    const size = Math.max(maxX - minX, maxY - minY, .05) * 1.1;
    return {x: (minX + maxX) / 2 - size / 2, y: (minY + maxY) / 2 - size / 2, size};
  })());
  const at = p => [(p[0] - box.x) / box.size * width, (p[1] - box.y) / box.size * height];
  const count = data.frames.length;
  const frame = data.frames[((Math.floor(frameIndex) % count) + count) % count];
  const line = (points, edges, color, radius) => {
    context.strokeStyle = color; context.fillStyle = color; context.lineWidth = Math.max(2.5, width / 60);
    for (const [a, b] of edges) {
      if (!points?.[a] || !points?.[b]) continue;
      const [x1, y1] = at(points[a]), [x2, y2] = at(points[b]);
      context.beginPath(); context.moveTo(x1, y1); context.lineTo(x2, y2); context.stroke();
    }
    for (const p of points || []) {
      if (!p) continue;
      const [x, y] = at(p); context.beginPath(); context.arc(x, y, radius, 0, Math.PI * 2); context.fill();
    }
  };
  if (frame.pose?.[0] && frame.pose?.[1] && frame.pose?.[2]) {
    const [hx, hy] = at(frame.pose[0]);
    const shoulder = Math.hypot(...[0, 1].map(k => at(frame.pose[1])[k] - at(frame.pose[2])[k]));
    context.strokeStyle = '#8a948c'; context.lineWidth = 2;
    context.beginPath(); context.arc(hx, hy, Math.max(8, shoulder * .32), 0, Math.PI * 2); context.stroke();
  }
  line(frame.pose, SENA_BODY_EDGES, '#8a948c', 2);
  if (hands.includes('left')) line(frame.left, SENA_HAND_EDGES, '#1f8fa0', Math.max(2.5, width / 70));
  if (hands.includes('right')) line(frame.right, SENA_HAND_EDGES, '#c46a12', Math.max(2.5, width / 70));
}

// Pinta la pregunta y una ficha por seña. `fetchSign(text)` devuelve la toma grabada.
class SenaSignStrip {
  constructor(host, {fetchSign, playVideo} = {}) {
    Object.assign(this, {host, fetchSign, playVideo});
    this.generation = 0;
  }
  clear() { this.generation++; this.host.replaceChildren(); this.host.hidden = true; }
  render(parsed, {heard = '', confidence = null, showResult = false} = {}) {
    const generation = ++this.generation;
    const node = (tag, text, className) => {
      const element = document.createElement(tag);
      if (text !== undefined) element.textContent = text;
      if (className) element.className = className;
      return element;
    };
    const box = node('div', undefined, 'sign-strip');
    box.append(node('p', parsed.display, 'sign-strip-text'));
    if (heard && senaKey(heard) !== senaKey(parsed.display))
      box.append(node('p', `Se escuchó: «${heard}»`, 'help'));
    if (confidence !== null && confidence < SENA_VOICE_CONFIG.minConfidence)
      box.append(node('p', `¿Dijiste «${parsed.display}»? El micrófono no estaba seguro; puedes corregir el texto.`, 'help warning-text'));
    if (parsed.math && showResult && parsed.result !== null)
      box.append(node('p', `Resultado: ${parsed.expression} = ${parsed.result}`, 'sign-strip-result'));
    const list = node('ol', undefined, 'sign-cards');
    list.setAttribute('aria-label', 'Señas de la pregunta, en orden');
    for (const token of parsed.tokens) {
      const card = node('li', undefined, `sign-card ${token.found ? '' : 'missing'}`.trim());
      card.append(node('span', token.label, `sign-symbol ${token.kind}`));
      if (token.label !== token.sign) card.append(node('span', token.sign, 'sign-name'));
      const media = node('div', undefined, 'sign-media');
      if (!token.found) media.append(node('span', SENA_VOICE_CONFIG.notFound, 'sign-missing'));
      else if (token.recorded && this.fetchSign) this.animate(media, token, generation);
      else if (token.video) {
        const button = node('button', 'Ver video', 'secondary');
        button.type = 'button';
        button.addEventListener('click', () => this.playVideo ? this.playVideo(token.video) : window.open(token.video.url, '_blank', 'noopener'));
        media.append(button);
      }
      card.append(media);
      list.append(card);
    }
    box.append(list);
    if (parsed.missingWords?.length)
      box.append(node('p', `Sin seña en el catálogo: ${parsed.missingWords.join(', ')}.`, 'help'));
    if (!parsed.tokens.length) box.append(node('p', 'No se reconoció ninguna palabra. Repite la pregunta o escríbela.', 'help'));
    box.append(node('p', 'Las señas dibujadas son tomas reales del Dataset del proyecto; las que no existen se marcan «Seña no encontrada».', 'help sign-credit'));
    this.host.replaceChildren(box);
    this.host.hidden = false;
    return box;
  }
  async animate(media, token, generation) {
    const canvas = document.createElement('canvas');
    canvas.width = 240; canvas.height = 240; canvas.className = 'sign-canvas';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `Seña ${token.sign} (toma grabada)`);
    const waiting = document.createElement('span');
    waiting.className = 'help'; waiting.textContent = 'Cargando seña…';
    media.append(waiting);
    let data;
    try { data = await this.fetchSign(token.sign); } catch (_) { data = null; }
    if (generation !== this.generation) return;
    if (!data?.frames?.length) { waiting.textContent = SENA_VOICE_CONFIG.notFound; waiting.className = 'sign-missing'; return; }
    waiting.replaceWith(canvas);
    if (data.credit) canvas.title = `${data.text} · ${data.credit}${data.license ? ' · ' + data.license : ''}`;
    const still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still) { senaDrawSign(canvas, data, Math.floor(data.frames.length / 2)); return; }
    const fps = data.fps || 10;
    const started = performance.now();
    const step = now => {
      if (!canvas.isConnected || generation !== this.generation) return;
      senaDrawSign(canvas, data, Math.floor((now - started) / 1000 * fps));
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
}

if (typeof module !== 'undefined') module.exports = {SenaSpokenMath, SenaSignIndex, SenaVoiceInput, SenaSignStrip, senaKey, SENA_VOICE_CONFIG};
