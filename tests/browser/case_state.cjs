const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const staticDir = path.resolve(__dirname, "../../src/fieldtech/api/static");
const elements = new Map();

function createElement(id) {
  const classes = new Set();
  return {
    value: "",
    checked: false,
    listeners: {},
    classList: {
      add: name => classes.add(name),
      remove: name => classes.delete(name),
      contains: name => classes.has(name),
      toggle(name, enabled) {
        if (enabled) classes.add(name);
        else classes.delete(name);
      },
    },
    addEventListener(name, handler) { this.listeners[name] = handler; },
    setAttribute() {},
    querySelectorAll: () => [],
    get innerHTML() { return this.markup || ""; },
    set innerHTML(markup) {
      this.markup = markup;
      if (id !== "next-action-card") return;
      // Replacing this card removes the old form and installs fresh controls.
      for (const control of ["test-result-form", "test-result", "test-outcome", "test-confirmed"]) {
        elements.delete(control);
      }
      for (const match of markup.matchAll(/id="(test-[^"]+)"/g)) {
        elements.set(match[1], createElement(match[1]));
      }
    },
  };
}

const template = fs.readFileSync(path.join(staticDir, "index.html"), "utf8");
for (const match of template.matchAll(/id="([^"]+)"/g)) {
  elements.set(match[1], createElement(match[1]));
}
const get = id => elements.get(id);
const markup = id => get(id).innerHTML;

const proposedTest = {
  id: "test-power",
  title: "Original action",
  rationale: "Check the power supply.",
  instructions: ["Original instruction"],
  expected_results: [],
  prerequisites: ["<Prerequisite>"],
  rollback: "<Rollback>",
  risk: "caution",
  requires_confirmation: true,
};
const assessment = {
  summary: "Accepted summary",
  disposition: "active",
  technician_message: "Current message",
  next_test: proposedTest,
  clarifying_questions: ["Which <port>?"],
  hypotheses: [{status: "active", confidence: "low", label: "First hypothesis"}],
  citations: [{title: "Original card", source_title: "Public source"}],
  uncertainties: [],
};

function makeCase(id, title) {
  return {
    id, title, complaint: "Power issue", updated_at: "2026-01-01", device: {},
    observations: [], completed_tests: [], status: "active",
    assessment_status: "accepted", assessment: {...assessment},
  };
}
const first = makeCase("a", "First case");
const second = makeCase("b", "Second case");
const httpResponse = body => ({ok: true, status: 200, json: async () => structuredClone(body)});
let outstandingPost;
let postCount = 0;
let grantConfirmed = false;

async function fetchCase(path, options = {}) {
  if (options.method === "POST") {
    postCount++;
    return new Promise((resolve, reject) => {
      outstandingPost = {resolve, reject, path, body: options.body && JSON.parse(options.body)};
    });
  }
  if (path === "/api/health") return httpResponse({reasoning_mode: "demo_fixture"});
  if (path === "/api/cases") return httpResponse([first, second]);
  if (path === "/api/cases/a") return httpResponse(first);
  if (path === "/api/cases/b") return httpResponse(second);
  throw new Error("Unexpected request " + path);
}

const browser = vm.createContext({
  document: {querySelector: () => ({content: "test"}), querySelectorAll: () => [], getElementById: get},
  window: {setTimeout() {}, confirm: () => grantConfirmed},
  fetch: fetchCase,
  URL,
});
vm.runInContext(fs.readFileSync(path.join(staticDir, "app.js"), "utf8"), browser);

function expectBeforeInstruction(text, instruction) {
  const card = markup("next-action-card");
  const offset = card.indexOf(text);
  assert(offset >= 0, "Missing " + text);
  assert(offset < card.indexOf(instruction), text + " must precede the action");
}

async function lostTestResponse() {
  await browser.loadCases("a");
  assert.match(markup("assessment-card"), /Which &lt;port&gt;\?/);
  for (const text of ["&lt;Prerequisite&gt;", "&lt;Rollback&gt;", "Confirmation required"]) {
    expectBeforeInstruction(text, "Original instruction");
  }
  get("test-result").value = "Only the fan stopped";
  get("test-outcome").value = "fail";
  get("test-confirmed").checked = true;
  const submission = browser.completeCurrentTest("a", proposedTest);
  assert(!markup("next-action-card").includes("Original instruction"));
  assert(!markup("assessment-card").includes("Which"));
  assert(!markup("hypotheses").includes("First hypothesis"));
  assert(!markup("citations").includes("Original card"));
  await browser.completeCurrentTest("a", proposedTest);
  assert.equal(postCount, 1);

  outstandingPost.reject(new Error("Lost response"));
  await submission;
  assert.match(get("request-error").textContent, /check the saved case history/);
  assert.equal(get("test-draft-text").textContent, "Only the fan stopped");
  await browser.completeCurrentTest("a", proposedTest);
  assert.equal(postCount, 1);
  await browser.loadCases();
  assert.equal(get("test-result").value, "Only the fan stopped");
  assert(!get("test-confirmed").checked);
}

const submitNote = () => get("observation-form").listeners.submit({preventDefault() {}});

async function switchWhileSaving() {
  get("observation-text").value = "First case only";
  const submission = submitNote();
  await browser.loadCases("b");
  assert.equal(get("view-title").textContent, "Second case");
  assert.equal(get("observation-text").value, "");
  assert(markup("next-action-card").includes("Original instruction"));
  assert(!get("export-case").disabled);
  first.assessment_status = "failed";
  first.last_error = "Guardrail rejected synthetic output";
  outstandingPost.resolve(httpResponse(first));
  await submission;
  assert.equal(get("view-title").textContent, "Second case");

  await browser.loadCases("a");
  assert(!markup("next-action-card").includes("Original instruction"));
  assert(!markup("assessment-card").includes("Which"));
  assert.equal(get("observation-text").value, "");
}

