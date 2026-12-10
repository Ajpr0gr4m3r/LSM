'use strict';
let currentView = 'home',
  auditData = null,
  versionData = [],
  studioBusy = false;
// Cambiar a true para recuperar los accesos y la ruta visual de Conversación.
const SENA_FEATURES = Object.freeze({conversation: false});
document.documentElement.classList.toggle('conversation-disabled', !SENA_FEATURES.conversation);

function animateUI(element, duration = 160) {
  if (!element?.animate) return;
  for (const animation of element.getAnimations()) animation.cancel();
  if (document.documentElement.dataset.reduceMotion === 'true'
      || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  element.animate([{opacity:.45,transform:'translateY(5px)'},{opacity:1,transform:'translateY(0)'}],
                  {duration,easing:'cubic-bezier(.22,1,.36,1)'});
}
let homeAnimationStart = null, homeAnimationFrame = null;

// Las cifras reales aparecen de inmediato, sin contadores animados ni trabajo por fotograma.
function animateHomeOverview() {
  cancelAnimationFrame(homeAnimationFrame);
  if (currentView === "home")
    $("home-intro").textContent = "Elige cómo quieres empezar.";
}
let versionLoad = null, versionDataLanguage = null, versionSerial = 0;
const trainingChoices = new Map();
const ADMIN_VIEWS = new Set(['dataset', 'training', 'deletreo', 'synthetic']);
const headings = {
  home: ['Inicio', 'Inicio', 'Tu espacio de comunicación.'],
  recognition: ['CÁMARA', 'Probar modelo', 'Realiza una seña del vocabulario entrenado.'],
  translator: ['COMUNICACIÓN', 'Traductor', 'Seña a voz y voz a seña con demostraciones disponibles.'],
  learning: ['APRENDER', 'Aprendizaje', 'Frases para tu día a día: escuela, hospital, pedir ayuda y más.'],
  conversation: ['COMUNICACIÓN', 'Sala de conversación', 'Intercambia mensajes escritos y señas desde dos dispositivos.'],
  deletreo: ['EXPERIMENTAL', 'Deletreo', 'Combina letras confirmadas para escribir palabras en español.'],
  dataset: ['EJEMPLOS', 'Dataset', 'Graba, nombra y revisa las tomas de cada seña.'],
  training: ['MODELO', 'Entrenamiento', 'Configura una versión y consulta su evaluación.'],
  synthetic: ['DATOS', 'Generador de Dataset Sintético', 'Crea variaciones de una seña a partir de fotos o videos.'],
  settings: ['PREFERENCIAS', 'Configuración', 'Ajustes de cámara, apariencia y reconocimiento.'],
};
const labelsByView = {
  home: 'Inicio',
  recognition: 'Probar modelo',
  translator: 'Traductor',
  learning: 'Aprendizaje',
  conversation: 'Conversación',
  deletreo: 'Deletreo',
  dataset: 'Dataset',
  training: 'Entrenamiento',
  synthetic: 'Generador sintético',
  settings: 'Configuración',
};
// Crea un elemento de interfaz con texto seguro y clase opcional.
function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}
// Construye un icono SVG desde el recurso Lucide local.
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(svg.namespaceURI, 'use');
  use.setAttribute('href', `/static/vendor/lucide.svg#${name}`);
  svg.append(use);
  return svg;
}
// Filtra las etiquetas seleccionadas que tienen el mínimo de ejemplos requerido.
function selectedTrainingClasses(p) {
  if (!p) return [];
  const selected = trainingChoices.get(p.id);
  return p.labels.filter(
    (x) => x.samples >= state.minimum_samples && (!selected || selected.has(x.id)),
  );
}
// Deriva una huella corta del identificador de cámara en vez de guardar el identificador original.
async function cameraFingerprint(id) {
  if (!crypto.subtle) return '';
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(id));
  return [...new Uint8Array(bytes)]
    .map((x) => x.toString(16).padStart(2, '0'))
    .join('')
    .slice(0, 16);
}
// Describe la etapa provisional de estabilidad sin tratarla como una confirmación.
function sessionConfirmedText(result) {
  return result.stability ? `Confirmando ${result.candidate.text}…` : 'Observando…';
}
// Muestra candidatos orientativos separados del resultado confirmado.
function renderAlternatives(items) {
  const host = $('alternatives');
  host.replaceChildren();
  if (host.parentElement.matches('.alternatives-details')) host.parentElement.hidden = !items.length;
  if (!items.length) return;
  host.append(node('div', 'Otras coincidencias · orientativas', 'small-label'));
  for (const item of items) {
    const row = node('div', undefined, 'alternative-row');
    row.append(node('span', item.text), node('span', `${Math.round(item.confidence * 100)} %`));
    host.append(row);
  }
}
// Cambia de vista y mueve el único espacio de cámara a Dataset o Reconocimiento.
async function navigateStudio(view) {
  // «Probar modelo» se retiró: el Traductor usa la misma cámara y resultados.
  if (view === 'recognition') view = 'translator';
  if (!Object.hasOwn(headings, view) ||
      (view === 'conversation' && !SENA_FEATURES.conversation) ||
      (ADMIN_VIEWS.has(view) && !state?.user?.studio_admin)) view = 'home';
  if (currentView !== view) {
    await stopCamera();
    if (view === 'home') homeAnimationStart = null;
    cancelAnimationFrame(homeAnimationFrame);
  }
  window.scrollTo({ top: 0, behavior: 'auto' });
  currentView = view;
  document.dispatchEvent(new CustomEvent('sena:navigate', {detail: {view}}));
  document.documentElement.classList.toggle("home-edition", view === "home");
  mode = view === 'dataset' ? 'train' : 'test';
  const [eyebrow, title, subtitle] = headings[view];
  $('view-eyebrow').textContent = eyebrow;
  $('view-title').textContent = title;
  $('view-subtitle').textContent = subtitle;
  $('view-breadcrumb').textContent = labelsByView[view];
  for (const key of Object.keys(headings)) $('view-' + key).hidden = key !== view;
  for (const button of document.querySelectorAll('.sidebar [data-view]'))
    button.setAttribute('aria-current', String(button.dataset.view === view));
  $('camera-workspace').hidden = false;
  const cameraHost = {dataset: 'dataset-camera', deletreo: 'spelling-camera', translator: 'translator-camera'};
  $(cameraHost[view] || 'recognition-camera').append($('camera-workspace'));
  $(view === 'translator' ? 'translator-results' : 'recognition-results').append($('test-results'));
  if (view === 'deletreo') {
    $('snapshot-mode').checked = false;
    $('spelling-status').textContent = 'Activa la cámara para empezar.';
    renderSpelling();
  }
  $('capture-controls').hidden = view !== 'dataset';
  $('test-controls').hidden = !['recognition', 'translator'].includes(view);
  $('test-results').hidden = false;
  $('training-results').hidden = false;
  $('alphabet-panel').hidden = false;
  syncProductView(view);
  historyReplace(view);
  animateUI($('view-' + view));
  animateUI(document.querySelector('.page-heading'));
  notice('');
  if (state) render();
  if (view === 'training' && state) await loadVersions();
  if (view === 'synthetic' && typeof syntheticOpen === 'function') syntheticOpen();
  if (view === 'translator' && typeof translatorOpen === 'function') void translatorOpen();
  if (view === 'learning' && typeof learningOpen === 'function') learningOpen();
}
const spellingWords = [
  'HOLA', 'ADIÓS', 'GRACIAS', 'SÍ', 'NO', 'BIEN', 'AGUA', 'COMIDA', 'AYUDA',
  'PERDÓN', 'FAVOR', 'QUIERO', 'NECESITO', 'ESPERA', 'VEN', 'MÁS',
  'CHAO', 'AHÍ', 'ALLÍ', 'DÍA', 'DIGA', 'DILO', 'OIGA', 'OJO',
];
let spellingDraft = '';
let spellingMessage = [];
let spellingNoHandsSince = null;
let spellingLastRead = '';
const SPELLING_READ_PAUSE_MS = 1200;

function spellingKey(value) {
  // Quita la tilde de las vocales y conserva la Ñ como letra independiente.
  return value.toLocaleUpperCase('es-MX').normalize('NFD').replace(/\u0301/g, '').normalize('NFC');
}

