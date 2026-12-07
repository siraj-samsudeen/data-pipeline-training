// The academy page: lessons in the middle, the world and your checks on the right.
// Every button that changes something shows the command it ran, so you learn the command too.

const $ = (sel, el = document) => el.querySelector(sel);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined) e.append(k.nodeType ? k : String(k));
  return e;
};
// replaceChildren with the empty slots (null) left out
const put = (el, ...kids) => el.replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
const api = async (path, body) => {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  return r.json();
};
const DATE = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
const fmtDate = (iso) => iso ? DATE.format(new Date(iso + "T00:00:00Z")).replace(/ /g, "-") : "—";
const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

const S = { state: null, lesson: null, tab: "world", lastReq: 0, reqs: [], checkLog: [], checkLesson: null, quiz: {}, picks: {}, quizResult: {} };
const cls = (status) => status.replace(/ /g, "-");

// ---------------------------------------------------------------- state and chrome

async function refresh() {
  S.state = await api("/api/state");
  drawTop();
  drawNav();
  if (S.tab === "world") drawWorld();
}

function drawTop() {
  const p = S.state.project, w = S.state.world;
  const proj = $("#project");
  put(proj, 
    h("span", {}, "Your project:"),
    h("span", { class: "path" + (p.ok ? "" : " bad"), title: p.path || "" }, p.path || "not chosen"),
    p.ok ? null : h("span", { class: "bad" }, p.why),
    h("button", { onclick: chooseProject }, "Change"),
  );
  $("#clock").textContent = w.exists ? `Today in the world: ${fmtDate(w.clock)}` : "No world yet";
}

async function chooseProject() {
  const path = prompt("Your project folder (the one where you run Claude Code):", S.state.project.path || "");
  if (path === null) return;
  await api("/api/project", { path });
  await refresh();
  if (S.lesson) openLesson(S.lesson.id, false);
}

function drawNav() {
  const nav = $("#nav");
  const route = location.hash;
  put(nav, 
    h("a", { class: "lesson" + (route === "#/overview" || !route ? " on" : ""), href: "#/overview" },
      h("span", { class: "id" }, "★"), h("span", { class: "t" }, "How this works")),
    ...S.state.phases.flatMap((ph) => [
      h("div", { class: "phase" }, h("a", { href: `#/phase/${ph.id}` }, ph.title)),
      ...ph.lessons.map((l) => h("a", {
        class: "lesson" + (route === `#/lesson/${l.id}` ? " on" : ""), href: `#/lesson/${l.id}`,
        title: `${l.title}${l.automatic ? " (checked automatically)" : " (mentor-checked)"} — ${l.status}`,
      }, h("span", { class: "id" }, l.id.toUpperCase()), h("span", { class: "t" }, l.title),
        h("span", { class: "dot " + cls(l.status) }))),
    ]),
  );
}

// ---------------------------------------------------------------- routes

