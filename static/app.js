const EXAMPLE =
  "Договорились выпустить первую версию в пятницу. Аня подготовит макет, Борис проверит форму.";

const el = {
  transcript: document.getElementById("transcript"),
  submit: document.getElementById("submit-btn"),
  label: document.querySelector(".button-label"),
  spinner: document.querySelector(".spinner"),
  hint: document.getElementById("hint"),
  counter: document.getElementById("counter"),
  example: document.getElementById("example-btn"),
  error: document.getElementById("error"),
  errorText: document.getElementById("error-text"),
  retry: document.getElementById("retry-btn"),
  result: document.getElementById("result"),
  summary: document.getElementById("summary"),
  tasks: document.getElementById("tasks"),
  noTasks: document.getElementById("no-tasks"),
  status: document.getElementById("status"),
  badge: document.getElementById("mode-badge"),
};

let maxChars = 20000;
let busy = false;

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const data = await res.json();
    maxChars = data.max_chars;
    el.badge.hidden = !data.demo;
    updateCounter();
  } catch (_) {
    /* интерфейс работает и без health */
  }
}

function updateCounter() {
  el.counter.textContent = `${el.transcript.value.length} / ${maxChars}`;
}

function setLoading(value) {
  busy = value;
  el.submit.disabled = value;
  el.retry.disabled = value;
  el.spinner.hidden = !value;
  el.label.textContent = value ? "Обрабатываю…" : "Обработать";
  el.status.textContent = value ? "Идёт обработка текста" : "";
}

function showHint(message) {
  el.hint.textContent = message;
  el.hint.hidden = false;
}

function clearHint() {
  el.hint.hidden = true;
}

function renderResult(data) {
  el.summary.textContent = data.summary;
  el.tasks.replaceChildren();

  if (!data.tasks || data.tasks.length === 0) {
    el.noTasks.hidden = false;
  } else {
    el.noTasks.hidden = true;
    for (const task of data.tasks) {
      const li = document.createElement("li");

      const action = document.createElement("div");
      action.className = "task-action";
      action.textContent = task.action;
      li.appendChild(action);

      if (task.assignee || task.due) {
        const chips = document.createElement("div");
        chips.className = "chips";
        if (task.assignee) {
          const chip = document.createElement("span");
          chip.className = "chip";
          chip.textContent = task.assignee;
          chips.appendChild(chip);
        }
        if (task.due) {
          const chip = document.createElement("span");
          chip.className = "chip";
          chip.textContent = `срок: ${task.due}`;
          chips.appendChild(chip);
        }
        li.appendChild(chips);
      }
      el.tasks.appendChild(li);
    }
  }

  el.result.hidden = false;
  el.status.textContent = "Готово";
}

async function submit() {
  if (busy) return;

  const text = el.transcript.value;
  // Валидация на клиенте: при пустом вводе запрос на сервер не уходит.
  if (!text.trim()) {
    showHint("Введите текст встречи — поле пустое.");
    el.result.hidden = true;
    el.error.hidden = true;
    el.transcript.focus();
    return;
  }
  if (text.length > maxChars) {
    showHint(`Текст длиннее ${maxChars} символов. Сократите его.`);
    return;
  }

  clearHint();
  el.error.hidden = true;
  setLoading(true);

  try {
    const res = await fetch("/api/summarize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript: text }),
    });
    const data = await res.json().catch(() => null);

    if (!res.ok) {
      const detail =
        data && typeof data.detail === "string"
          ? data.detail
          : "Не удалось обработать текст.";
      throw new Error(detail);
    }
    renderResult(data);
  } catch (err) {
    // Текст в поле не очищается — пользователь может повторить запрос.
    el.errorText.textContent = err.message || "Неизвестная ошибка.";
    el.error.hidden = false;
    el.result.hidden = true;
    el.status.textContent = "Ошибка обработки";
  } finally {
    setLoading(false);
  }
}

el.submit.addEventListener("click", submit);
el.retry.addEventListener("click", submit);
el.transcript.addEventListener("input", () => {
  clearHint();
  updateCounter();
});
el.example.addEventListener("click", () => {
  el.transcript.value = EXAMPLE;
  clearHint();
  updateCounter();
  el.transcript.focus();
});
el.transcript.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") submit();
});

loadHealth();
updateCounter();