function renderSpelling() {
  $('spelling-draft').textContent = spellingDraft || '—';
  $('spelling-message').textContent = spellingMessage.join(' ') || 'Tu mensaje aparecerá aquí.';
  const hasText = !!(spellingDraft || spellingMessage.length);
  $('spelling-add').disabled = !spellingDraft;
  $('spelling-backspace').disabled = !hasText;
  $('spelling-clear').disabled = !hasText;
  $('spelling-speak').disabled = !hasText || !('speechSynthesis' in window);
  const model = profile()?.model;
  const letters = new Set((model?.labels || [])
    .filter((_, index) => model.decision_policy?.classes?.[index]?.supported !== false)
    .map(label => spellingKey(label.text.trim())).filter(label => /^[A-ZÑ]$/.test(label)));
  const suggestions = spellingWords.filter(word => {
    const key = spellingKey(word);
    return key.startsWith(spellingDraft) && [...key].every(letter => letters.has(letter));
  }).slice(0, 8);
  $('spelling-examples-title').hidden = !suggestions.length;
  $('spelling-examples').replaceChildren(...suggestions.map(word => node('li', word, 'chip')));
}

function clearSpelling() {
  if (!spellingDraft && !spellingMessage.length) return;
  spellingDraft = '';
  spellingMessage = [];
  spellingLastRead = '';
  resetSpellingPause();
  renderSpelling();
}

function spellingWord() {
  return spellingWords.find(word => spellingKey(word) === spellingDraft) || spellingDraft;
}

function spellingText() {
  return [...spellingMessage, spellingWord()].filter(Boolean).join(' ');
}

function speakSpelling(text) {
  if (text) automaticSpeech.enqueue(text.toLocaleLowerCase('es-MX'), profile()?.locale || 'es-MX');
}

function resetSpellingPause() {
  spellingNoHandsSince = null;
}

function observeSpellingHands(hands) {
  if (hands !== false) {
    resetSpellingPause();
    return;
  }
  const now = performance.now();
  spellingNoHandsSince ??= now;
  const text = spellingText();
  if (text && text !== spellingLastRead && now - spellingNoHandsSince >= SPELLING_READ_PAUSE_MS) {
    spellingLastRead = text;
    speakSpelling(text);
  }
}

function addSpellingSpace() {
  if (!state?.user?.studio_admin || !spellingDraft) return;
  spellingMessage.push(spellingWord());
  spellingDraft = '';
  $('spelling-status').textContent = 'Palabra añadida. Puedes empezar la siguiente.';
  renderSpelling();
}

function showSpellingPrediction(result) {
  if (!state?.user?.studio_admin) return;
  observeSpellingHands(result.hands);
  if (!result.confirmed) {
    $('spelling-status').textContent = result.rejection_reason ||
      (result.phase === 'held' ? 'Haz la siguiente letra. Baja la mano si quieres repetir la anterior.' :
        result.hands ? 'Esperando una letra confirmada…' : 'Coloca la mano dentro del encuadre.');
    return;
  }
  if (result.confirmation_id && result.confirmation_id === lastConfirmationId) return;
  if (result.confirmation_id) lastConfirmationId = result.confirmation_id;
  const letter = spellingKey(result.confirmed.text.trim());
  if (result.confirmed.id === 'espacio' || letter === 'ESPACIO') {
    addSpellingSpace();
    return;
  }
  if (!/^[A-ZÑ]$/.test(letter)) {
    $('spelling-status').textContent = 'Haz una letra del alfabeto o la seña de Espacio.';
    return;
  }
  spellingDraft += letter;
  $('spelling-status').textContent = `${letter} añadida.`;
  renderSpelling();
}

$('spelling-add').addEventListener('click', addSpellingSpace);
$('spelling-backspace').addEventListener('click', () => {
  if (!state?.user?.studio_admin) return;
  if (!spellingDraft && spellingMessage.length) spellingDraft = spellingKey(spellingMessage.pop());
  spellingDraft = spellingDraft.slice(0, -1);
  $('spelling-status').textContent = 'Letra borrada.';
  renderSpelling();
});
$('spelling-speak').addEventListener('click', () => {
  if (!state?.user?.studio_admin) return;
  const text = spellingText();
  spellingLastRead = text;
  speakSpelling(text);
});
$('spelling-clear').addEventListener('click', () => {
  if (!state?.user?.studio_admin) return;
  clearSpelling();
  $('spelling-status').textContent = 'Mensaje limpio.';
});

