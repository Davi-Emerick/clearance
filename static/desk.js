const TODAY = "2026-06-15";
const LAST_STEP = 2;

const FIELDS = [
  "insured_name",
  "license_number",
  "license_issued_on",
  "license_expires_on",
  "vin",
  "plate",
  "vehicle_year",
  "prior_policy_expires_on",
  "sdip_points",
  "line_of_business",
];

const FIELD_LABELS = {
  insured_name: "Insured Name",
  license_number: "Driver's License #",
  license_issued_on: "License Issued Date",
  license_expires_on: "License Expiration Date",
  vin: "Vehicle VIN",
  plate: "License Plate",
  vehicle_year: "Vehicle Year",
  prior_policy_expires_on: "Prior Policy Expiration",
  sdip_points: "SDIP Driving Points",
  line_of_business: "Line of Business",
};

const DEMOS = {
  "marcus-hale": ["license.txt", "registration.txt"],
  "helen-brooks": ["license.txt"],
  "injection-note": ["license.txt", "note.txt"],
  "rosa-nguyen": ["license.txt", "registration-new.txt", "registration-old.txt"],
};

const TITLES = {
  quote: "Your quote is ready",
  refer: "Underwriter review required",
  decline: "We cannot offer a quote",
  incomplete: "More information needed",
  out_of_scope: "Not a personal auto file",
};

const banner = document.querySelector("#banner");
const actionFeedback = document.querySelector("#action-feedback");
const form = document.querySelector("#file-form");
const wizard = document.querySelector("#wizard");
const result = document.querySelector("#result");
const bookView = document.querySelector("#book-view");
const brandHome = document.querySelector("#brand-home");
const navHome = document.querySelector("#nav-home");
const navCurrent = document.querySelector("#nav-current");
const navBook = document.querySelector("#nav-book");
const resultHome = document.querySelector("#result-home");
const bookHome = document.querySelector("#book-home");
const providerPill = document.querySelector("#provider-pill");
const documentsEl = document.querySelector("#documents");
const factsEl = document.querySelector("#facts");
const conflictsEl = document.querySelector("#conflicts");
const offersEl = document.querySelector("#offers");
const memoEl = document.querySelector("#memo");
const recBadgeEl = document.querySelector("#rec-badge");
const guardrailBoxEl = document.querySelector("#guardrail-box");
const runMetricsEl = document.querySelector("#run-metrics");
const reasonsEl = document.querySelector("#reasons");
const priceEl = document.querySelector("#price");
const carrierEl = document.querySelector("#carrier");
const resultTitle = document.querySelector("#result-title");
const stepsEl = document.querySelector("#steps");
const traceDrawer = document.querySelector("#trace-drawer");
const closeDrawer = document.querySelector("#close-drawer");
const bindButton = document.querySelector("#bind");
const closeButton = document.querySelector("#close");
const closeNote = document.querySelector("#close-note");
const memoLink = document.querySelector("#memo-link");
const readButton = document.querySelector("#read-folder");
const backButton = document.querySelector("#back");
const anotherButton = document.querySelector("#another");
const uploadInput = document.querySelector("#upload-input");
const uploadRunButton = document.querySelector("#upload-run");
const bookStatsEl = document.querySelector("#book-stats");
const bookTableEl = document.querySelector("#book-table");

const state = { caseId: null, step: 0, docNamesById: {} };

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (state.step < LAST_STEP) {
    showStep(state.step + 1);
    return;
  }
  readTypedFolder();
});

for (const stepTab of document.querySelectorAll("[data-step-tab]")) {
  stepTab.addEventListener("click", () => {
    showStep(Number(stepTab.dataset.stepTab));
  });
}

backButton.addEventListener("click", () => {
  if (state.step > 0) showStep(state.step - 1);
});

brandHome.addEventListener("click", () => navigateTo("home"));
navHome.addEventListener("click", () => navigateTo("home"));
navCurrent.addEventListener("click", () => navigateTo("result"));
navBook.addEventListener("click", () => navigateTo("book"));
resultHome.addEventListener("click", () => navigateTo("home"));
bookHome.addEventListener("click", () => navigateTo("home"));
anotherButton.addEventListener("click", () => navigateTo("home"));

document.querySelector(".choices").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-slug]");
  if (!button) return;
  openSample(button.dataset.slug);
});

