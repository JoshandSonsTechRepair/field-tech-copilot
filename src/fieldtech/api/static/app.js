const token = document.querySelector('meta[name="fieldtech-token"]').content;

const state = {
  cases: [],
  current: null,
  request: "",
  requestCase: null,
  reading: false,
  writeVersion: 0,
  reloadNeeded: "",
  observationDrafts: new Map(),
  unconfirmedNotes: new Map(),
  testDrafts: new Map(),
};

const el = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function safeUrl(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function formatDate(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

async function api(path, options = {}) {
  const headers = {
    "X-Fieldtech-Token": token,
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(options.headers || {}),
  };
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    const message = (await response.text()) || `${response.status} ${response.statusText}`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return null;
  return response;
}

function syncControls() {
  const busy = Boolean(state.request);
  const locked = busy || state.reading || Boolean(state.reloadNeeded);
  const active = state.current?.status === "active";
  el("busy").classList.toggle("hidden", !busy && !state.reading);
  const waitingCase = state.requestCase && state.cases.find(item => item.id === state.requestCase);
  el("busy-text").textContent = state.request ? [waitingCase?.title, state.request].filter(Boolean).join(" · ") : (state.reading ? "Reading saved cases…" : "");
  el("case-view").setAttribute("aria-busy", String(busy && state.current?.id === state.requestCase));
  el("request-error").textContent = state.reloadNeeded;
  el("request-error").classList.toggle("hidden", !state.reloadNeeded);
  document.querySelectorAll("#new-case-form :is(input,textarea,button), #new-case-toggle, #empty-new-case").forEach(control => {
    control.disabled = locked;
  });
  document.querySelectorAll("#observation-form :is(textarea,button), #refresh-case, #close-case, #test-result-form button").forEach(control => {
    control.disabled = locked || !active;
  });
  document.querySelectorAll("#case-list button").forEach(control => { control.disabled = state.reading; });
  el("delete-case").disabled = locked || !state.current;
  el("export-case").disabled = !state.current || Boolean(state.reloadNeeded) ||
    (state.current.id === state.requestCase && state.current.assessment_status !== "pending");
  el("reload-cases").disabled = state.reading;
  el("quit-app").disabled = locked;
  el("change-case-mode").disabled = locked || !active || !state.current.updated_at;
}

function toast(message) {
  const node = el("toast");
  node.textContent = message;
  node.classList.remove("hidden");
  window.setTimeout(() => node.classList.add("hidden"), 3500);
}

function rememberTestDraft() {
  const result = el("test-result");
  const test = state.current?.assessment?.next_test;
  if (!test || !result) return;
  if (result.value) state.testDrafts.set(state.current.id, {testId:test.id, result:result.value, outcome:el("test-outcome").value});
  else state.testDrafts.delete(state.current.id);
}

function requestFailure(error) {
  state.reloadNeeded = error.status === 401
    ? "Your connection to this notebook expired. Reload the browser page and check the case history before retrying."
    : error.status === 409
      ? "The notebook could not accept this request. Reload cases and check the latest case history before retrying."
      : "The notebook did not confirm this request. Reload cases and check the saved case history before retrying.";
}

async function withBusy(message, work, caseId = null) {
  if (state.request || state.reading || state.reloadNeeded) return;
  rememberTestDraft();
  state.request = message;
  state.requestCase = caseId;
  if (caseId && state.current?.id === caseId) renderCase(state.current);
  syncControls();
  try {
    await work();
    return true;
  } catch (error) {
    requestFailure(error);
  } finally {
    state.request = "";
    state.requestCase = null;
    state.writeVersion++;
    if (state.current && (state.current.id === caseId || state.reloadNeeded)) renderCase(state.current);
    syncControls();
  }
}

async function loadHealth() {
  try {
    const response = await api("/api/health");
    const health = await response.json();
    const node = el("health");
    const localAiReady = health.diagnostic_capable && health.model_ready;
    node.className = `health ${localAiReady || health.reasoning_mode === "demo_fixture" ? "health-ready" : "health-degraded"}`;
    node.textContent = localAiReady
      ? `Local AI ready · ${health.model} · ${health.knowledge_cards} cards`
      : health.reasoning_mode === "demo_fixture"
        ? `Offline notebook ready · demo reasoning only · ${health.knowledge_cards} cards`
        : `Needs attention · ${health.model_message}`;
    el("quit-app").classList.toggle("hidden", !health.can_quit);
  } catch (error) {
    el("health").className = "health health-degraded";
    el("health").textContent = "Local stack unavailable";
  }
}

async function loadCases(caseId = null) {
  if (state.reading) return;
  rememberTestDraft();
  state.reading = true;
  syncControls();
  try {
    const path = caseId ? `/api/cases/${encodeURIComponent(caseId)}` : "/api/cases";
    const version = state.writeVersion;
    let data = await (await api(path)).json();
    // A write may finish while a read-only case switch or list reload is in flight.
    if (version !== state.writeVersion) data = await (await api(path)).json();
    if (caseId) {
      showReturnedCase(data, caseId);
    } else {
      state.cases = data;
      state.reloadNeeded = "";
      if (state.current) {
        const current = data.find(item => item.id === state.current.id);
        if (current) showCase(current);
        else clearSelection();
      }
      renderCaseList();
    }
  } catch (error) {
    requestFailure(error);
    if (state.current) renderCase(state.current);
  } finally {
    state.reading = false;
    syncControls();
  }
}

function renderCaseList() {
  const list = el("case-list");
  if (!state.cases.length) {
    list.innerHTML = '<p class="muted sidebar-empty">No cases yet.</p>';
    return;
  }
  list.innerHTML = state.cases
    .map(
      (item) => `
        <button class="case-list-item ${state.current?.id === item.id ? "active" : ""}" data-case-id="${escapeHtml(item.id)}" type="button">
          <span class="case-list-title">${escapeHtml(item.title)}</span>
          <span class="case-list-meta"><span class="status-dot ${escapeHtml(item.status)}"></span>${escapeHtml(item.status)} · ${escapeHtml(formatDate(item.updated_at))}</span>
        </button>
      `,
    )
    .join("");
  list.querySelectorAll("[data-case-id]").forEach((button) => {
    button.addEventListener("click", () => {
      const id = button.dataset.caseId;
      loadCases(id);
    });
  });
}

function showCase(item) {
  if (state.current?.id !== item.id) {
    if (state.current) state.observationDrafts.set(state.current.id, el("observation-text").value);
    el("observation-text").value = state.observationDrafts.get(item.id) || "";
  }
  state.current = item;
  const receipt = state.unconfirmedNotes.get(item.id);
  if (receipt && item.observations.some(note =>
    !receipt.known.has(note.id) && note.source === "technician" && note.text === receipt.text)) {
    if (el("observation-text").value.trim() === receipt.text) el("observation-text").value = "";
    state.observationDrafts.delete(item.id);
    state.unconfirmedNotes.delete(item.id);
  }
  el("empty-state").classList.add("hidden");
  el("case-view").classList.remove("hidden");
  el("view-title").textContent = item.title;
  el("case-status").textContent = item.status === "closed" ? "Closed case" : "Active case";
  el("view-complaint").textContent = item.complaint;
  renderCaseList();
  renderCase(item);
  syncControls();
}

function showReturnedCase(item, expectedId, select = true) {
  if (!item?.id || (expectedId && item.id !== expectedId)) throw new Error("The returned case did not match.");
  state.cases = [item, ...state.cases.filter(candidate => candidate.id !== item.id)]
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  if (select) showCase(item);
  else renderCaseList();
}

function clearSelection() {
  if (state.current) {
    state.observationDrafts.delete(state.current.id);
    state.unconfirmedNotes.delete(state.current.id);
    state.testDrafts.delete(state.current.id);
  }
  state.current = null;
  el("observation-text").value = "";
  el("case-view").classList.add("hidden");
  el("empty-state").classList.remove("hidden");
  renderCaseList();
}

function renderCase(item) {
  const error = el("case-error");
  const failed = item.assessment_status === "failed" || Boolean(item.last_error);
  const changing = item.id === state.requestCase;
  const closed = item.status === "closed";
  const inspection = item.inspection_only === true;
  el("case-mode").textContent = inspection ? "Look-only mode" : (closed ? "Suggested-check mode" : "Suggested checks enabled");
  el("change-case-mode").textContent = inspection ? "Allow suggested checks…" : "Use look-only mode";
  el("change-case-mode").classList.toggle("hidden", closed);
  el("record-observation").textContent = inspection ? "Save observation" : "Record & reassess";
  el("refresh-case").textContent = inspection ? "Update guidance" : "Reassess";
  error.classList.toggle("hidden", !failed || changing);
  error.textContent = failed ? (inspection ? "The notebook could not update look-only guidance. Review the saved case and try Update guidance."
    : item.last_error?.startsWith("Guardrail rejected")
    ? "Safety checks withheld the latest response. Review the saved evidence before reassessing."
    : "The last assessment failed. Check the model status and the saved evidence before reassessing.") : "";
  const fresh = !changing && !state.reloadNeeded && !failed;
  const assessment = fresh && !inspection && item.assessment_status === "accepted" ? item.assessment : null;
  const observationGuide = fresh && inspection && item.assessment_status === "inspection" ? item.assessment : null;
  const waiting = changing ? "Waiting for the notebook to confirm this request."
    : state.reloadNeeded ? "Reload cases to see the latest saved evidence."
    : item.status === "closed" ? "This case is closed. Its recorded work is available below."
    : inspection ? "Review the saved case or choose Update guidance to get its observation question."
    : failed ? "Review the recorded work or add an observation before requesting another assessment."
    : "An assessment is pending. Reload cases to check for a result, or choose Reassess to request a new assessment.";
  el("assessment-card").innerHTML = assessment
    ? `
      <div class="panel-heading">
        <div><div class="eyebrow">${closed ? "Final assessment · closed case" : "Current assessment"}</div><h2>${escapeHtml(assessment.disposition.replaceAll("_", " "))}</h2></div>
        <span class="disposition">${escapeHtml(formatDate(assessment.generated_at))}</span>
      </div>
      <p class="assessment-summary">${escapeHtml(assessment.summary)}</p>
      ${closed ? "" : `<p class="technician-message">${escapeHtml(assessment.technician_message)}</p>`}
      ${!closed && assessment.clarifying_questions?.length ? `<div class="uncertainties"><strong>Questions to answer</strong><ul>${assessment.clarifying_questions.map(value => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${assessment.uncertainties?.length ? `<div class="uncertainties"><strong>Still uncertain</strong><ul>${assessment.uncertainties.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
    `
    : observationGuide ? `<div class="eyebrow">Notebook observation guidance</div>
      <h2>${closed ? "Final look-only summary" : escapeHtml(observationGuide.clarifying_questions?.[0] || "Record an observation")}</h2>
      <p>${escapeHtml(closed ? observationGuide.summary : observationGuide.technician_message)}</p>`
    : `<div class="eyebrow">Assessment status</div><p>${escapeHtml(waiting)}</p>`;

  const draft = state.testDrafts.get(item.id);
  if (draft && item.completed_tests.some(result => result.proposal.id === draft.testId && result.result.trim() === draft.result.trim())) {
    state.testDrafts.delete(item.id);
  }
  const outstanding = state.testDrafts.get(item.id);
  const showDraft = outstanding && !changing && (closed || outstanding.testId !== assessment?.next_test?.id);
  el("test-draft").classList.toggle("hidden", !showDraft);
  el("test-draft-text").textContent = showDraft ? outstanding.result : "";
  renderNextAction(item, closed ? null : assessment);
  el("next-action-card").classList.toggle("hidden", inspection);
  renderHypotheses(assessment?.hypotheses || []);
  renderCitations(assessment?.citations || []);
  renderTimeline(item);
  renderDevice(item.device);
}

function renderNextAction(item, assessment) {
  const node = el("next-action-card");
  if (!assessment) {
    node.innerHTML = '<div class="next-label">Next step</div><p>No current action is available.</p>';
    return;
  }
  if (assessment?.next_test) {
    const test = assessment.next_test;
    node.innerHTML = `
      <div class="next-label"><span>Next best test</span><span class="risk risk-${escapeHtml(test.risk)}">${escapeHtml(test.risk)}</span></div>
      <h2>${escapeHtml(test.title)}</h2>
      <p>${escapeHtml(test.rationale)}</p>
      ${test.prerequisites?.length ? `<div class="expected"><strong>Before you start</strong><ul>${test.prerequisites.map(value => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${test.rollback ? `<div class="expected"><strong>Rollback</strong><p>${escapeHtml(test.rollback)}</p></div>` : ""}
      ${test.requires_confirmation ? '<div class="alert alert-warning"><strong>Confirmation required.</strong> Review the prerequisites and rollback before performing this step.</div>' : ""}
      <ol class="steps">${test.instructions.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>
      ${test.expected_results?.length ? `<div class="expected"><strong>Useful result branches</strong><ul>${test.expected_results.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${test.repeat_reason ? `<div class="alert alert-warning"><strong>Repeat requested:</strong> ${escapeHtml(test.repeat_reason)}</div>` : ""}
      <form id="test-result-form" class="test-result-form">
        <label>What happened?<textarea id="test-result" required rows="3" maxlength="8000" placeholder="Record the observed result in normal language."></textarea></label>
        <div class="test-result-controls">
          <label>Outcome<select id="test-outcome"><option value="other">Other</option><option value="pass">Pass / expected</option><option value="fail">Fail / abnormal</option><option value="inconclusive">Inconclusive</option><option value="blocked">Blocked</option></select></label>
          ${test.requires_confirmation ? '<label class="confirm"><input id="test-confirmed" type="checkbox" required> I reviewed and confirmed this risky step</label>' : ""}
          <button class="primary" type="submit">Record result &amp; reassess</button>
        </div>
      </form>
    `;
    const draft = state.testDrafts.get(item.id);
    if (draft?.testId === test.id) {
      el("test-result").value = draft.result;
      el("test-outcome").value = draft.outcome;
    }
    el("test-result-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      await completeCurrentTest(item.id, test);
    });
    return;
  }

  if (assessment?.intervention) {
    const action = assessment.intervention;
    node.innerHTML = `
      <div class="next-label"><span>Proposed intervention</span><span class="risk risk-${escapeHtml(action.risk)}">${escapeHtml(action.risk)}</span></div>
      <h2>${escapeHtml(action.title)}</h2>
      <p>${escapeHtml(action.rationale)}</p>
      ${action.prerequisites?.length ? `<div class="expected"><strong>Before you start</strong><ul>${action.prerequisites.map(value => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${action.rollback ? `<div class="expected"><strong>Rollback</strong><p>${escapeHtml(action.rollback)}</p></div>` : ""}
      ${action.requires_confirmation ? '<div class="alert alert-warning"><strong>Technician confirmation required.</strong> Review these conditions before performing this intervention.</div>' : ""}
      <ol class="steps">${action.steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>
      <div class="expected"><strong>Verify afterward</strong><ul>${action.verification.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>
    `;
    return;
  }

  node.innerHTML = `
    <div class="next-label"><span>No action proposed</span></div>
    <h2>Record more evidence or escalate.</h2>
    <p>The latest validated assessment did not provide a safe next test or supported intervention.</p>
  `;
}

function renderHypotheses(items) {
  el("hypotheses").innerHTML = items.length
    ? items
        .map(
          (item) => `
            <article class="hypothesis">
              <div><span class="hypothesis-status status-${escapeHtml(item.status)}">${escapeHtml(item.status)}</span><span class="confidence">${escapeHtml(item.confidence)}</span></div>
              <strong>${escapeHtml(item.label)}</strong>
              ${item.evidence_for?.length ? `<p><strong>What may support it</strong> · ${escapeHtml(item.evidence_for.join(" · "))}</p>` : ""}
              ${item.evidence_against?.length ? `<p><strong>What may point elsewhere</strong> · ${escapeHtml(item.evidence_against.join(" · "))}</p>` : ""}
            </article>
          `,
        )
        .join("")
    : '<p class="muted">No possible causes listed yet.</p>';
}

function renderCitations(items) {
  el("citations").innerHTML = items.length
    ? items
        .map((item) => {
          const url = safeUrl(item.source_url);
          const title = escapeHtml(item.title);
          return `
            <article class="citation">
              ${url ? `<a href="${escapeHtml(url)}" target="_blank" rel="noreferrer">${title}</a>` : `<strong>${title}</strong>`}
              <span>${escapeHtml(item.source_title)}</span>
              <span>Verified ${escapeHtml(item.verified_at || "unknown")}</span>
            </article>
          `;
        })
        .join("")
    : '<p class="muted">No local sources cited.</p>';
}

function renderTimeline(item) {
  const events = [
    ...item.observations.map((value) => ({
      at: value.created_at,
      label: "Observation",
      title: value.text,
      detail: value.source,
    })),
    ...item.completed_tests.map((value) => ({
      at: value.completed_at,
      label: "Test completed",
      title: value.proposal.title,
      detail: `${value.outcome}: ${value.result}`,
    })),
  ].sort((a, b) => new Date(b.at) - new Date(a.at));
  el("timeline").innerHTML = events.length
    ? events
        .map(
          (event) => `
            <article class="timeline-item">
              <div class="timeline-marker"></div>
              <div><span>${escapeHtml(event.label)} · ${escapeHtml(formatDate(event.at))}</span><strong>${escapeHtml(event.title)}</strong><p>${escapeHtml(event.detail)}</p></div>
            </article>
          `,
        )
        .join("")
    : '<p class="muted">No observations or completed tests yet.</p>';
}

function renderDevice(device) {
  const values = [
    ["Manufacturer", device.manufacturer],
    ["Model", device.model],
    ["OS", device.operating_system],
    ["Notes", device.notes],
  ].filter(([, value]) => value);
  el("device-details").innerHTML = values.length
    ? values.map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("")
    : '<p class="muted">Not recorded.</p>';
}

async function postCaseUpdate(message, caseId, suffix, body, onSaved) {
  if (!caseId || caseId !== state.current?.id || state.current.status !== "active") return;
  await withBusy(message, async () => {
    const response = await api(`/api/cases/${encodeURIComponent(caseId)}/${suffix}`, {
      method: "POST",
      ...(body === undefined ? {} : {body: JSON.stringify(body)}),
    });
    showReturnedCase(await response.json(), caseId, state.current?.id === caseId);
    if (onSaved) onSaved();
  }, caseId);
}

async function completeCurrentTest(caseId, test) {
  if (state.request || state.reloadNeeded || state.current?.id !== caseId || state.current.inspection_only ||
      state.current.assessment_status !== "accepted" || state.current.assessment?.next_test?.id !== test.id) return;
  const body = {
    result: el("test-result").value.trim(),
    outcome: el("test-outcome").value,
    confirmed: el("test-confirmed")?.checked || false,
  };
  if (!body.result || (test.requires_confirmation && !body.confirmed)) return;
  await postCaseUpdate("Sending the test result and requesting an assessment…", caseId,
    `tests/${encodeURIComponent(test.id)}/complete`, body, () => { state.testDrafts.delete(caseId); });
}

function toggleNewCase(show = null) {
  const form = el("new-case-form");
  const shouldShow = show ?? form.classList.contains("hidden");
  form.classList.toggle("hidden", !shouldShow);
  if (shouldShow) el("case-complaint").focus();
}

el("new-case-toggle").addEventListener("click", () => toggleNewCase());
el("empty-new-case").addEventListener("click", () => toggleNewCase(true));
el("new-case-cancel").addEventListener("click", () => toggleNewCase(false));
el("reload-cases").addEventListener("click", () => loadCases());

el("quit-app").addEventListener("click", async () => {
  const stopped = await withBusy("Closing the notebook…", () => api("/api/system/shutdown", {method:"POST"}));
  if (stopped) document.body.innerHTML = `
    <main class="stopped-screen">
      <div class="brand-mark">FT</div>
      <h1>Field Tech Copilot has stopped.</h1>
      <p>You can close this browser tab.</p>
    </main>`;
});

el("new-case-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const startCase = state.current?.id;
  const inspection = el("case-inspection-only").checked;
  await withBusy(inspection ? "Opening a look-only case…" : "Sending the new case and requesting its first assessment…", async () => {
    const response = await api("/api/cases", {
      method: "POST",
      body: JSON.stringify({
        title: el("case-title").value.trim() || null,
        complaint: el("case-complaint").value.trim(),
        inspection_only: inspection,
        device: {notes: el("case-device").value.trim() || null},
      }),
    });
    showReturnedCase(await response.json(), null, !state.reading && state.current?.id === startCase);
    form.reset();
    toggleNewCase(false);
  });
});

el("observation-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = el("observation-text").value.trim();
  const caseId = state.current?.id;
  if (!text || !caseId || state.current.status !== "active" || state.request || state.reading || state.reloadNeeded) return;
  state.unconfirmedNotes.set(caseId, {text, known:new Set(state.current.observations.map(note => note.id))});
  const message = state.current.inspection_only ? "Saving your look-only observation…" : "Sending your observation and requesting an assessment…";
  await postCaseUpdate(message, caseId, "observations", {text}, () => {
    if (state.current?.id === caseId) el("observation-text").value = "";
    state.observationDrafts.delete(caseId);
    state.unconfirmedNotes.delete(caseId);
  });
});

el("refresh-case").addEventListener("click", () =>
  postCaseUpdate(state.current?.inspection_only ? "Updating look-only guidance…" : "Requesting a new assessment…", state.current?.id, "refresh"));

el("change-case-mode").addEventListener("click", async () => {
  const item = state.current;
  if (!item || item.status !== "active" || !item.updated_at || state.request || state.reading || state.reloadNeeded) return;
  const inspection = item.inspection_only !== true;
  if (!inspection && !window.confirm("Allow suggested checks for this case? The notebook can then suggest tests or changes. You decide whether to carry them out.")) return;
  await postCaseUpdate(inspection ? "Switching to look-only mode…" : "Requesting suggested checks…",
    item.id, "inspection-mode", {inspection_only: inspection, expected_updated_at: item.updated_at});
});

el("close-case").addEventListener("click", () =>
  postCaseUpdate("Closing the case…", state.current?.id, "close"));

el("delete-case").addEventListener("click", async () => {
  if (state.request || state.reloadNeeded || !state.current) return;
  if (!window.confirm("Permanently delete this local case and its event history?")) return;
  const id = state.current.id;
  await withBusy("Deleting the case…", async () => {
    await api(`/api/cases/${encodeURIComponent(id)}`, {method:"DELETE"});
    state.cases = state.cases.filter(item => item.id !== id);
    if (state.current?.id === id) clearSelection();
    else renderCaseList();
  }, id);
});

el("export-case").addEventListener("click", async () => {
  const id = state.current?.id;
  if (!id || el("export-case").disabled) return;
  try {
    const response = await api(`/api/cases/${encodeURIComponent(id)}/export`);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `fieldtech-${id}.md`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    requestFailure(error);
    if (state.current) renderCase(state.current);
    syncControls();
    toast("Export failed. Reload cases and try Export again.");
  }
});

loadHealth();
loadCases();