async function route() {
  const m = location.hash.match(/^#\/(lesson|phase)\/(\w+)/);
  if (m && m[1] === "lesson") return openLesson(m[2]);
  if (m && m[1] === "phase") return openPhase(m[2]);
  return openOverview();
}

async function openOverview() {
  S.lesson = null;
  const r = await api("/api/overview");
  const art = h("article");
  art.innerHTML = r.html;
  put($("#content"), art);
  drawNav(); drawSide();
}

async function openPhase(id) {
  S.lesson = null;
  const r = await api(`/api/phase/${id}`);
  const art = h("article", {}, h("h1", {}, r.title));
  const body = h("div"); body.innerHTML = r.html;
  art.append(body, h("h2", {}, "Lessons"),
    h("ul", {}, r.lessons.map((l) => h("li", {}, h("a", { href: `#/lesson/${l.id}` }, `${l.id.toUpperCase()} ${l.title}`)))));
  put($("#content"), art);
  drawNav(); drawSide();
}

async function openLesson(id, scroll = true) {
  const r = await api(`/api/lesson/${id}`);
  if (r.error) { put($("#content"), h("p", { class: "empty" }, r.error)); return; }
  S.lesson = r;
  const all = S.state.phases.flatMap((p) => p.lessons);
  const i = all.findIndex((l) => l.id === id);
  const prev = all[i - 1], next = all[i + 1];
  const p = r.progress || {};
  const body = h("div"); body.innerHTML = r.html;
  const art = h("article", {},
    h("div", { class: "crumbs" }, h("a", { href: `#/phase/${r.phase}` }, r.phase_title)),
    h("h1", {}, `${id.toUpperCase()} ${r.title}`),
    h("div", { class: "badges" },
      h("span", { class: "badge" + (r.automatic ? " auto" : "") }, r.automatic ? "Checked automatically" : "Mentor-checked"),
      r.has_quiz ? h("span", { class: "badge" + (p.quiz?.passed_at ? " ok" : "") }, p.quiz?.passed_at ? "Quiz passed" : "Quiz first") : null,
      p.passed_at ? h("span", { class: "badge ok" }, `Check passed ${fmtDate(p.passed_at.slice(0, 10))}`) : null,
      p.signed_off_by ? h("span", { class: "badge ok" }, `Signed off by ${p.signed_off_by}`) : null),
    body,
    h("div", { class: "pager" },
      prev ? h("a", { href: `#/lesson/${prev.id}` }, `← ${prev.id.toUpperCase()} ${prev.title}`) : h("span"),
      next ? h("a", { href: `#/lesson/${next.id}` }, `${next.id.toUpperCase()} ${next.title} →`) : h("span")));
  put($("#content"), art);
  if (scroll) $("#content").scrollTop = 0;
  drawNav(); drawSide();
}

// ---------------------------------------------------------------- side panels

function setTab(t) {
  S.tab = t;
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== `panel-${t}`));
  drawSide();
}

function drawSide() {
  ({ world: drawWorld, quiz: drawQuiz, check: drawCheck, requests: drawRequests, notes: drawNotes })[S.tab]();
}

function ranBox(res) {
  if (!res) return null;
  return h("div", { class: "result " + (res.ok ? "ok" : "bad") },
    res.command ? h("div", { class: "cmdline" }, "$ " + res.command) : null,
    res.output ? h("div", { class: "console" }, res.output) : null);
}

async function world(action, args = {}) {
  S.worldResult = { ok: true, command: "", output: "Running…" };
  drawWorld();
  S.worldResult = await api("/api/world", { action, ...args });
  await refresh();
}

