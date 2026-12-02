/* Beginner flow, separate research controls, and clear request errors. */
"use strict";

const state = {
  token: "",
  tasks: [],
  providers: {},
  datasetId: null,
  record: null,
  comparison: null,
  examples: []
};

const element = (id) => document.getElementById(id);

function message(id, text, isError = false) {
  const box = element(id);
  box.textContent = text;
  box.hidden = !text;
  box.classList.toggle("error", isError);
}

function showView(name) {
  document.querySelectorAll(".view").forEach((view) => {
    view.hidden = view.id !== "view-" + name;
  });
  document.querySelectorAll(".nav-button").forEach((button) => {
    const active = button.dataset.view === name;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Workbench-Token": state.token
    },
    body: JSON.stringify(body)
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    throw new Error("The Python app cannot be reached. Keep its terminal open and refresh this page.");
  }
  const text = await response.text();
  let result;
  try {
    result = JSON.parse(text);
  } catch (error) {
    throw new Error(
      "This preview is blocking the Python backend. Open the app directly in Chrome or Safari at http://127.0.0.1:8765."
    );
  }
  if (!response.ok) {
    throw new Error(result.error || "The request could not be completed.");
  }
  return result;
}

function clearResult() {
  state.record = null;
  element("empty-result").hidden = false;
  element("result-content").hidden = true;
}

function edited() {
  state.datasetId = null;
  element("demo").hidden = true;
  clearResult();
}

function addExample(args = "", expected = "") {
  const row = document.createElement("div");
  row.className = "example-row";
  const values = [
    ["Function arguments (JSON)", args, "example-args"],
    ["Expected answer (JSON)", expected, "example-expected"]
  ];
  values.forEach(([labelText, value, className]) => {
    const label = document.createElement("label");
    label.textContent = labelText;
    const input = document.createElement("input");
    input.className = className;
    input.value = value;
    input.addEventListener("input", edited);
    label.append(input);
    row.append(label);
  });
  const remove = document.createElement("button");
  remove.textContent = "Remove";
  remove.type = "button";
  remove.addEventListener("click", () => {
    row.remove();
    edited();
  });
  row.append(remove);
  element("examples").append(row);
}

function readExamples() {
  return Array.from(document.querySelectorAll(".example-row")).flatMap((row) => {
    const args = row.querySelector(".example-args").value.trim();
    const expected = row.querySelector(".example-expected").value.trim();
    if (!args && !expected) return [];
    try {
      const parsed = JSON.parse(args);
      if (!Array.isArray(parsed)) throw new Error();
      return [{ args: parsed, expected: JSON.parse(expected) }];
    } catch (error) {
      throw new Error("Check your example: arguments must be a JSON list, and the expected answer must also be valid JSON.");
    }
  });
}

function inputBody() {
  return {
    code: element("code").value,
    context: element("context").value,
    examples: readExamples(),
    dataset_id: state.datasetId,
    provider: element("provider").value,
    model: element("model").value.trim()
  };
}

function loadSample() {
  const task = state.tasks.find((item) => item.id === element("sample").value);
  if (!task) return;
  element("code").value = task.buggy_code;
  element("context").value = task.specification;
  element("examples").replaceChildren();
  task.visible_tests.forEach((test) => {
    addExample(JSON.stringify(test.args), JSON.stringify(test.expected));
  });
  state.datasetId = task.id;
  element("demo").hidden = false;
  clearResult();
  message("input-message", "Sample loaded. You can inspect its prewritten repair without an API key.");
  element("code").focus();
}

function activeConnection() {
  const provider = element("provider").value;
  return state.providers[provider] || {};
}

function updateConnectionStatus() {
  const provider = element("provider").value;
  const info = activeConnection();
  const model = element("model").value.trim();
  element("connection-status").textContent = info.configured
    ? `${info.label} · ${model || "choose an exact model ID"} · API access is checked when a request runs`
    : "No API key configured · Try a sample or use Copy prompt with ChatGPT, Claude, or Gemini.";
}

function reportText(report, label) {
  if (report.status === "not_tested") return null;
  if (report.status === "unsupported") {
    return "Automatic checking is unavailable for this syntax. The repair has not been verified by execution.";
  }
  if (report.status === "invalid_python") {
    return "The returned code has a syntax problem. Review it before using it.";
  }
  return `${report.passed}/${report.total} ${label} passed.`;
}