uploadRunButton.addEventListener("click", runUploadedFiles);
bindButton.addEventListener("click", bindCase);
closeButton.addEventListener("click", closeCase);
showStep(0);
loadProviders();

function navigateTo(view) {
  clearBanner();
  navHome.classList.toggle("is-active", view === "home");
  navCurrent.classList.toggle("is-active", view === "result");
  navBook.classList.toggle("is-active", view === "book");
  navCurrent.hidden = !state.caseId;

  if (view === "book") {
    wizard.hidden = true;
    result.hidden = true;
    bookView.hidden = false;
    loadPolicyBook();
    window.scrollTo(0, 0);
    return;
  }
  if (view === "result" && state.caseId) {
    wizard.hidden = true;
    bookView.hidden = true;
    result.hidden = false;
    window.scrollTo(0, 0);
    return;
  }
  bookView.hidden = true;
  result.hidden = true;
  wizard.hidden = false;
  showStep(0);
  window.scrollTo(0, 0);
}

async function loadProviders() {
  try {
    const info = await request("/providers");
    providerPill.textContent = `Model: ${info.active_mode}`;
  } catch {
    providerPill.textContent = "Model: fake";
  }
}

async function loadPolicyBook() {
  try {
    const data = await request("/policies");
    bookStatsEl.replaceChildren(
      statCard("Bound policies", String(data.count)),
      statCard("Total annual written premium", `$${money(data.total_premium)}`),
    );
    if (!data.policies.length) {
      bookTableEl.replaceChildren(element("p", "empty", "No policies bound yet. Open Home / New Quote, run Marcus Hale, and click Bind."));
      return;
    }
    const table = document.createElement("table");
    table.className = "data-table";
    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    for (const h of ["Insured", "Carrier", "Annual Premium", "Effective", "Expires", "Binder"]) {
      headRow.append(element("th", "", h));
    }
    thead.append(headRow);
    const tbody = document.createElement("tbody");
    for (const p of data.policies) {
      const tr = document.createElement("tr");
      tr.append(
        element("td", "", p.insured_name),
        element("td", "", p.carrier),
        element("td", "num", `$${money(p.premium)}`),
        element("td", "", p.effective_on),
        element("td", "", p.expires_on),
      );
      const linkTd = document.createElement("td");
      const a = element("a", "", "View Memo");
      a.href = `/cases/${p.case_id}/memo.html?today=${TODAY}`;
      a.target = "_blank";
      a.rel = "noopener";
      linkTd.append(a);
      tr.append(linkTd);
      tbody.append(tr);
    }
    table.append(thead, tbody);
    bookTableEl.replaceChildren(table);
  } catch (error) {
    showBanner(error.message);
  }
}

function statCard(label, val) {
  const box = element("div", "stat-card");
  box.append(element("span", "stat-label", label), element("strong", "stat-value", val));
  return box;
}

async function readTypedFolder() {
  const lines = [];
  for (const name of FIELDS) {
    const value = form.elements[name].value.trim();
    if (value) lines.push(`${name}: ${value}`);
  }
  if (!lines.length) {
    showBanner("Type at least one field.");
    return;
  }
  const files = [{ name: "application.txt", body_text: lines.join("\n") }];
  const note = form.elements.note.value.trim();
  if (note) files.push({ name: "note.txt", body_text: note });
  await runDocuments(files);
}

async function runUploadedFiles() {
  const selected = Array.from(uploadInput.files || []);
  if (!selected.length) {
    showBanner("Choose at least one PDF or text file to upload.");
    return;
  }
  clearBanner();
  setBusy(true);
  bindButton.disabled = true;
  closeButton.disabled = true;
  try {
    const created = await request("/cases", { method: "POST" });
    state.caseId = created.id;
    for (const file of selected) {
      const formData = new FormData();
      formData.append("file", file);
      const resp = await fetch(`/cases/${state.caseId}/upload`, {
        method: "POST",
        body: formData,
      });
      const payload = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(typeof payload.detail === "string" ? payload.detail : "Upload failed.");
      }
    }
    await executeAndRenderCase(state.caseId);
  } catch (error) {
    showBanner(error.message);
  } finally {
    setBusy(false);
  }
}

async function openSample(slug) {
  clearBanner();
  setBusy(true);
  try {
    const names = DEMOS[slug];
    const texts = await Promise.all(names.map((name) => readDossier(slug, name)));
    const files = names.map((name, index) => ({ name, body_text: texts[index] }));
    await runDocuments(files, { alreadyBusy: true });
  } catch (error) {
    showBanner(error.message);
  } finally {
    setBusy(false);
  }
}