function drawWorld() {
  const panel = $("#panel-world");
  const w = S.state?.world;
  if (!w) return;
  if (!w.exists) {
    put(panel, h("p", {}, "There is no world yet. Create it (about two seconds)."),
      h("button", { class: "primary", onclick: () => world("init") }, "Create the world"), ranBox(S.worldResult));
    return;
  }
  const d = w.dials;
  const num = (name, step, min, max, label, hint) => {
    const inp = h("input", { type: "number", step, min, max, value: d[name] });
    return h("div", { class: "row" }, h("label", {}, label), inp,
      h("button", { onclick: () => world("dial", { name, value: inp.value }) }, "Set"),
      hint ? h("span", { class: "hint" }, hint) : null);
  };
  const dateInp = h("input", { type: "date", value: w.clock, min: "2026-02-01", max: "2026-05-01" });
  const outInp = h("input", { placeholder: "S03:2026-02-05", size: 16 });
  const shape = h("select", {}, ["", "new_field", "renamed", "string_numbers"].map((v) =>
    h("option", { value: v, selected: d.shape === v }, v || "as normal")));
  const south = h("input", { placeholder: "http://127.0.0.1:8800/", value: w.south_url || "", size: 26 });
  put(panel, 
    h("h3", {}, "Clock"),
    h("div", { class: "row" }, h("strong", {}, fmtDate(w.clock)),
      h("span", { class: "hint" }, `closed days end on ${fmtDate(addDays(w.clock, -1))}`)),
    h("div", { class: "row" },
      h("button", { onclick: () => world("advance", { days: 1 }) }, "+1 day"),
      h("button", { onclick: () => world("advance", { days: 7 }) }, "+7 days"),
      dateInp, h("button", { onclick: () => world("clock", { date: dateInp.value }) }, "Go to date")),

    h("h3", {}, "Shop POS (the North stores' API)"),
    h("div", { class: "row" },
      h("span", { class: "status" }, h("span", { class: "light" + (w.pos_running ? " on" : "") }),
        w.pos_running ? `running on ${w.pos_url}` : "stopped"),
      w.pos_running ? (w.pos_started_here ? h("button", { onclick: () => world("stop") }, "Stop") : null)
        : h("button", { class: "primary", onclick: () => world("serve") }, "Start")),

    h("h3", {}, "Dials: make the world difficult"),
    num("flaky", "0.05", 0, 1, "flaky", "share of calls that fail (0–1)"),
    num("rate_limit", "1", 0, 1000, "rate limit", "calls per 10 s (0 = none)"),
    num("slow_ms", "50", 0, 5000, "slow (ms)", "delay on every call"),
    num("duplicates", "0.05", 0, 1, "duplicates", "South orders sent twice (0–1)"),
    h("div", { class: "row" }, h("label", {}, "shape"), shape,
      h("button", { onclick: () => world("dial", { name: "shape", value: shape.value }) }, "Set"),
      h("span", { class: "hint" }, "the POS changes what it sends")),
    h("div", { class: "row" }, h("label", {}, "outages"), outInp,
      h("button", { onclick: () => outInp.value && world("outage", { store_day: outInp.value.trim() }) }, "Cut off")),
    d.outages.length ? h("div", { class: "row" }, h("label", {}, ""), d.outages.map((o) =>
      h("button", { title: "Restore", onclick: () => world("outage", { store_day: o, off: true }) }, `${o} ✕`))) : null,
    h("div", { class: "row" }, h("button", { onclick: () => world("reset") }, "All dials calm")),

    h("h3", {}, "South POS (pushes orders to your webhook)"),
    h("div", { class: "row" }, south, h("button", { onclick: () => world("south-url", { url: south.value.trim() }) }, "Set")),
    h("div", { class: "row" }, h("span", { class: "hint" }, `delivered up to ${fmtDate(w.south_delivered_until)}`),
      h("button", { onclick: () => world("south-push") }, "Deliver now")),

    h("h3", {}, "Last command"),
    ranBox(S.worldResult) || h("p", { class: "empty" }, "Buttons here run the same `uv run world …` commands you can type."),
    h("h3", {}, "Start again"),
    h("button", { class: "danger", onclick: () => confirm("Wipe the world and create it again? Your own warehouse is not touched.") && world("init") }, "Recreate the world"),
  );
}

function drawCheck() {
  const panel = $("#panel-check");
  const l = S.lesson;
  if (!l) { put(panel, h("p", { class: "empty" }, "Open a lesson to check it.")); return; }
  const running = S.checkLesson && S.checkRunning;
  const parts = [h("h3", {}, `${l.id.toUpperCase()} ${l.title}`)];
  const locked = l.has_quiz && !(l.progress && l.progress.quiz && l.progress.quiz.passed_at);
  if (l.automatic && locked) {
    parts.push(
      h("p", { class: "callout" }, "Locked until you pass this lesson's quiz. Understand the problem before you build."),
      h("button", { class: "primary", onclick: () => setTab("quiz") }, "Take the quiz"));
  } else if (l.automatic) {
    parts.push(
      h("p", { class: "hint" }, "The checker runs your pipeline against its own private copy of the world, then compares with what really happened. Your own world and warehouse are not touched."),
      h("div", { class: "row" },
        h("button", { class: "primary", disabled: running || !S.state.project.ok, onclick: () => runCheck(l.id) },
          running ? `Checking ${S.checkLesson.toUpperCase()}…` : `Check ${l.id.toUpperCase()}`),
        running ? h("button", { onclick: () => api("/api/check/stop", {}) }, "Stop") : null),
      S.state.project.ok ? null : h("p", { class: "callout" }, S.state.project.why),
      h("div", { class: "hint" }, "Same thing from a terminal:"),
      h("div", { class: "cmdline" }, l.check_command));
    if (S.checkLog.length) {
      const c = h("div", { class: "console", id: "checklog" });
      for (const line of S.checkLog) {
        const cls = line.startsWith("$") ? "cmd" : / PASS$/.test(line) ? "pass" : / (NOT YET|CHECKER ERROR.*)$/.test(line) ? "fail"
          : line.trim().startsWith("✔") ? "tick" : line.trim().startsWith("✘") ? "cross" : "";
        c.append(h("span", { class: cls }, line), "\n");
      }
      parts.push(h("h3", {}, `Output${S.checkLesson && S.checkLesson !== l.id ? ` (${S.checkLesson.toUpperCase()})` : ""}`), c);
    }
  } else {
    parts.push(h("p", {}, "This lesson has no automatic check. The “Done when” line says what to show your mentor."));
  }
  const p = l.progress || {};
  parts.push(h("h3", {}, "Mentor sign-off"));
  if (p.signed_off_by) {
    parts.push(h("div", { class: "done-box" }, `Signed off by ${p.signed_off_by} on ${fmtDate(p.signed_off_at.slice(0, 10))}. Commit progress.json.`));
  } else {
    const who = h("input", { placeholder: "Mentor's name", size: 18 });
    parts.push(
      h("p", { class: "hint" }, "For your mentor, after you have explained the lesson back without AI."),
      h("div", { class: "row" }, who, h("button", {
        disabled: !S.state.project.ok || (l.automatic && !p.passed_at),
        onclick: async () => {
          const r = await api("/api/signoff", { lesson: l.id, by: who.value });
          if (r.error) return alert(r.error);
          await refresh(); openLesson(l.id, false);
        },
      }, "Sign off")),
      l.automatic && !p.passed_at ? h("p", { class: "hint" }, "Sign-off opens once the check has passed.") : null);
  }
  put(panel, ...parts);
  const log = $("#checklog"); if (log) log.scrollTop = log.scrollHeight;
}