// Actualiza el fragmento de URL para conservar la vista sin recargar la aplicación.
function historyReplace(view) {
  window.history.replaceState(null, '', '#' + view);
}
// Aplica apariencia clara, oscura o del sistema y guarda la preferencia local.
function applyTheme(value) {
  localStorage.setItem('sena-theme', value);
  const dark =
    value === 'dark' || (value === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('hand-rig').dataset.stroke = getComputedStyle(document.documentElement).getPropertyValue('--signal').trim();
  $('appearance').value = value;
  $('theme-toggle').replaceChildren(icon(dark ? 'sun' : 'moon'));
  $('theme-toggle').setAttribute('aria-label', dark ? 'Activar modo claro' : 'Activar modo oscuro');
}
// Compone estadísticas, perfiles, actividad, métricas y gráficos a partir del estado real.
function renderStudio() {
  const p = profile();
  if (!p) return;
  const selected = $('profile-select').value;
  $('profile-select').replaceChildren(
    ...state.profiles.map((x) => makeOption(x.id, `${x.code} · ${x.written}`)),
  );
  $('profile-select').value = language;
  const all = state.profiles.flatMap((x) => x.labels),
    samples = all.reduce((n, x) => n + x.samples, 0),
    learned = state.profiles.reduce((n, x) => n + (x.model?.labels.length || 0), 0),
    models = state.profiles.filter((x) => x.model).length;
  const stats = [
    ['Ejemplos', samples], ['Señas entrenadas', learned], ['Modelos activos', models],
    ['Pendientes', state.profiles.reduce((n, x) => n + x.drafts.length, 0)],
  ];
  $('dashboard-stats').replaceChildren(...stats.map(([label, value]) => {
    const entry = node('div');
    const count = node('dd', value.toLocaleString('es-MX'));
    count.dataset.homeValue = value;
    entry.append(node('dt', label), count);
    return entry;
  }));
  const ranked = p.labels.filter(x => x.samples > 0).sort((a,b) => b.samples - a.samples);
  const chart = $('folio-chart');
  chart.replaceChildren();
  if (ranked.length) {
    const top = ranked.slice(0, 8);
    chart.append(node('p', top.length === ranked.length ? 'Ejemplos guardados por etiqueta' :
      'Las ocho etiquetas con más ejemplos', 'folio-chart-caption'));
    for (const item of top) {
      const row = node('div', undefined, 'folio-bar');
      const meter = node('meter');
      meter.min = 0;
      meter.max = top[0].samples;
      meter.value = item.samples;
      meter.dataset.homeValue = item.samples;
      meter.setAttribute('aria-label', 'Ejemplos de ' + item.text);
      const count = node('b', String(item.samples));
      count.dataset.homeValue = item.samples;
      row.append(node('span', item.text), meter, count);
      chart.append(row);
    }
  } else chart.append(node('p', 'Aún no hay ejemplos guardados.'));
  const incomplete = (state.user?.studio_admin ? p.labels : []).filter((x) => x.samples > 0 && x.samples < state.minimum_samples);
  $('next-step').textContent = incomplete.length
    ? `${p.code}: ${incomplete.length} seña(s) necesitan más ejemplos. Completa las tomas y revisa su calidad antes de entrenar.`
    : p.model
      ? `${p.code} tiene ${p.model.labels.length} señas en su modelo activo. Comprueba el reconocimiento con una toma nueva.`
      : state.user?.studio_admin
        ? `Prepara al menos dos señas de ${p.code}, con 30 ejemplos completos en cada una.`
        : 'Todavía no hay un modelo disponible para probar.';
  $('profile-grid').replaceChildren(
    ...state.profiles.map((x) => {
      const card = node('button', undefined, 'folio-profile');
      card.type = 'button';
      card.append(node('span', x.code), node('strong', x.model ? 'Modelo activo' : 'Sin modelo'),
                  icon('arrow-up-right'));
      card.setAttribute('aria-label', x.name + ': abrir reconocimiento');
      card.addEventListener('click', async () => {
        await selectLanguage(x.id);
        await navigateStudio('recognition');
      });
      return card;
    }),
  );
  $('recent-activity').replaceChildren();
  for (const item of (state.activity || []).slice(0, 4)) {
    const row = node('div', undefined, 'folio-event');
    const date = new Date(item.time * 1000);
    const stamp = node('time', date.toLocaleString('es-MX', {
      day:'numeric', month:'short', hour:'2-digit', minute:'2-digit',
    }));
    if (Number.isFinite(date.getTime())) stamp.dateTime = date.toISOString();
    row.append(stamp, node('strong', item.kind === 'training' ? 'Entrenamiento' : 'Dataset'),
               node('p', item.message));
    $('recent-activity').append(row);
  }
  if (!$('recent-activity').children.length)
    $('recent-activity').append(
      node('div', 'Aquí aparecerán tus entrenamientos y cambios de dataset.', 'empty-state'),
    );
  animateHomeOverview();
  renderProductUI();
  renderModelSwitcher();
  if (!state.user?.studio_admin) return;
  if (currentView === 'deletreo') renderSpelling();
  $('vocabulary-total').textContent = `${p.labels.length} etiquetas`;
  filterVocabulary();
  if (currentView === 'training') {
    const classes = $('train-classes');
    classes.replaceChildren();
    const dataMode = $('training-data-mode');
    if (dataMode.dataset.profile !== language) {
      let preference;
      try { preference = localStorage.getItem(`sena.training-data-mode.${language}`); } catch (_) {}
      dataMode.value = ['real', 'mixed', 'synthetic'].includes(preference) ? preference
        : p.labels.some(item => item.synthetic_samples > 0) ? 'mixed' : 'real';
      dataMode.dataset.profile = language;
    }
    $('training-ratio-wrap').hidden = dataMode.value !== 'mixed';
    const chosen = trainingChoices.get(language);
    for (const item of p.labels.filter((x) => x.samples > 0 || x.synthetic_samples > 0)) {
      const row = node('div', undefined, 'train-class'),
        label = node('label'),
        checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = item.id;
      checkbox.disabled = item.samples < state.minimum_samples;
      checkbox.checked = !checkbox.disabled && (!chosen || chosen.has(item.id));
      checkbox.addEventListener('change', () => {
        trainingChoices.set(
          language,
          new Set([...classes.querySelectorAll('input:checked')].map((x) => x.value)),
        );
        render();
      });
      label.append(checkbox, node('span', item.text));
      row.append(label, node('span', item.synthetic_samples
        ? `${item.samples} reales · ${item.synthetic_samples} generadas`
        : `${item.samples} / ${state.minimum_samples} mín.`));
      classes.append(row);
    }
    const curve =
      state.job?.state === 'running' && state.job?.language === language && state.job?.history?.length
        ? state.job.history
        : p.model?.history;
    $('curve-context').textContent = state.job?.state === 'running' && state.job?.language === language ? 'Curvas del entrenamiento en curso' : 'Curvas de la versión activa';
    drawCurve('accuracy-chart', curve, 'accuracy', 'val_accuracy', true);
    drawCurve('loss-chart', curve, 'loss', 'val_loss', false);
    $('split-note').textContent =
      p.model?.provenance?.note ||
      'Los modelos históricos no documentan sesión o participante. Sus métricas no demuestran independencia entre personas.';
    drawConfusion(p.model);
  }
  $('export-dataset').disabled = studioBusy || !p.labels.some((x) => x.samples);
  $('import-dataset').disabled = studioBusy || state.job?.state === 'running';
  if (auditData && auditData.language !== language) {
    auditData = null;
    $('audit-rows').replaceChildren();
    $('audit-summary').textContent =
      'Analiza las grabaciones de esta lengua para revisar su calidad.';
  }
}
// Oculta filas que no coinciden con el texto de búsqueda del vocabulario.
function filterVocabulary() {
  const query = $('vocabulary-search').value.trim().toLocaleLowerCase();
  for (const row of $('sample-list').children)
    row.hidden = !row.firstChild.textContent.toLocaleLowerCase().includes(query);
}
// Dibuja entrenamiento y validación por época sin generar datos para modelos sin historia.
function drawCurve(id, history, trainKey, valKey, rate) {
  const host = $(id);
  host.replaceChildren();
  const values = (history || [])
    .flatMap((row) => [row[trainKey], row[valKey]])
    .filter(Number.isFinite);
  if (!values.length) {
    host.append(node("p", "Esta versión no guardó curvas.", "help"));
    return;
  }
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const metric = rate ? "Aciertos (%)" : "Pérdida";
  const max = rate ? 1 : Math.max(0.01, ...values) * 1.05;
  const make = (tag, attrs, text) => {
    const element = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attrs))
      element.setAttribute(key, String(value));
    if (text !== undefined) element.textContent = text;
    svg.append(element);
    return element;
  };
  svg.setAttribute("viewBox", "0 0 400 210");
  svg.setAttribute("role", "group");
  svg.setAttribute(
    "aria-label",
    metric +
      " durante " +
      history.length +
      " épocas. Usa las flechas para recorrer la curva.",
  );
  svg.setAttribute("tabindex", "0");
  make("text", { x: 44, y: 15, fill: "var(--muted)", "font-size": 12 }, metric);
  for (let level = 0; level <= 4; level++) {
    const value = (max * level) / 4,
      y = 168 - level * 34;
    make("line", { x1: 44, x2: 388, y1: y, y2: y, stroke: "var(--line)" });
    make(
      "text",
      {
        x: 37,
        y: y + 4,
        "text-anchor": "end",
        fill: "var(--muted)",
        "font-size": 11,
      },
      rate ? Math.round(value * 100) : value.toFixed(2),
    );
  }
  const x = (index) => 44 + (index / Math.max(1, history.length - 1)) * 344;
  const y = (value) => 168 - (Math.max(0, value) / max) * 136;
  for (const index of [
    ...new Set([0, Math.floor((history.length - 1) / 2), history.length - 1]),
  ])
    make(
      "text",
      {
        x: x(index),
        y: 187,
        "text-anchor": "middle",
        fill: "var(--muted)",
        "font-size": 11,
      },
      index + 1,
    );
  make(
    "text",
    {
      x: 216,
      y: 206,
      "text-anchor": "middle",
      fill: "var(--muted)",
      "font-size": 12,
    },
    "Época",
  );
  const series =
    trainKey === valKey
      ? [[trainKey, "var(--series-train)", "Medición"]]
      : [
          [trainKey, "var(--series-train)", "Entrenamiento"],
          [valKey, "var(--series-validation)", "Validación"],
        ];
  const legend = node("div", undefined, "chart-legend");
  for (const [key, color, label] of series) {
    let segment = [];
    const flush = () => {
      if (segment.length)
        make("polyline", {
          points: segment.join(" "),
          fill: "none",
          stroke: color,
          "stroke-width": 2,
        });
      segment = [];
    };
    history.forEach((row, index) => {
      if (Number.isFinite(row[key])) segment.push(`${x(index)},${y(row[key])}`);
      else flush();
    });
    flush();
    const entry = node("span", label);
    entry.style.setProperty("--legend-color", color);
    legend.append(entry);
  }
  const cursor = make("line", {
    x1: 44,
    x2: 44,
    y1: 32,
    y2: 168,
    stroke: "var(--muted)",
    "stroke-dasharray": "3 3",
  });
  const detail = node("output", undefined, "chart-detail");
  let selected = history.length - 1;
  const show = (index) => {
    selected = Math.max(0, Math.min(history.length - 1, index));
    cursor.setAttribute("x1", x(selected));
    cursor.setAttribute("x2", x(selected));
    detail.textContent =
      `Época ${selected + 1} · ` +
      series
        .map(([key, , label]) => {
          const value = history[selected][key];
          return `${label}: ${Number.isFinite(value) ? (rate ? (value * 100).toFixed(1) + " %" : value.toFixed(4)) : "sin dato"}`;
        })
        .join(" · ");
  };
  svg.addEventListener("pointermove", (event) => {
    const rect = svg.getBoundingClientRect();
    show(
      Math.round(
        ((((event.clientX - rect.left) / rect.width) * 400 - 44) / 344) *
          (history.length - 1),
      ),
    );
  });
  svg.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    show(
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? history.length - 1
          : selected + (event.key === "ArrowLeft" ? -1 : 1),
    );
  });
  show(selected);
  host.append(svg, legend, detail);
}
// Muestra la matriz de confusión y las clases del modelo activo.
function drawConfusion(model) {
  const host = $('confusion-matrix');
  host.replaceChildren();
  if (!model?.confusion_matrix) {
    host.append(node('p', 'Entrena un modelo para consultar su matriz de confusión.', 'help'));
    return;
  }
  const table = node('table', undefined, 'data-table'),
    head = node('tr');
  head.append(node('th', 'Real / predicha'));
  for (const label of model.labels) head.append(node('th', label.text));
  table.append(head);
  model.confusion_matrix.forEach((values, i) => {
    const row = node('tr');
    row.append(node('th', model.labels[i].text));
    values.forEach((value, j) => {
      const cell = node('td', String(value));
      if (i === j) cell.className = 'status-tag';
      row.append(cell);
    });
    table.append(row);
  });
  host.append(table);
}
// Solicita la auditoría del perfil y presenta sus problemas de muestras y procedencia.
async function auditDataset() {
  if (studioBusy) return;
  await stopCamera();
  studioBusy = true;
  $('audit-dataset').disabled = true;
  try {
    auditData = await api('/api/dataset/audit', { language });
    renderAudit();
  } catch (e) {
    notice(e.message, true);
  } finally {
    studioBusy = false;
    $('audit-dataset').disabled = false;
  }
}
// Presenta grabaciones revisables, problemas de calidad y selección administrativa de archivos.
function renderAudit() {
  if (!auditData) return;
  $('sample-confirm').checked = false;
  const summary = auditData.summary;
  $('audit-summary').textContent =
    `${summary.total} tomas · ${summary.duplicates} duplicadas · ${summary.conflicts} con etiquetas en conflicto · ${summary.low_quality} con encuadre insuficiente · ${summary.without_provenance} sin procedencia histórica.`;
  const previous = $('audit-filter').value;
  $('audit-filter').replaceChildren(
    makeOption('', 'Todas'),
    ...profile()
      .labels.filter((x) => x.samples || x.invalid)
      .map((x) => makeOption(x.id, x.text)),
  );
  if (profile().labels.some((x) => x.id === previous)) $('audit-filter').value = previous;
  $('sample-target').replaceChildren(...profile().labels.map((x) => makeOption(x.id, x.text)));
  const selected = $('audit-filter').value;
  const rows = auditData.samples.filter((x) => !selected || x.label === selected);
  $('audit-rows').replaceChildren(
    ...rows.map((item) => {
      const row = node('tr'),
        select = node('td'),
        checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = item.id;
      checkbox.setAttribute('aria-label', `Seleccionar ${item.text} ${item.id.slice(0, 8)}`);
      select.append(checkbox);
      const name = node('td');
      name.append(
        node('strong', item.text),
        node(
          'small',
          `${item.id.slice(0, 8)} · ${new Date(item.created_at * 1000).toLocaleDateString('es-MX')}`,
        ),
      );
      const preview = node('button', 'Ver toma', 'text-button');
      preview.type = 'button';
      preview.addEventListener('click', () => previewSample(item.id));
      name.append(preview);
      const status = node('td');
      status.append(
        node(
          'span',
          !item.valid
            ? 'Incompleta'
            : item.conflict
              ? 'Etiquetas en conflicto'
              : item.duplicate_of
                ? 'Duplicada'
                : 'Completa',
          'status-tag' + (!item.valid || item.conflict ? ' bad' : item.duplicate_of ? ' warn' : ''),
        ),
      );
      const quality = node(
        'td',
        item.valid
          ? `${Math.round((item.quality?.usable_ratio || 0) * 100)} % de cuadros válidos`
          : 'No evaluable',
      );
      const provenance = node(
        'td',
        item.metadata?.participant ||
          (item.metadata?.session_id
            ? 'Sesión ' + item.metadata.session_id.slice(0, 6)
            : 'Histórica · sin datos'),
      );
      row.append(select, name, status, quality, provenance);
      return row;
    }),
  );
  $('audit-select-all').checked = false;
}
// Solicita borrar o reasignar muestras confirmadas dentro de una misma lengua.
async function modifySamples(action) {
  const ids = [...$('audit-rows').querySelectorAll('input:checked')].map((x) => x.value);
  const password = $('sample-password').value,
    confirmed = $('sample-confirm').checked;
  if (!ids.length || !password || !confirmed)
    return notice('Selecciona ejemplos, escribe la contraseña y confirma la modificación.', true);
  if (studioBusy) return;
  studioBusy = true;
  $('sample-password').value = '';
  try {
    await stopCamera();
    const r = await api('/api/dataset/' + action, {
      language,
      samples: ids,
      password,
      confirmed,
      target: $('sample-target').value,
    });
    $('sample-confirm').checked = false;
    await refresh();
    auditData = await api('/api/dataset/audit', { language });
    renderAudit();
    notice(`${r.changed} ejemplo(s) actualizados. Revisa el estado del modelo antes de reconocer.`);
  } catch (e) {
    notice(e.message, true);
  } finally {
    studioBusy = false;
  }
}
// Pide confirmación antes de cambiar la versión con la que trabaja toda la app.
function modelSwitchBlocked() {
  return !state?.user?.studio_admin || studioBusy || recording || countdown || batch.active || savingDraft || state.job?.state === 'running';
}
function askActivateVersion(version) {
  if (modelSwitchBlocked()) return notice('Termina la grabación, el guardado o el entrenamiento antes de cambiar de modelo.', true);
  const requestedLanguage = language;
  const dialog = $('version-dialog');
  const when = new Date(version.created_at).toLocaleString('es-MX', {dateStyle:'medium',timeStyle:'short'});
  const accuracy = Number.isFinite(version.test_accuracy) ? ` · prueba real ${(version.test_accuracy*100).toFixed(1)} %` : '';
  $('version-dialog-description').textContent =
    `Versión ${version.version.slice(0,8)} del ${when}: ${version.labels.length} señas${accuracy}. ` +
    'Se apagará la cámara para cambiar con seguridad. Probar modelo y Traductor usarán esta versión para todos los usuarios de este servidor.';
  $('version-dialog-error').hidden = true;
  const accept = $('version-dialog-accept');
  accept.disabled = false;
  accept.onclick = async () => {
    if (modelSwitchBlocked() || language !== requestedLanguage) {
      $('version-dialog-error').textContent = 'Cambió el perfil o hay una operación en curso. Cierra esta ventana y vuelve a elegir el modelo.';
      $('version-dialog-error').hidden = false;
      return;
    }
    accept.disabled = true;
    studioBusy = true;
    renderModelSwitcher();
    try {
      await stopCamera();
      await api('/api/models/activate', {language:requestedLanguage, version:version.version});
      dialog.close();
      await loadVersions();
      await refresh();
      notice(`Modelo ${version.version.slice(0,8)} activado. Activa la cámara para probarlo.`);
    } catch (error) {
      if (dialog.open) {
        $('version-dialog-error').textContent = error.message;
        $('version-dialog-error').hidden = false;
        accept.disabled = false;
      } else notice(error.message, true);
    } finally {
      studioBusy = false;
      renderModelSwitcher();
    }
  };
  $('version-dialog-cancel').onclick = () => dialog.close();
  dialog.showModal();
}
// Una consulta por perfil; ignora respuestas viejas si se cambia de lengua o acceso.
async function loadVersions() {
  if (!state?.user?.studio_admin) return;
  const requestedLanguage = language;
  if (versionLoad?.language === requestedLanguage) return versionLoad.promise;
  const serial = ++versionSerial;
  const list = $('model-versions');
  list.setAttribute('aria-busy','true');
  const promise = (async () => {
    try {
      const result = await api('/api/models/list', {language:requestedLanguage});
      if (serial !== versionSerial || language !== requestedLanguage || !state?.user?.studio_admin) return;
      versionData = result.versions;
      versionDataLanguage = requestedLanguage;
      renderVersions();
    } catch (error) {
      if (serial === versionSerial && state?.user?.studio_admin) {
        $('model-switcher').dataset.state = 'error';
        $('model-switcher-status').textContent = error.message;
        notice(error.message, true);
      }
    } finally {
      if (serial === versionSerial) {
        versionLoad = null;
        list.removeAttribute('aria-busy');
        renderModelSwitcher(false);
      }
    }
  })();
  versionLoad = {language:requestedLanguage,promise};
  renderModelSwitcher(false);
  return promise;
}
function renderModelSwitcher(loadMissing = true) {
  const host = $('model-switcher');
  const select = $('model-version-select');
  const allowed = !!state?.user?.studio_admin;
  host.hidden = !allowed || !['recognition','translator','training'].includes(currentView);
  if (!allowed) {
    if (versionDataLanguage || versionLoad) {
      ++versionSerial; versionData = []; versionDataLanguage = null; versionLoad = null;
      select.replaceChildren(makeOption('', 'Entra en modo administrador'));
      delete select.dataset.signature;
    }
    return;
  }
  const ready = versionDataLanguage === language;
  const loading = !!versionLoad && versionLoad.language === language;
  const rows = ready ? versionData : [];
  const signature = language + ':' + rows.map(item => item.version + (item.active ? '*' : '')).join(',');
  if (select.dataset.signature !== signature) {
    select.replaceChildren(...(rows.length ? rows.map(item => makeOption(item.version,
      `${new Date(item.created_at).toLocaleString('es-MX',{dateStyle:'short',timeStyle:'short'})} · ${item.labels.length} señas · ${Number.isFinite(item.test_accuracy) ? (item.test_accuracy*100).toFixed(1)+' % prueba · ' : ''}${item.version.slice(0,8)}${item.active ? ' (Activo)' : ''}`)) : [makeOption('',ready ? 'No hay modelos guardados' : 'Cargando versiones…')]));
    select.value = rows.find(item => item.active)?.version || rows[0]?.version || '';
    select.dataset.signature = signature;
  }
  const blocked = modelSwitchBlocked();
  const chosen = rows.find(item => item.version === select.value);
  select.disabled = blocked || loading || !rows.length;
  $('model-switcher-apply').disabled = blocked || loading || !chosen || chosen.active;
  $('model-switcher-refresh').disabled = loading || blocked;
  if (loading) host.dataset.state = 'loading';
  else if (ready) host.dataset.state = blocked ? 'blocked' : 'ready';
  select.title = chosen ? `${chosen.version} · ${chosen.labels.length} señas` + (Number.isFinite(chosen.test_accuracy) ? ` · prueba ${(chosen.test_accuracy*100).toFixed(1)} %` : '') : '';
  if (loading) $('model-switcher-status').textContent = 'Cargando modelos guardados…';
  else if (ready) $('model-switcher-status').textContent = blocked
    ? 'Espera a que termine la operación en curso.'
    : chosen ? `${chosen.active ? 'En uso' : 'Seleccionado'}: ${chosen.labels.length} señas` +
      (Number.isFinite(chosen.test_accuracy) ? ` · prueba reservada ${(chosen.test_accuracy*100).toFixed(1)} %.` : ' · sin resultado de prueba disponible.')
      : 'Todavía no hay modelos guardados para esta lengua.';
  if (loadMissing && !host.hidden && !ready && !loading) void loadVersions();
}
$('model-version-select').addEventListener('change', () => renderModelSwitcher(false));
$('model-switcher-refresh').addEventListener('click', loadVersions);
$('model-switcher-apply').addEventListener('click', () => {
  const chosen = versionDataLanguage === language && versionData.find(item => item.version === $('model-version-select').value);
  if (chosen && !chosen.active) askActivateVersion(chosen);
});
// Explica etapas de rechazo, soporte y separación de reservas de una versión.
function renderRecognitionDiagnostics(version) {
  const protocol = version.validation_protocol;
  const diagnostics = version.recognition_diagnostics;
  const movement = version.motion_profile;
  if (!protocol && !diagnostics && !movement) return null;
  const section = node('section');
  section.append(node('h4', 'Validación y rechazos'));
  if (movement) {
    const names = (movement.moving_classes || []).map(i => version.labels?.[i]?.text).filter(Boolean);
    section.append(node('p', names.length ? `Movimiento observado en entrenamiento: ${names.join(', ')}. Haz el recorrido completo antes de mantener la posición final.` : 'No se identificaron clases con movimiento claramente separado del resto en este entrenamiento.', 'help'));
  }
  if (protocol) {
    section.append(node('p', protocol.independent_calibration
      ? 'Selección del modelo y calibración con grupos separados.'
      : 'Validación compartida: los umbrales y el modelo usan los mismos grupos.', 'help'));
    section.append(node('p', `Selección: ${protocol.selection_samples ?? '—'} tomas · Calibración: ${protocol.calibration_samples ?? '—'} tomas.`));
    if (protocol.note) section.append(node('p', protocol.note, 'help'));
  }
  const percent = value => Number.isFinite(value) ? (value * 100).toFixed(1) + ' %' : '—';
  const stageNames = {
    model: 'Clasificación sin filtros',
    network: 'Predicción del modelo',
    rival: 'Comparación entre formas similares',
    confidence: 'Confianza y ambigüedad',
    hand: 'Forma de las manos',
    temporal: 'Movimiento',
    final: 'Decisión final',
  };
  const splits = [
    ['validation', 'Validación del modelo'],
    ['calibration', 'Calibración · ajuste de umbrales'],
    ['test', 'Prueba reservada'],
  ];
  for (const [key, title] of splits) {
    const report = diagnostics?.[key];
    if (!report) continue;
    section.append(node('h4', title));
    if (report.stages?.length) {
      const table = node('table', undefined, 'data-table'), header = node('tr');
      for (const text of ['Etapa', 'Aceptadas / evaluadas', 'Cobertura', 'Aciertos aceptados', 'Errores aceptados', 'Correctas descartadas']) header.append(node('th', text));
      table.append(header);
      for (const stage of report.stages) {
        const row = node('tr');
        const values = [stageNames[stage.name] || stage.name,
          `${stage.accepted ?? '—'} / ${stage.evaluated ?? '—'}`, percent(stage.coverage),
          stage.correct_accepted ?? '—', stage.false_accepts ?? '—', stage.correct_rejected ?? '—'];
        for (const value of values) row.append(node('td', String(value)));
        table.append(row);
      }
      const wrapper = node('div', undefined, 'table-scroll');
      wrapper.append(table);
      section.append(wrapper);
    }
    if (report.unsupported_labels?.length) section.append(node('p',
      `Sin evidencia suficiente para confirmar: ${report.unsupported_labels.join(', ')}. Añade tomas variadas en sesiones nuevas.`, 'help'));
    if (report.policy_class_support?.length) {
      const table = node('table', undefined, 'data-table'), header = node('tr');
      for (const text of ['Seña', 'Tomas de calibración', 'Aceptadas al calibrar']) header.append(node('th', text));
      table.append(header);
      for (const item of report.policy_class_support) {
        const row = node('tr');
        for (const value of [item.text || item.id, item.support ?? '—', item.accepted ?? '—']) row.append(node('td', String(value)));
        table.append(row);
      }
      const wrapper = node('div', undefined, 'table-scroll');
      wrapper.append(table);
      section.append(wrapper);
    }
    if (report.note) section.append(node('p', report.note, 'help'));
  }
  section.append(node('p', 'Cobertura es la proporción de tomas aceptadas; no es precisión. Las correctas descartadas son aciertos del clasificador que los filtros rechazan, acumulados hasta cada etapa. Estos resultados sobre tomas guardadas no miden la confirmación con la cámara en vivo.', 'help'));
  return section;
}
// Muestra modelos y comparaciones y ofrece activación administrativa cuando corresponde.
function renderVersions() {
  const host = $('model-versions');
  host.replaceChildren();
  for (const version of versionData) {
    const card = node('article', undefined, 'version-card' + (version.active ? ' active' : ''));
    const validation = version.validation_decisions || {},
      test = version.test_decisions || {};
    card.append(
      node('span', version.active ? 'ACTIVO' : 'GUARDADO', 'small-label'),
      node(
        'h3',
        new Date(version.created_at).toLocaleString('es-MX', {
          dateStyle: 'medium',
          timeStyle: 'short',
        }),
      ),
      node(
        'p',
        `${version.version.slice(0, 8)} · ${version.labels.length} señas · ${version.samples} ejemplos`,
      ),
    );
    const metrics = node('div', undefined, 'version-metrics');
    metrics.append(
      node(
        'span',
        `F1 val. ${validation.macro_f1 === undefined ? '—' : (validation.macro_f1 * 100).toFixed(1) + ' %'}`,
      ),
      node(
        'span',
        `Cobertura ${test.coverage === undefined ? '—' : (test.coverage * 100).toFixed(1) + ' %'}`,
      ),
      node('span', `Prueba real ${version.test_accuracy === undefined ? '—' : (version.test_accuracy * 100).toFixed(1) + ' %'}`),
    );
    const synthetic = version.synthetic;
    const data = !synthetic || synthetic.mode === 'real' ? 'Solo tomas reales'
      : synthetic.mode === 'synthetic' ? `Solo sintéticas (${synthetic.total}) · experimental`
        : `Reales + ${synthetic.total} sintéticas`;
    const minutes = version.training_seconds ? ` · entrenado en ${Math.max(1, Math.round(version.training_seconds / 60))} min` : '';
    card.append(node('p', `${data}${minutes}`, 'help'));
    card.append(
      metrics,
      node('p', version.provenance?.note || 'Histórico: sin agrupación documentada.'),
    );
    if (version.active) {
      card.append(node('p', 'Esta es la versión que usan el Traductor y el Aprendizaje.', 'help'));
    } else {
      const use = node('button', 'Usar esta versión', 'primary');
      use.type = 'button';
      use.addEventListener('click', () => askActivateVersion(version));
      card.append(use);
    }
    const details = node('details');
    details.append(node('summary', 'Comparar y ver curvas'));
    // Las tablas y curvas históricas se construyen solo al abrir su versión.
    // Conserva el contenido y sus controles al cerrar y volver a abrir.
    details.addEventListener('toggle', () => {
      if (!details.open || details.dataset.loaded) return;
      details.dataset.loaded = 'true';
      const info = node(
        'p',
        `Prueba: ${(version.test_accuracy * 100).toFixed(1)} %. Predicciones aceptadas: ${test.accepted ?? '—'}/${test.evaluated ?? '—'}. ${version.model_comparison?.note || ''}`,
      );
      details.append(info);
      const recognitionDiagnostics = renderRecognitionDiagnostics(version);
      if (recognitionDiagnostics) details.append(recognitionDiagnostics);
      const evaluation = version.test_evaluation;
      const confusions = evaluation?.confusions || version.legacy_confusions;
      if (evaluation) {
        details.append(node('p', `Macro-F1 de prueba: ${(evaluation.macro_f1*100).toFixed(1)} %. Errores aceptados: ${evaluation.false_accepts}; rechazos: ${evaluation.rejected}/${evaluation.evaluated}.`));
        details.append(node('p', evaluation.unknown_note, 'help'));
        const table = node('table', undefined, 'data-table'), header = node('tr');
        for (const text of ['Seña', 'Precisión', 'Recall', 'F1', 'Ejemplos']) header.append(node('th', text));
        table.append(header);
        for (const item of evaluation.by_class) {
          const row = node('tr');
          for (const value of [item.text, ...['precision','recall','f1-score'].map(k => (100*item[k]).toFixed(1)+' %'), item.support]) row.append(node('td', String(value)));
          table.append(row);
        }
        details.append(table);
      }
      for (const pair of confusions?.pairs || []) details.append(node('p', `${pair.a_text} → ${pair.b_text}: ${pair.a_to_b}; ${pair.b_text} → ${pair.a_text}: ${pair.b_to_a}. Revisa ejemplos de ambas señas y añade sesiones variadas.`));
      for (const group of confusions?.groups || []) details.append(node('p', 'Grupo confundido: '+group.map(id => version.labels.find(l => l.id === id)?.text || id).join(', ')));
      for (const item of version.diagnostics?.dataset?.by_class || []) {
        if (item.recommendations.length) details.append(node('p', item.text+': '+item.recommendations.join(' '), 'help'));
      }
      for (const issue of version.model_comparison?.regressions || []) details.append(node('p', `Retroceso: ${version.labels.find(l => l.id === issue.id)?.text || issue.id} · ${issue.metric}: ${(100*issue.previous).toFixed(1)} → ${(100*issue.candidate).toFixed(1)} %.`));
      if (version.model_comparison && !version.model_comparison.comparable) details.append(node('p', 'No hay datos independientes comunes suficientes para certificar que supera a la versión anterior.', 'help'));
      for (const item of version.validation_by_class || []) {
        const weak = item.recall < .6 || item.accepted < 2 || (item.precision || 0) < .9 || item.coverage < .25;
        details.append(node('p', `${item.text}: recuperación ${(100 * item.recall).toFixed(0)}%, cobertura ${(100 * item.coverage).toFixed(0)}%, precisión confirmada ${item.precision == null ? '—' : (100 * item.precision).toFixed(0) + '%'}.${weak ? ' Necesita más ejemplos variados o revisar sus etiquetas.' : ''}`));
      }
      if (version.confusion_matrix) {
        const table = node('table', undefined, 'data-table'), header = node('tr');
        header.append(node('th', 'Real / predicha'));
        for (const label of version.labels) header.append(node('th', label.text));
        table.append(header);
        version.confusion_matrix.forEach((values, i) => {
          const row=node('tr'); row.append(node('th',version.labels[i].text));
          for (const value of values) row.append(node('td',String(value)));
          table.append(row);
        });
        const wrapper=node('div',undefined,'table-scroll');wrapper.append(table);details.append(wrapper);
      }
      if (version.diagnostics?.preprocessing_probe) {
        details.append(node('p',version.diagnostics.preprocessing_probe.note,'help'));
        for (const probe of version.diagnostics.preprocessing_probe.results) details.append(node('p',`${probe.preprocessing}: F1 de validación del sondeo ${(100*probe.validation_macro_f1).toFixed(1)} %.`));
        const reviews=version.diagnostics.label_review || [];
        if (reviews.length) details.append(node('p',`${reviews.length} ejemplos de entrenamiento se parecen a otra clase. Revisa sus etiquetas; el informe exportado contiene sus identificadores.`, 'help'));
      }
      if (version.independent_test_comparison?.comparable) {
        const comparison=version.independent_test_comparison;
        if (Number.isFinite(comparison.previous?.macro_f1) && Number.isFinite(comparison.candidate?.macro_f1))
          details.append(node('p',`Prueba común independiente (${comparison.samples} ejemplos): F1 anterior ${(100*comparison.previous.macro_f1).toFixed(1)} %, nuevo ${(100*comparison.candidate.macro_f1).toFixed(1)} %. Esta prueba no selecciona el modelo.`));
        else details.append(node('p', comparison.note || 'Esta versión no guardó ambos valores F1 de la comparación.', 'help'));
      }
      const download=node('button','Descargar evaluación','text-button');download.type='button';
      download.addEventListener('click',()=>{
        const url=URL.createObjectURL(new Blob([JSON.stringify(version,null,2)],{type:'application/json'}));
        const link=document.createElement('a');link.href=url;link.download=`sena-evaluacion-${version.version}.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      });
      details.append(download);
      if (version.history?.length) {
        for (const key of ['accuracy', 'loss']) {
          const chart = node('div', undefined, 'chart');
          chart.id = `version-${version.version}-${key}`;
          details.append(chart);
        }
      } else {
        details.append(node('p', 'Esta versión no guardó curvas por época.'));
      }
      if (version.history?.length) {
        drawCurve(
          `version-${version.version}-accuracy`,
          version.history,
          'accuracy',
          'val_accuracy',
          true,
        );
        drawCurve(`version-${version.version}-loss`, version.history, 'loss', 'val_loss', false);
      }
    });
    card.append(details);
    host.append(card);
  }
  if (!versionData.length)
    host.append(node('div', 'Todavía no hay versiones guardadas para esta lengua.', 'empty-state'));
}
// Solicita un ZIP del perfil activo y lo descarga sin mezclar lenguas.
async function exportDataset() {
  if (studioBusy) return;
  await stopCamera();
  studioBusy = true;
  try {
    const data = await api('/api/dataset/export', { language });
    const bytes = Uint8Array.from(atob(data.data), (c) => c.charCodeAt(0));
    downloadBlob(new Blob([bytes], { type: 'application/zip' }), data.filename);
    notice(`${data.samples} ejemplos exportados con su vocabulario y procedencia.`);
  } catch (e) {
    notice(e.message, true);
  } finally {
    studioBusy = false;
    if (state) render();
  }
}
// Descarga un recurso generado en memoria y libera después su URL temporal.
function downloadBlob(blob, name) {
  const url = URL.createObjectURL(blob),
    link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
// Lee el ZIP elegido y solicita validarlo e incorporarlo al perfil seleccionado.
async function importDataset(event) {
  const file = event.target.files[0];
  if (!file) return;
  if (file.size > 32 * 1024 * 1024) {
    event.target.value = '';
    return notice('El ZIP supera 32 MB.', true);
  }
  studioBusy = true;
  try {
    await stopCamera();
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = '';
    for (let offset = 0; offset < bytes.length; offset += 16384)
      binary += String.fromCharCode(...bytes.subarray(offset, offset + 16384));
    const result = await api('/api/dataset/import', { language, data: btoa(binary) });
    await refresh();
    notice(
      `${result.imported} ejemplos importados. ${result.skipped_duplicates} duplicados omitidos. El modelo no se modifica hasta entrenar.`,
    );
    auditData = null;
  } catch (e) {
    notice(e.message, true);
  } finally {
    event.target.value = '';
    studioBusy = false;
    if (state) render();
  }
}
// Mount the same camera controls in either recognition or dataset, never duplicate streams.
$('recognition-camera').append($('camera-workspace'));
const quality = node('div', undefined, 'quality-strip');
quality.id = 'quality-status';
quality.append(node('i', undefined, 'quality-dot'));
const qualityMessage = node('span', 'Activa la cámara para comprobar el encuadre.');
qualityMessage.id = 'quality-message';
const latency = node('small', '—');
latency.id = 'frame-latency';
quality.append(qualityMessage, latency);
$('camera-workspace').insertBefore(quality, $('recognition-tools'));
const alternatives = node('div');
alternatives.id = 'alternatives';
document.querySelector('.result-card').append(alternatives);
const participantLabel = $('capture-participant').parentElement;
participantLabel.classList.add('participant-field');
$('capture-controls').insertBefore(participantLabel, $('record'));
const provenanceNote = node(
  'p',
  'Graba cada seña en al menos tres sesiones. Si cambias de persona, usa otro identificador para separar sus datos al evaluar.',
  'help',
);
$('capture-controls').insertBefore(provenanceNote, $('record'));
$('capture-controls').hidden = true;
$('test-results').hidden = false;
$('training-results').hidden = false;
for (const button of document.querySelectorAll('[data-view]'))
  button.addEventListener('click', () => navigateStudio(button.dataset.view));
$('profile-select').addEventListener('change', async () => {
  await selectLanguage($('profile-select').value);
});
$('appearance').addEventListener('change', () => applyTheme($('appearance').value));
$('theme-toggle').addEventListener('click', () =>
  applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'),
);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
  if (localStorage.getItem('sena-theme') === 'system') applyTheme('system');
});
$('reduce-motion').checked = localStorage.getItem('sena-reduce-motion') === 'true';
document.documentElement.dataset.reduceMotion = String($('reduce-motion').checked);
$('reduce-motion').addEventListener('change', () => {
  localStorage.setItem('sena-reduce-motion', String($('reduce-motion').checked));
  document.documentElement.dataset.reduceMotion = String($('reduce-motion').checked);
});
$('inference-mode').value = localStorage.getItem('sena-confirmation') || 'sensitive';
$('inference-mode').addEventListener('change', () =>
  localStorage.setItem('sena-confirmation', $('inference-mode').value),
);
$('capture-participant').addEventListener('change', async () => {
  if (stream) await stopCamera();
});
$('vocabulary-search').addEventListener('input', filterVocabulary);
$('audit-dataset').addEventListener('click', auditDataset);
$('audit-filter').addEventListener('change', renderAudit);
$('audit-select-all').addEventListener('change', () => {
  $('sample-confirm').checked = false;
  for (const input of $('audit-rows').querySelectorAll('input'))
    input.checked = $('audit-select-all').checked;
});
$('delete-samples').addEventListener('click', () => modifySamples('delete'));
$('move-samples').addEventListener('click', () => modifySamples('move'));
$('refresh-versions').addEventListener('click', loadVersions);
$('export-dataset').addEventListener('click', exportDataset);
$('import-dataset').addEventListener('change', importDataset);
applyTheme(localStorage.getItem('sena-theme') || 'system');
window.addEventListener('hashchange', () => navigateStudio(location.hash.slice(1) || 'home'));
navigateStudio(location.hash.slice(1) || 'home');

// Abre el detalle de una toma con metadatos y curvas de movimiento y calidad.
async function previewSample(id) {
  try {
    await stopCamera();
    const result = await api('/api/dataset/sample', { language, sample: id });
    $('sample-dialog-title').textContent = result.sample.text + ' · ' + id.slice(0, 8);
    $('sample-dialog-info').textContent =
      `${result.timeline.length} fotogramas · ${Math.round(result.sample.quality.usable_ratio * 100)} % con buen encuadre · ${result.sample.metadata?.participant || 'Participante no registrado'}${result.sample.quality.boundary_warning ? ' · Movimiento al final: comprueba que la seña no esté recortada.' : ''}`;
    drawCurve('sample-motion-chart', result.timeline, 'motion', 'motion', false);
    drawCurve('sample-quality-chart', result.timeline, 'quality', 'quality', true);
    $('sample-dialog').showModal();
  } catch (e) {
    notice(e.message, true);
  }
}
$('close-sample').addEventListener('click', () => $('sample-dialog').close());

document.querySelector('.brand').addEventListener('click', (event) => {
  event.preventDefault();
  navigateStudio('home');
});

/* Mantiene el foco en el selector mientras se cambia de categoría. */
function selectPreference(key) {
  for (const button of document.querySelectorAll('[data-preference]')) {
    const selected = button.dataset.preference === key;
    button.setAttribute('aria-pressed', String(selected));
    $(button.getAttribute('aria-controls')).hidden = !selected;
    if (selected) animateUI($(button.getAttribute('aria-controls')));
  }
}
for (const button of document.querySelectorAll('[data-preference]'))
  button.addEventListener('click', () => selectPreference(button.dataset.preference));
selectPreference('general');

// Presentación del producto: reutiliza los controles y el estado existentes.
var productUIReady = false;
var generatorStep = 0;
function syncProductView(view) {
  if (!productUIReady) return;
  document.documentElement.dataset.view = view;
  $("recognition-metrics").open = view === "recognition";
  $("recognition-tools").hidden = !["recognition", "translator"].includes(view);
  closeMobileNavigation();
}
function renderProductUI() {
  if (!productUIReady) return;
  const p = profile();
  if (!p) return;
  const power = $("camera-power");
  power.disabled = stream
    ? $("stop-camera").disabled
    : $("start-camera").disabled;
  power.querySelector("span").textContent = stream
    ? "Apagar cámara"
    : cameraStarting
      ? "Iniciando…"
      : "Activar cámara";
  power.setAttribute("aria-pressed", String(!!stream));
  $("home-model-state").textContent = p.model
    ? "Modelo disponible"
    : "Sin modelo disponible";
  $("home-model-detail").textContent = p.model
    ? `${p.name || p.code} · ${p.model.labels.length} señas en el modelo activo. Las coincidencias provisionales se distinguen de las confirmadas.`
    : "Todavía no hay un modelo para este vocabulario. Puedes consultar Aprendizaje.";
  renderHomeVocabulary();
  const selected = p.labels.find((item) => item.text === selectedLetter);
  $("dataset-selected-name").textContent =
    selected?.text || "Selecciona una seña";
  $("dataset-selected-stats").textContent = selected
    ? `${selected.samples} tomas reales · ${selected.synthetic_samples || 0} sintéticas. ` +
      (p.model?.labels.some((item) => item.id === selected.id)
        ? "Incluida en el modelo activo."
        : selected.samples >= state.minimum_samples
          ? "Tiene el mínimo de tomas para entrenar; revisa su calidad y sesiones."
          : "Necesita más tomas reales.")
    : "Elige una fila del vocabulario para consultar sus muestras y preparar la siguiente captura.";
}
function renderHomeVocabulary() {
  const model = profile()?.model;
  const query = $("home-vocabulary-search")
    .value.trim()
    .toLocaleLowerCase("es-MX");
  const labels = (model?.labels || []).filter((item) =>
    item.text.toLocaleLowerCase("es-MX").includes(query),
  );
  $("home-vocabulary-list").replaceChildren(
    ...labels.map((item) => node("li", item.text)),
  );
  if (!labels.length)
    $("home-vocabulary-list").append(
      node(
        "li",
        model
          ? "No hay coincidencias."
          : "No hay vocabulario entrenado disponible.",
      ),
    );
}
function productSelectDataset(item) {
  if (recording || countdown || batch.active || savingDraft) {
    notice("Termina la captura actual antes de seleccionar otra seña.");
    return;
  }
  selectedLetter = item.text;
  if (selectedDraft) $("sign-name").value = item.text;
  for (const row of $("sample-list").children)
    row.setAttribute("aria-pressed", String(row.dataset.label === item.id));
  renderAlphabet();
  if (typeof renderVocabulary === "function") renderVocabulary();
  renderProductUI();
}
function setGeneratorStep(index) {
  generatorStep = Math.max(0, Math.min(4, index));
  for (const panel of document.querySelectorAll("[data-generator-step]"))
    panel.hidden = Number(panel.dataset.generatorStep) !== generatorStep;
  for (const button of document.querySelectorAll("[data-generator-go]"))
    button.setAttribute(
      "aria-current",
      String(Number(button.dataset.generatorGo) === generatorStep),
    );
  $("generator-back").disabled = generatorStep === 0;
  $("generator-forward").disabled = generatorStep === 4;
  $("generator-forward").querySelector("span").textContent =
    generatorStep === 3 ? "Ir a guardar" : "Continuar";
}
function closeMobileNavigation() {
  const restoreFocus =
    document.documentElement.classList.contains("navigation-open") &&
    $("team-navigation").contains(document.activeElement);
  document.documentElement.classList.remove("navigation-open");
  $("mobile-menu").setAttribute("aria-expanded", "false");
  $("nav-scrim").hidden = true;
  if (restoreFocus) $("main-content").focus({ preventScroll: true });
  if (matchMedia("(max-width: 760px)").matches)
    $("team-navigation").inert = true;
}
function initializeProductUI() {
  productUIReady = true;
  const root = document.documentElement;
  const sidebar = $("team-navigation");
  const mobile = matchMedia("(max-width: 760px)");
  const applyNavigation = () => {
    closeMobileNavigation();
    sidebar.inert = mobile.matches;
    const collapsed =
      !mobile.matches &&
      localStorage.getItem("sena-sidebar-collapsed") === "true";
    root.classList.toggle("sidebar-collapsed", collapsed);
    $("nav-collapse").setAttribute(
      "aria-label",
      collapsed ? "Expandir menú" : "Contraer menú",
    );
    $("nav-collapse").setAttribute(
      "title",
      collapsed ? "Expandir menú" : "Contraer menú",
    );
    $("nav-collapse").setAttribute("aria-expanded", String(!collapsed));
  };
  $("nav-collapse").addEventListener("click", () => {
    if (mobile.matches) {
      closeMobileNavigation();
      $("mobile-menu").focus();
      return;
    }
    localStorage.setItem(
      "sena-sidebar-collapsed",
      String(!root.classList.contains("sidebar-collapsed")),
    );
    applyNavigation();
  });
  $("mobile-menu").addEventListener("click", () => {
    if (root.classList.contains("navigation-open")) {
      closeMobileNavigation();
      return;
    }
    sidebar.inert = false;
    root.classList.add("navigation-open");
    $("nav-scrim").hidden = false;
    $("mobile-menu").setAttribute("aria-expanded", "true");
    sidebar.querySelector("a,button").focus();
  });
  $("nav-scrim").addEventListener("click", closeMobileNavigation);
  document.addEventListener("keydown", (event) => {
    if (!mobile.matches || !root.classList.contains("navigation-open")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeMobileNavigation();
      $("mobile-menu").focus();
    }
    if (event.key === "Tab") {
      const controls = [
        ...sidebar.querySelectorAll("button,a,input,select"),
      ].filter((el) => !el.disabled && el.getClientRects().length);
      const first = controls[0],
        last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
  });
  mobile.addEventListener("change", applyNavigation);
  applyNavigation();
  $("nav-appearance").addEventListener("click", async () => {
    await navigateStudio("settings");
    selectPreference("theme");
  });
  $("home-vocabulary-search").addEventListener("input", renderHomeVocabulary);
  $("camera-power").addEventListener("click", () =>
    (stream ? $("stop-camera") : $("start-camera")).click(),
  );
  for (const id of ["start-camera", "stop-camera"]) $(id).addEventListener("click", renderProductUI);
  $("camera-mirror").addEventListener("click", () => {
    const mirrored = $("camera-mirror").getAttribute("aria-pressed") !== "true";
    $("camera-mirror").setAttribute("aria-pressed", String(mirrored));
    $("camera-viewer").classList.toggle("is-unmirrored", !mirrored);
    document.querySelector(".camera-label").textContent = mirrored
      ? "Vista en espejo"
      : "Vista sin espejo";
  });
  const cameraDialog = $("camera-preferences");
  const openCameraPreferences = () => {
    if (cameraDialog.open) return;
    $("camera-device-dialog-host").append(
      document.querySelector(".camera-selector"),
    );
    cameraDialog.showModal();
  };
  $("camera-picker").addEventListener("click", openCameraPreferences);
  $("camera-preferences-open").addEventListener("click", openCameraPreferences);
  $("camera-preferences-close").addEventListener("click", () =>
    cameraDialog.close(),
  );
  cameraDialog.addEventListener("close", () =>
    $("camera-device-settings-host").append(
      document.querySelector(".camera-selector"),
    ),
  );
  $("camera-fullscreen").addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if ($("camera-viewer").requestFullscreen)
        await $("camera-viewer").requestFullscreen();
      else
        notice(
          "Este navegador no permite ampliar el visor. Usa la pantalla completa del navegador.",
        );
    } catch (_) {
      notice("No se pudo ampliar el visor en este navegador.");
    }
  });
  const alternativeHost = $("alternatives");
  const disclosure = node(
    "details",
    undefined,
    "disclosure alternatives-details",
  );
  disclosure.append(node("summary", "Coincidencias orientativas"));
  $("model-vocabulary-details").before(disclosure);
  disclosure.append(alternativeHost);
  disclosure.hidden = !alternativeHost.children.length;
  for (const button of document.querySelectorAll("[data-learning-panel]"))
    button.addEventListener("click", () => {
      for (const choice of document.querySelectorAll("[data-learning-panel]")) {
        const selected = choice === button;
        choice.setAttribute("aria-pressed", String(selected));
        $(choice.dataset.learningPanel).hidden = !selected;
      }
    });
  for (const button of document.querySelectorAll("[data-generator-go]"))
    button.addEventListener("click", () =>
      setGeneratorStep(Number(button.dataset.generatorGo)),
    );
  $("generator-back").addEventListener("click", () =>
    setGeneratorStep(generatorStep - 1),
  );
  $("generator-forward").addEventListener("click", () =>
    setGeneratorStep(generatorStep + 1),
  );
  setGeneratorStep(0);
  syncProductView(currentView);
  renderProductUI();
}
document.addEventListener("DOMContentLoaded", initializeProductUI);