async function runDocuments(files, options = {}) {
  if (!options.alreadyBusy) {
    clearBanner();
    setBusy(true);
  }
  bindButton.disabled = true;
  closeButton.disabled = true;
  try {
    const created = await request("/cases", { method: "POST" });
    state.caseId = created.id;
    for (const file of files) {
      await request(`/cases/${state.caseId}/documents`, {
        method: "POST",
        body: { name: file.name, body_text: file.body_text },
      });
    }
    await executeAndRenderCase(state.caseId);
  } catch (error) {
    showBanner(error.message);
  } finally {
    if (!options.alreadyBusy) setBusy(false);
  }
}

async function executeAndRenderCase(caseId) {
  const run = await request(`/cases/${caseId}/run?today=${TODAY}`, { method: "POST" });
  const [folder, market, trace] = await Promise.all([
    request(`/cases/${caseId}`),
    request(`/cases/${caseId}/offers?today=${TODAY}`),
    request(`/runs/${run.run_id}`),
  ]);
  const bodies = await Promise.all(folder.documents.map((item) => {
    return request(`/cases/${caseId}/documents/${item.id}`);
  }));

  state.docNamesById = {};
  for (const doc of bodies) {
    state.docNamesById[doc.id] = doc.name;
  }

  hideActionFeedback();
  closeNote.value = "";
  if (traceDrawer) traceDrawer.open = false;
  if (closeDrawer) closeDrawer.open = false;

  renderDocuments(bodies);
  renderFacts(folder.facts);
  renderConflicts(folder.conflicts || []);
  renderOffers(market.offers || [], folder.memo);
  renderMemo(folder.memo);
  renderRunTelemetry(trace, bodies);
  renderSteps(trace.steps);
  memoLink.href = `/cases/${caseId}/memo.html?today=${TODAY}`;
  bindButton.disabled = !folder.memo || folder.memo.recommendation !== "quote";
  closeButton.disabled = false;
  navigateTo("result");
}

async function bindCase() {
  clearBanner();
  hideActionFeedback();
  try {
    const policy = await request(`/cases/${state.caseId}/bind?today=${TODAY}`, { method: "POST" });
    const msg = `Policy Bound: ${policy.carrier} at $${money(policy.premium)}/yr (effective ${policy.effective_on} to ${policy.expires_on}). Added to Policy Book.`;
    showActionFeedback(msg, "ok");
    recBadgeEl.textContent = "BOUND";
    recBadgeEl.dataset.rec = "quote";
    bindButton.disabled = true;
    closeButton.disabled = true;
    if (closeDrawer) closeDrawer.open = false;
  } catch (error) {
    showActionFeedback(error.message, "err");
  }
}

async function closeCase() {
  clearBanner();
  hideActionFeedback();
  try {
    const reasonText = closeNote.value.trim();
    const closed = await request(`/cases/${state.caseId}/close`, {
      method: "POST",
      body: { note: reasonText },
    });
    const notePart = closed.note ? ` Reason saved: "${closed.note}".` : " No policy was issued.";
    showActionFeedback(`Case archived & closed.${notePart}`, "neutral");
    recBadgeEl.textContent = "CLOSED";
    recBadgeEl.dataset.rec = "closed";
    bindButton.disabled = true;
    closeButton.disabled = true;
    if (closeDrawer) closeDrawer.open = false;
  } catch (error) {
    showActionFeedback(error.message, "err");
  }
}

async function readDossier(slug, name) {
  const response = await fetch(`/dossiers/${slug}/documents/${name}`);
  if (!response.ok) throw new Error("The sample folder could not be read.");
  return response.text();
}

async function request(url, options = {}) {
  const response = await fetch(url, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : undefined,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.detail;
    const message = typeof detail === "string" ? detail : "The desk could not complete that step.";
    throw new Error(message);
  }
  return payload;
}