function runCheck(id) {
  S.checkLog = []; S.checkLesson = id; S.checkRunning = true; drawCheck();
  const es = new EventSource(`/api/check/${id}`);
  es.addEventListener("line", (e) => { S.checkLog.push(JSON.parse(e.data)); if (S.tab === "check") drawCheck(); });
  es.addEventListener("done", async () => {
    es.close(); S.checkRunning = false;
    await refresh();
    if (S.lesson) await openLesson(S.lesson.id, false);
    if (S.tab === "check") drawCheck();
  });
  es.onerror = () => { es.close(); S.checkRunning = false; drawCheck(); };
}

async function pollRequests() {
  try {
    const r = await api(`/api/requests?after=${S.lastReq}`);
    if (r.requests.length) {
      S.lastReq = r.requests[r.requests.length - 1].at;
      S.reqs = S.reqs.concat(r.requests).slice(-200);
      if (S.tab === "requests") drawRequests();
    }
  } catch (e) { /* the academy restarted; try again next time */ }
}

function drawRequests() {
  const panel = $("#panel-requests");
  const rows = S.reqs.slice().reverse().map((r) => {
    const t = new Date(r.at * 1000).toLocaleTimeString("en-GB");
    const q = Object.entries(r.query).map(([k, v]) => `${k}=${v}`).join("&");
    return h("div", { class: "req" }, h("span", {}, t), h("span", { class: "s" + String(r.status)[0] }, r.status),
      h("span", {}, r.path + (q ? "?" + q : "")));
  });
  put(panel, 
    h("p", { class: "hint" }, "Every call anyone makes to the Shop POS, newest first. From a terminal: ",
      h("code", {}, "tail -f .world/requests.log")),
    rows.length ? h("div", {}, rows) : h("p", { class: "empty" }, "No calls yet."));
}

function drawNotes() {
  const panel = $("#panel-notes");
  const l = S.lesson;
  if (!l) { put(panel, h("p", { class: "empty" }, "Open a lesson to see its questions.")); return; }
  if (!l.questions.length) { put(panel, h("p", { class: "empty" }, "This lesson has no explain-back questions.")); return; }
  const saved = (l.progress && l.progress.notes) || [];
  const boxes = l.questions.map((q, i) => h("textarea", { "aria-label": q }, saved[i] || ""));
  const msg = h("span", { class: "hint" });
  put(panel, h("div", { class: "notes" },
    h("p", { class: "callout" }, "Close Claude Code and answer in your own words. Your mentor will ask you these out loud; your notes are only to prepare."),
    ...l.questions.flatMap((q, i) => [h("label", {}, `${i + 1}. ${q}`), boxes[i]]),
    h("div", { class: "row" }, h("button", {
      class: "primary", disabled: !S.state.project.ok, onclick: async () => {
        const r = await api("/api/notes", { lesson: l.id, notes: boxes.map((b) => b.value) });
        msg.textContent = r.error || "Saved in progress.json.";
      },
    }, "Save notes"), msg)));
}