function displayRecord(record) {
  if (record.error) {
    message("input-message", record.error, true);
    if (record.raw_output) {
      element("response-json").value = record.raw_output;
      element("manual-panel").open = true;
    }
    return;
  }
  state.record = record;
  const answer = record.response;
  const labels = {
    authored_example_demo: "Sample walkthrough · prewritten reference repair, not an LLM result",
    live_llm: "Live model response · " + (record.model_metadata.returned_model || record.model_metadata.requested_model),
    manual_model_answer_unverified: "Pasted answer · provider origin has not been independently verified"
  };
  element("result-source").textContent = labels[record.source] || record.source;
  element("result-heading").textContent = answer.status === "needs_context"
    ? "The model needs more context"
    : "A small repair to review";
  element("diagnosis").textContent = answer.diagnosis || answer.explanation;
  element("repaired-code").textContent = answer.repaired_code;
  element("explanation").textContent = answer.explanation;
  element("assumptions").hidden = !answer.assumptions.length;
  element("assumptions").textContent = "Assumptions to check: " + answer.assumptions.join(" ");
  const checks = [
    reportText(record.visible, "provided example checks"),
    reportText(record.heldout, "extra sample checks")
  ].filter(Boolean);
  element("verification").textContent = checks.length
    ? checks.join(" ") + " Passing these examples does not prove the code is correct for every input."
    : "Not tested: add an input and expected answer to check this suggestion. The model's answer is not automatically proof of correctness.";
  const verified = record.visible.all_passed === true || record.heldout.all_passed === true;
  element("verification").classList.toggle("unknown", !verified);
  element("diff").textContent = record.diff || "No code changes.";
  element("empty-result").hidden = true;
  element("result-content").hidden = false;
}