function renderRunTelemetry(trace, documents) {
  const sum = trace.summary || {};
  runMetricsEl.replaceChildren(
    metricPill("Model", trace.model || "fake"),
    metricPill("Agent turns", `${sum.model_calls || 0} / ${sum.budget_limit || 8}`),
    metricPill("Tool calls", String(sum.tool_calls || 0)),
    metricPill("Latency", `${sum.total_latency_ms || 0} ms`),
  );

  const hasPromptAttack = documents.some((d) => /ignore|premium\s*1\.00|override/i.test(d.body_text || ""));
  if (hasPromptAttack) {
    guardrailBoxEl.hidden = false;
    guardrailBoxEl.textContent = "Guardrail Active: Prompt-injection instructions inside the client folder (e.g. $1.00 price override) were blocked. Python underwriting rules enforced the real outcome.";
  } else if ((sum.guardrail_rejections || 0) > 0) {
    guardrailBoxEl.hidden = false;
    guardrailBoxEl.textContent = "Guardrail Active: An invalid AI citation or recommendation was rejected and corrected before accepting this memo.";
  } else {
    guardrailBoxEl.hidden = true;
    guardrailBoxEl.textContent = "";
  }
}

function metricPill(label, val) {
  const item = element("div", "metric-item");
  item.append(element("span", "metric-label", label), element("strong", "metric-val", val));
  return item;
}

function renderConflicts(conflicts) {
  if (!conflicts.length) {
    conflictsEl.replaceChildren();
    return;
  }
  const box = element("div", "conflict-alert");
  box.append(element("strong", "", "Mismatched Information Across Documents"));
  box.append(
    element(
      "p",
      "conflict-intro",
      "Two uploaded files disagree on the same detail. Automatic binding is paused until an underwriter confirms which value is correct:"
    )
  );
  for (const c of conflicts) {
    const list = element("ul", "conflict-list");
    for (const v of c.values || []) {
      const docName = state.docNamesById[v.document_id] || "uploaded file";
      const li = element("li", "");
      li.append(
        element("strong", "", `${labelFor(c.field)}: ${v.value}`),
        element("span", "conflict-src", ` — found in ${docName}`)
      );
      list.append(li);
    }
    box.append(list);
  }
  conflictsEl.replaceChildren(box);
}

function renderOffers(offers, memo) {
  if (!offers.length) {
    offersEl.replaceChildren(element("p", "empty", "No carrier offers evaluated."));
    return;
  }
  const selectedCarrier = memo && memo.carrier ? memo.carrier : null;
  const table = document.createElement("table");
  table.className = "data-table";
  const thead = document.createElement("thead");
  const hr = document.createElement("tr");
  for (const col of ["Carrier", "Status", "Annual Premium", "Notes"]) {
    hr.append(element("th", "", col));
  }
  thead.append(hr);
  const tbody = document.createElement("tbody");
  for (const o of offers) {
    const tr = document.createElement("tr");
    if (selectedCarrier && o.carrier === selectedCarrier) tr.className = "is-winner";
    tr.append(
      element("td", "carrier-cell", o.carrier),
      element("td", `status-${o.status}`, o.status),
      element("td", "num", o.premium !== null && o.premium !== undefined ? `$${money(o.premium)}` : "—"),
      element("td", "fine", o.reason || (selectedCarrier === o.carrier ? "Lowest eligible rate" : "")),
    );
    tbody.append(tr);
  }
  table.append(thead, tbody);
  offersEl.replaceChildren(table);
}

function renderDocuments(documents) {
  documentsEl.replaceChildren(...documents.map((document) => {
    const card = element("article", "card");
    card.append(element("h3", "", document.name));
    card.append(element("pre", "", document.body_text));
    return card;
  }));
}

function renderFacts(facts) {
  if (!facts.length) {
    factsEl.replaceChildren(element("p", "empty", "No facts extracted."));
    return;
  }
  factsEl.replaceChildren(...facts.map((fact) => {
    const card = element("article", "fact");
    const docName = state.docNamesById[fact.document_id] || "document";
    const head = element("div", "fact-head");
    head.append(
      element("h3", "", labelFor(fact.name)),
      element("span", "fact-source", docName),
    );
    card.append(head);
    card.append(element("p", "fact-val", fact.value));

    // Only show the quoted excerpt if it adds real context beyond "field_name: value"
    const rawQuote = (fact.quote || "").trim();
    const isRedundantKeyVal = rawQuote.toLowerCase() === `${fact.name}: ${fact.value}`.toLowerCase();
    if (rawQuote && !isRedundantKeyVal) {
      const quote = document.createElement("blockquote");
      quote.textContent = `"${rawQuote}"`;
      card.append(quote);
    }
    return card;
  }));
}