async function noteSavedWithoutAcknowledgement() {
  const text = "No power light.";
  const oldNote = {id: "obs-old", source: "technician", text};
  first.observations = [oldNote];
  await browser.loadCases();
  get("observation-text").value = text;
  const submission = submitNote();
  outstandingPost.reject(new Error("Connection interrupted"));
  await submission;
  await browser.loadCases();
  assert.equal(get("observation-text").value, text, "An older identical note is insufficient");
  first.observations.push({...oldNote, id: "obs-new"});
  await browser.loadCases();
  assert.equal(get("observation-text").value, "", "The newly saved note should not be resubmitted");
}

async function reopenedCases() {
  first.last_error = null;
  first.assessment_status = "pending";
  await browser.loadCases();
  assert(!markup("assessment-card").includes("Accepted summary"));
  assert(!markup("next-action-card").includes("Original action"));

  first.assessment_status = "accepted";
  first.status = "closed";
  await browser.loadCases();
  assert(markup("assessment-card").includes("Accepted summary"));
  assert(!markup("assessment-card").includes("Which"));
  assert(markup("hypotheses").includes("First hypothesis"));
  assert(markup("citations").includes("Original card"));
  assert(!markup("next-action-card").includes("Original instruction"));

  first.status = "active";
  first.assessment = {
    ...assessment, next_test: null,
    intervention: {
      title: "Update", rationale: "Why", prerequisites: ["<Before>"], rollback: "<Recover>",
      steps: ["Apply update"], verification: ["Check"], risk: "caution", requires_confirmation: true,
    },
  };
  await browser.loadCases();
  for (const text of ["&lt;Before&gt;", "&lt;Recover&gt;", "Technician confirmation required"]) {
    expectBeforeInstruction(text, "Apply update");
  }
}

async function run() {
  // Let the application's initial list and health requests finish.
  await new Promise(resolve => setImmediate(resolve));
  await lostTestResponse();
  await switchWhileSaving();
  await noteSavedWithoutAcknowledgement();
  await reopenedCases();
  await inspectionOnlyCase();
}

async function inspectionOnlyCase() {
  const checkbox = get("case-inspection-only");
  const intake = get("new-case-form");
  const question = "Which <label> is visible?";
  const guidance = {
    summary: "Look-only guidance.", technician_message: "Write what you can see.",
    clarifying_questions: [question], disposition: "needs_information",
  };
  const checkboxTag = template.match(/<input[^>]+id="case-inspection-only"[^>]*>/)[0];
  assert(!/\bchecked\b/.test(checkboxTag));
  assert(template.includes("Look only. Keep settings and hardware as they are."));
  assert(template.includes("Possible causes"));
  intake.reset = () => { checkbox.checked = false; };
  checkbox.checked = true;
  get("case-complaint").value = "The printer is waiting.";
  const create = intake.listeners.submit({preventDefault() {}, currentTarget: intake});
  assert.equal(outstandingPost.path, "/api/cases");
  assert.equal(outstandingPost.body.inspection_only, true);
  first.inspection_only = true;
  first.assessment_status = "inspection";
  first.assessment = guidance;
  outstandingPost.resolve(httpResponse(first));
  await create;
  assert.equal(get("case-mode").textContent, "Look-only mode");
  assert.equal(get("record-observation").textContent, "Save observation");
  assert(checkbox.checked === false);
  assert(markup("assessment-card").includes("Notebook observation guidance"));
  assert(markup("assessment-card").includes("Which &lt;label&gt; is visible?"));
  assert(get("next-action-card").classList.contains("hidden"));

  const changeMode = get("change-case-mode").listeners.click;
  const beforeCancel = postCount;
  await changeMode();
  assert.equal(postCount, beforeCancel);
  assert.equal(get("case-mode").textContent, "Look-only mode");
  grantConfirmed = true;
  const grant = changeMode();
  assert.equal(outstandingPost.path, "/api/cases/a/inspection-mode");
  assert.deepEqual(outstandingPost.body, {inspection_only: false, expected_updated_at: first.updated_at});
  assert(!markup("assessment-card").includes("&lt;label&gt;"));
  first.inspection_only = false;
  first.assessment_status = "accepted";
  first.assessment = assessment;
  outstandingPost.resolve(httpResponse(first));
  await grant;
  assert.equal(get("case-mode").textContent, "Suggested checks enabled");
  assert(markup("next-action-card").includes("Original instruction"));

  const restrict = changeMode();
  assert.equal(outstandingPost.body.inspection_only, true);
  assert(!markup("next-action-card").includes("Original instruction"));
  first.inspection_only = true;
  // Even an inconsistent or stale model assessment must not override look-only mode.
  outstandingPost.resolve(httpResponse(first));
  await restrict;
  assert(!markup("assessment-card").includes("Accepted summary"));
  assert(!markup("next-action-card").includes("Original instruction"));
  first.assessment_status = "inspection";
  first.assessment = guidance;
  first.status = "closed";
  await browser.loadCases();
  assert(markup("assessment-card").includes("Final look-only summary"));
  assert(!markup("assessment-card").includes("&lt;label&gt;"));
  assert(get("change-case-mode").classList.contains("hidden"));
  const beforeClosed = postCount;
  await changeMode();
  assert.equal(postCount, beforeClosed);
}
run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
