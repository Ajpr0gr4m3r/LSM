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
