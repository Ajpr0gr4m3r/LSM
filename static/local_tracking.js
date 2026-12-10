'use strict';
// Detección de manos en el propio dispositivo (celulares y equipos modestos).
//
// El navegador corre el mismo MediaPipe Holistic que el servidor, sobre la
// imagen en espejo, y envía solo los 492 valores (pose 33×4, 78 puntos de la
// cara ×3, mano izquierda 21×3, mano derecha 21×3) en el mismo orden que
// utils.extract_keypoints. El servidor ya no recibe fotos ni corre MediaPipe:
// solo reconoce la seña. Si algo falla, la app vuelve al modo de siempre.

const SENA_FACE_KEY_INDICES = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146,
  78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191, 70, 63, 105, 66, 107, 55,
  65, 52, 53, 46, 276, 283, 282, 295, 285, 300, 293, 334, 296, 336, 33, 133, 362, 263, 159, 145, 386, 374, 1, 2, 4, 5,
  6, 152, 10, 234, 454, 93];

// Convierte el resultado de Holistic al vector del servidor (misma forma y orden).
function senaKeypoints(results) {
  const out = new Array(492).fill(0);
  const pose = results.poseLandmarks;
  if (pose) pose.slice(0, 33).forEach((p, i) => {
    out[i * 4] = p.x; out[i * 4 + 1] = p.y; out[i * 4 + 2] = p.z; out[i * 4 + 3] = p.visibility ?? 0;
  });
  const face = results.faceLandmarks;
  if (face) SENA_FACE_KEY_INDICES.forEach((index, i) => {
    const p = face[index];
    if (p) { out[132 + i * 3] = p.x; out[133 + i * 3] = p.y; out[134 + i * 3] = p.z; }
  });
  [[results.leftHandLandmarks, 366], [results.rightHandLandmarks, 429]].forEach(([hand, start]) => {
    if (hand) hand.slice(0, 21).forEach((p, i) => {
      out[start + i * 3] = p.x; out[start + i * 3 + 1] = p.y; out[start + i * 3 + 2] = p.z;
    });
  });
  return out.map(v => (Number.isFinite(v) ? Math.round(v * 1e5) / 1e5 : 0));
}

class SenaLocalTracker {
  constructor(base = '/static/vendor/mediapipe-holistic/') {
    this.base = base;
    this.holistic = null;
    this.loading = null;
    this.failed = null;
    this.mirror = null;
    this.complexity = 1;
    this.pending = null;
  }
  // «auto»: activo en celulares y tabletas (pantalla táctil sin ratón).
  // Lo activa app.js en modo automático cuando el servidor tarda demasiado por cuadro.
  static promoted = false;
  static preference() {
    try { return localStorage.getItem('sena-local-tracking') || 'auto'; } catch (_) { return 'auto'; }
  }
  static wanted() {
    const choice = SenaLocalTracker.preference();
    if (choice === 'on') return true;
    if (choice === 'off') return false;
    // «Automática» en una computadora: pasa a este equipo si el servidor es lento.
    if (SenaLocalTracker.promoted) return true;
    return typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches;
  }
  get ready() { return !!this.holistic && !this.failed; }
  async load() {
    if (this.holistic || this.failed) return this.ready;
    if (this.loading) return this.loading;
    this.loading = (async () => {
      try {
        if (typeof Holistic === 'undefined') await new Promise((resolve, reject) => {
          const script = document.createElement('script');
          script.src = this.base + 'holistic.js';
          script.onload = resolve;
          script.onerror = () => reject(new Error('No se pudo cargar MediaPipe en este dispositivo.'));
          document.head.append(script);
        });
        const holistic = new Holistic({ locateFile: file => this.base + file });
        holistic.setOptions({
          modelComplexity: this.complexity, smoothLandmarks: true, enableSegmentation: false,
          refineFaceLandmarks: false, minDetectionConfidence: .5, minTrackingConfidence: .5,
        });
        holistic.onResults(results => {
          const pending = this.pending;
          this.pending = null;
          if (pending) pending.resolve(results);
        });
        await holistic.initialize();
        this.holistic = holistic;
        return true;
      } catch (error) {
        this.failed = error;
        return false;
      } finally {
        this.loading = null;
      }
    })();
    return this.loading;
  }
  // En equipos muy lentos usa el modelo ligero del cuerpo (las manos no cambian).
  setLight(light) {
    const complexity = light ? 0 : 1;
    if (!this.holistic || complexity === this.complexity) return;
    this.complexity = complexity;
    this.holistic.setOptions({ modelComplexity: complexity });
  }
  // Detecta sobre la imagen en espejo, igual que el servidor (cv2.flip).
  async detect(source, width, height) {
    if (!this.ready) throw new Error('La detección en el dispositivo no está lista.');
    if (!this.mirror) this.mirror = document.createElement('canvas');
    if (this.mirror.width !== width) this.mirror.width = width;
    if (this.mirror.height !== height) this.mirror.height = height;
    const context = this.mirror.getContext('2d');
    // Poca luz: se aclara la imagen antes de buscar las manos (cada 15 cuadros se
    // vuelve a medir). Igual que image_enhance.py en el servidor.
    this.frames = (this.frames || 0) + 1;
    if (this.frames % 15 === 1) this.lightFilter = senaLightFilter(source);
    context.filter = this.lightFilter || 'none';
    context.setTransform(-1, 0, 0, 1, width, 0);
    context.drawImage(source, 0, 0, width, height);
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.filter = 'none';
    const started = performance.now();
    const results = await new Promise((resolve, reject) => {
      this.pending = { resolve, reject };
      this.holistic.send({ image: this.mirror }).catch(error => { this.pending = null; reject(error); });
    });
    const points = senaKeypoints(results);
    const hands = points.slice(366).some(v => v !== 0);
    return { points, hands, ms: performance.now() - started };
  }
}

// Brillo medio de la imagen (0–255) en una muestra de 32×24 y el filtro que lo corrige.
function senaLightFilterFor(mean) {
  if (!(mean >= 0)) return 'none';
  // Solo se aclara: oscurecer una imagen sobreexpuesta no recupera las manos (medido en el servidor).
  if (mean < 85) return `brightness(${Math.min(3, 120 / Math.max(mean, 20)).toFixed(2)})`;
  return 'none';
}
function senaLightFilter(source) {
  try {
    const sample = senaLightFilter.canvas || (senaLightFilter.canvas = document.createElement('canvas'));
    sample.width = 32; sample.height = 24;
    const context = sample.getContext('2d', { willReadFrequently: true });
    context.drawImage(source, 0, 0, 32, 24);
    const data = context.getImageData(0, 0, 32, 24).data;
    let total = 0;
    for (let i = 0; i < data.length; i += 4) total += .299 * data[i] + .587 * data[i + 1] + .114 * data[i + 2];
    return senaLightFilterFor(total / (data.length / 4));
  } catch (_) {
    return 'none';
  }
}

const senaLocalTracker = new SenaLocalTracker();
if (typeof module !== 'undefined') module.exports = { senaKeypoints, SenaLocalTracker, SENA_FACE_KEY_INDICES, senaLightFilterFor };