async function runRepair(mode) {
  const button = element(mode === "demo" ? "demo" : mode === "manual" ? "check-manual" : "repair");
  message("input-message", "");
  button.disabled = true;
  try {
    if (mode === "live" && !activeConnection().configured) {
      message("input-message", "Connect a model first, or choose Copy prompt to use an LLM manually.");
      showView("connection");
      return;
    }
    const body = { ...inputBody(), mode, condition: "context_preserve" };
    if (mode === "manual") {
      body.response_json = element("response-json").value.trim();
      body.repaired_code = element("manual-code").value;
      body.explanation = element("manual-explanation").value;
    }
    message("input-message", mode === "live" ? "The model is checking your code. This can take a moment…" : "Preparing the repair…");
    const record = await request("/api/repair", body);
    message("input-message", "");
    displayRecord(record);
  } catch (error) {
    message("input-message", error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (error) {
    // Clipboard APIs can be restricted in previews; provide selectable text instead.
    const box = document.createElement("textarea");
    box.value = text;
    document.body.append(box);
    box.select();
    const copied = document.execCommand("copy");
    box.remove();
    if (!copied) throw new Error("Clipboard unavailable. Select and copy the text manually.");
  }
}

function download(value, name) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const conditionLabels = {
  code_only_preserve: "Code only · minimal-repair instruction",
  context_preserve: "Code with context · minimal-repair instruction",
  context_standard: "Code with context · ordinary instruction"
};

function displayComparison(comparison) {
  state.comparison = comparison;
  element("comparison-results").replaceChildren();
  comparison.conditions.forEach((entry) => {
    const card = document.createElement("section");
    card.className = "comparison-card";
    const title = document.createElement("h2");
    title.textContent = conditionLabels[entry.condition] || entry.condition;
    card.append(title);
    const prompt = document.createElement("textarea");
    prompt.readOnly = true;
    prompt.value = entry.prompt;
    prompt.setAttribute("aria-label", title.textContent + " prompt");
    card.append(prompt);
    const copy = document.createElement("button");
    copy.className = "text-button";
    copy.textContent = "Copy this prompt";
    copy.addEventListener("click", async () => {
      await copyText(entry.prompt);
      copy.textContent = "Copied";
    });
    card.append(copy);
    const note = document.createElement("p");
    if (entry.error || entry.record?.error) {
      note.textContent = entry.error || entry.record.error;
    } else if (entry.record) {
      const record = entry.record;
      const code = document.createElement("pre");
      code.textContent = record.response.repaired_code;
      card.append(code);
      note.textContent = record.response.explanation + " " +
        (reportText(record.heldout, "extra sample checks") || "No held-out test result.");
      const edits = document.createElement("p");
      edits.className = "hint";
      edits.textContent = `${record.changed_lines} inserted/deleted lines. Human preservation and explanation ratings are unscored.`;
      card.append(edits);
    } else {
      note.textContent = "Prompt prepared only. No model result has been generated.";
    }
    card.append(note);
    element("comparison-results").append(card);
  });
  element("export-comparison").hidden = false;
}

async function compare(runLive) {
  message("research-message", "");
  const button = element(runLive ? "run-comparison" : "build-comparison");
  button.disabled = true;
  try {
    if (runLive && !activeConnection().configured) {
      throw new Error("Connect a model first. You can still create and copy the comparison prompts without a key.");
    }
    message("research-message", runLive ? "Running two separate model requests…" : "Preparing the prompts…");
    const result = await request("/api/compare", {
      ...inputBody(), comparison: element("comparison").value, run_live: runLive
    });
    displayComparison(result);
    message("research-message", runLive ? "Comparison attempts saved below. Review both outputs and any errors." : "Prompts ready. No API requests were made.");
  } catch (error) {
    message("research-message", error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function start() {
  document.querySelectorAll(".nav-button").forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.view));
  });
  element("code").addEventListener("input", edited);
  element("context").addEventListener("input", edited);
  element("code").addEventListener("keydown", (event) => {
    if (event.key === "Tab") {
      event.preventDefault();
      const input = event.target;
      input.setRangeText("    ", input.selectionStart, input.selectionEnd, "end");
      edited();
    }
  });
  element("load-sample").addEventListener("click", loadSample);
  element("add-example").addEventListener("click", () => { addExample(); edited(); });
  element("repair").addEventListener("click", () => runRepair("live"));
  element("demo").addEventListener("click", () => runRepair("demo"));
  element("check-manual").addEventListener("click", () => runRepair("manual"));
  element("copy-prompt").addEventListener("click", async () => {
    try {
      const result = await request("/api/prompt", { ...inputBody(), condition: "context_preserve" });
      await copyText(result.prompt);
      message("input-message", "Prompt copied. Paste it into your chosen LLM, then use Bring back an answer.");
    } catch (error) { message("input-message", error.message, true); }
  });
  element("copy-code").addEventListener("click", async () => {
    if (state.record) await copyText(state.record.response.repaired_code);
  });
  element("export").addEventListener("click", () => {
    if (state.record) download(state.record, "python-repair.json");
  });
  element("build-comparison").addEventListener("click", () => compare(false));
  element("run-comparison").addEventListener("click", () => compare(true));
  element("export-comparison").addEventListener("click", () => download(state.comparison, "prompt-comparison.json"));
  element("comparison").addEventListener("change", () => {
    element("comparison-description").textContent = element("comparison").value === "context"
      ? "Both prompts ask for minimal repairs. Only the task description and visible examples change."
      : "Both prompts receive the same task context. Only the explicit preservation instruction changes.";
  });
  element("provider").addEventListener("change", () => {
    element("model").value = activeConnection().model || "";
    element("api-key").value = "";
    updateConnectionStatus();
  });
  element("save-connection").addEventListener("click", async () => {
    try {
      const result = await request("/api/configure", {
        provider: element("provider").value,
        model: element("model").value.trim(),
        api_key: element("api-key").value.trim()
      });
      Object.assign(activeConnection(), { configured: true, model: result.model });
      element("api-key").value = "";
      updateConnectionStatus();
      message("connection-message", result.message + " Return to Fix my code when ready.");
    } catch (error) { message("connection-message", error.message, true); }
  });
  try {
    const bootstrap = await request("/api/bootstrap");
    state.token = bootstrap.token;
    state.tasks = bootstrap.tasks;
    state.providers = bootstrap.providers;
    state.tasks.forEach((task) => {
      const option = document.createElement("option");
      option.value = task.id;
      option.textContent = task.title;
      element("sample").append(option);
    });
    element("model").value = activeConnection().model || "";
    updateConnectionStatus();
  } catch (error) {
    message("startup-error", error.message, true);
    element("connection-status").textContent = "The page cannot reach the local Python backend.";
  }
}

start();