// ---------------------------------------------------------------- quiz

async function drawQuiz() {
  const panel = $("#panel-quiz");
  const l = S.lesson;
  if (!l) { put(panel, h("p", { class: "empty" }, "Open a lesson to take its quiz.")); return; }
  if (!l.has_quiz) { put(panel, h("p", { class: "empty" }, "This lesson has no quiz yet.")); return; }
  if (!S.quiz[l.id]) {
    put(panel, h("p", { class: "empty" }, "Loading…"));
    S.quiz[l.id] = await api(`/api/quiz/${l.id}`);
    if (S.lesson !== l || S.tab !== "quiz") return;
  }
  const q = S.quiz[l.id], res = S.quizResult[l.id];
  const picks = (S.picks[l.id] = S.picks[l.id] || {});
  const parts = [h("h3", {}, `${l.id.toUpperCase()} quiz`)];
  if (q.passed) {
    parts.push(h("div", { class: "done-box" }, `Passed${q.attempts ? ` on attempt ${q.attempts}` : ""}. The check is open: go on to step 2 of the lesson. Commit progress.json.`),
      h("h3", {}, "Why each answer is right"),
      ...q.explanations.map((e) => h("div", { class: "explain" }, h("strong", {}, `${e.question}. `, ...mdInline(e.text)), h("p", {}, ...mdInline(e.explain)))));
    put(panel, ...parts);
    return;
  }
  parts.push(h("p", { class: "callout" },
    "Close Claude Code. These questions are about the problem, not the code. Get all five right to open the check. " +
    "You will see which ones are wrong and where to look again, never the answer."));
  if (res && !res.passed) {
    parts.push(h("div", { class: "result bad" }, h("div", { class: "console" },
      `${res.score} of ${res.out_of} right (attempt ${res.attempt}).\n` +
      res.wrong.map((w) => `✘ question ${w.question}: look again at: ${w.revisit}`).join("\n"))));
  }
  for (const qu of q.questions) {
    const wrong = res && res.wrong.some((w) => w.question === qu.id);
    parts.push(h("fieldset", { class: "q" + (wrong ? " wrong" : "") },
      h("legend", {}, `${qu.id}. `, ...mdInline(qu.text)),
      ...qu.options.map((o) => h("label", { class: "opt" },
        h("input", { type: "radio", name: `q${qu.id}`, checked: picks[qu.id] === o.id, onchange: () => { picks[qu.id] = o.id; } }),
        h("span", {}, ...mdInline(o.text))))));
  }
  const msg = h("span", { class: "hint" });
  parts.push(h("div", { class: "row" }, h("button", {
    class: "primary", disabled: !S.state.project.ok, onclick: async () => {
      const r = await api(`/api/quiz/${l.id}`, { answers: picks });
      if (r.error) { msg.textContent = r.error; return; }
      S.quizResult[l.id] = r;
      S.picks[l.id] = {};
      S.quiz[l.id] = null;           // a fresh order of options for the next attempt
      await refresh(); await openLesson(l.id, false);
      $("#panel-quiz").scrollTop = 0;
    },
  }, "Submit answers"), msg),
  S.state.project.ok ? null : h("p", { class: "callout" }, S.state.project.why),
  h("div", { class: "hint" }, "Same quiz from a terminal:"), h("div", { class: "cmdline" }, l.quiz_command));
  put(panel, ...parts);
}

// `code` in quiz text, rendered safely
function mdInline(text) {
  return text.split(/(`[^`]+`)/).map((t) => t.startsWith("`") && t.endsWith("`") ? h("code", {}, t.slice(1, -1)) : t);
}

// ---------------------------------------------------------------- start

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
window.addEventListener("hashchange", route);
(async () => {
  await refresh();
  await route();
  setInterval(pollRequests, 1500);
  setInterval(async () => { const st = await api("/api/state"); S.state = st; drawTop(); if (S.tab === "world" && !document.activeElement?.matches("input,select")) drawWorld(); }, 5000);
})();