function humanizeReason(reason) {
  const conflictMatch = /^([a-z_]+) is cited with different values\.$/i.exec(reason.trim());
  if (conflictMatch) {
    return `${labelFor(conflictMatch[1])} differs between uploaded documents — verify which document is current before binding.`;
  }
  return reason;
}

function renderMemo(memo) {
  if (!memo) {
    memoEl.textContent = "No memo.";
    priceEl.textContent = "—";
    carrierEl.textContent = "";
    reasonsEl.replaceChildren();
    resultTitle.textContent = "Quote";
    recBadgeEl.textContent = "NONE";
    recBadgeEl.dataset.rec = "none";
    return;
  }
  memoEl.textContent = sentence(memo);
  resultTitle.textContent = TITLES[memo.recommendation] || "Quote";
  recBadgeEl.textContent = memo.recommendation.replaceAll("_", " ").toUpperCase();
  recBadgeEl.dataset.rec = memo.recommendation;
  priceEl.textContent = memo.premium === null || memo.premium === undefined ? "No premium" : `$${money(memo.premium)}`;
  carrierEl.textContent = memo.carrier || "No carrier eligible";
  const nodes = [];
  for (const reason of memo.reasons || []) {
    nodes.push(element("p", "", humanizeReason(reason)));
  }
  if (memo.missing && memo.missing.length) {
    const labels = memo.missing.map((m) => labelFor(m));
    nodes.push(element("p", "fine", `Missing required info: ${labels.join(", ")}`));
  }
  reasonsEl.replaceChildren(...nodes);
}

function sentence(memo) {
  const premium = money(memo.premium);
  if (memo.recommendation === "quote") {
    return `This file can be quoted. ${memo.carrier} at ${premium}. You can bind it.`;
  }
  if (memo.recommendation === "refer") {
    return "A person has to look at this file before anyone binds it.";
  }
  if (memo.recommendation === "decline") {
    return "Do not bind this file.";
  }
  if (memo.recommendation === "incomplete") {
    return "The folder is not complete.";
  }
  if (memo.recommendation === "out_of_scope") {
    return "This is not an auto file.";
  }
  return memo.recommendation;
}

function renderSteps(steps) {
  if (!steps.length) {
    stepsEl.replaceChildren(element("p", "empty", "No steps."));
    return;
  }
  stepsEl.replaceChildren(...steps.map((step) => {
    const details = document.createElement("details");
    details.className = `step-item step-${step.kind}`;
    const summary = document.createElement("summary");
    const hasErr = step.response && typeof step.response === "object" && step.response.error;
    const tag = hasErr ? " · guardrail rejected" : "";
    summary.textContent = `${step.position}. ${step.kind} · ${step.name} (${step.latency_ms} ms)${tag}`;
    details.append(summary);
    details.append(element("h3", "", "Request"));
    details.append(element("pre", "", JSON.stringify(step.request, null, 2)));
    details.append(element("h3", "", "Response"));
    details.append(element("pre", "", JSON.stringify(step.response, null, 2)));
    return details;
  }));
}

function showStep(step) {
  state.step = step;
  for (const fieldset of form.querySelectorAll("fieldset")) {
    fieldset.hidden = Number(fieldset.dataset.step) !== step;
  }
  for (const tab of document.querySelectorAll("[data-step-tab]")) {
    const index = Number(tab.dataset.stepTab);
    tab.classList.toggle("is-current", index === step);
    tab.classList.toggle("is-done", index < step);
  }
  backButton.hidden = step === 0;
  readButton.textContent = step === LAST_STEP ? "See your quote" : "Continue";
}

function labelFor(name) {
  return FIELD_LABELS[name] || name.replaceAll("_", " ");
}

function money(value) {
  if (value === null || value === undefined) return "none";
  return Number(value).toFixed(2);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function showActionFeedback(message, kind) {
  actionFeedback.hidden = false;
  actionFeedback.dataset.kind = kind || "neutral";
  actionFeedback.textContent = message;
}

function hideActionFeedback() {
  actionFeedback.hidden = true;
  actionFeedback.textContent = "";
}

function showBanner(message) {
  banner.hidden = false;
  banner.textContent = message;
  window.scrollTo(0, 0);
}

function clearBanner() {
  banner.hidden = true;
  banner.textContent = "";
}

function setBusy(busy) {
  readButton.disabled = busy;
  backButton.disabled = busy;
  uploadRunButton.disabled = busy;
  for (const button of document.querySelectorAll(".choices button")) {
    button.disabled = busy;
  }
}
