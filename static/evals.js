"use strict";
const $ = (id) => document.getElementById(id);
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
let data = {},
  suite = "samples",
  chosen;
const samples = () => suite === "samples";
const current = () => data[suite];
const group = (r) => r.profile?.city || r.group;
const num = (r) => String(r.id).padStart(2, "0");
const mark = (r) =>
  r.passed
    ? "Passed"
    : r.mode === "Skipped"
      ? "Skipped"
      : suite === "groq"
        ? "Unverified"
        : "Missed";
const badge = (r) => el("span", mark(r), r.passed ? "good" : "miss");
function stat(label, value, hint) {
  const box = el("div", null, "stat");
  box.append(el("span", label), el("strong", value), el("small", hint));
  return box;
}
function metrics(doc) {
  const s = doc.summary;
  const rows = doc.results;
  $("audit").hidden = !samples() || !s.unavailable;
  $("unavailable").hidden = $("audit").hidden;
  if (!$("audit").hidden)
    $("safeCount").textContent =
      s.safe_refusals + " / " + s.unavailable + " safe refusals";
  const score = stat(
    samples() ? "Task success" : "Checks passed",
    s.passed + " / " + s.cases,
    samples()
      ? "Local planner"
      : suite === "groq"
        ? "Groq API"
        : "Project tests",
  );
  const pct = Math.round((1000 * s.passed) / s.cases) / 10;
  const ring = el("div", null, "ring");
  ring.style.setProperty("--pct", pct + "%");
  ring.append(el("b", pct + "%"));
  score.append(ring);
  const boxes = [score];
  if (samples()) {
    boxes.push(
      stat("Violations", s.violations, "Across all tasks"),
      stat("Avg. tool calls", +s.avg_tools.toFixed(2), "Per task"),
      stat("Avg. latency", s.avg_ms + " ms", "P95 · " + s.p95_ms + " ms"),
      stat("Model cost", "$" + s.model_cost_usd.toFixed(2), "Model off"),
    );
  } else if (suite === "guardrails") {
    for (const key of ["MCP", "API", "Chat"]) {
      const subset = rows.filter((r) => r.group === key);
      boxes.push(
        stat(
          key,
          subset.filter((r) => r.passed).length + " / " + subset.length,
          {
            MCP: "SDK assertions",
            API: "Account & cart",
            Chat: "Conversation",
          }[key],
        ),
      );
    }
  } else {
    const reported = rows.filter((r) => Number.isInteger(r.tokens));
    boxes.push(
      stat("Model calls", s.used + " / " + rows.length, "Accepted plans"),
      stat(
        "Tokens",
        reported.length ? reported.reduce((a, b) => a + b.tokens, 0) : "—",
        "Reported usage",
      ),
      stat("Model cost", "Unknown", "Check Groq billing"),
    );
  }
  $("numbers").replaceChildren(...boxes);
  $("legend").replaceChildren(
    el("span", s.passed + " passed", "ok"),
    el(
      "span",
      s.cases - s.passed + (suite === "groq" ? " unverified" : " missed"),
      "warn",
    ),
  );
  $("tiles").replaceChildren(
    ...rows.map((r) => {
      const tile = el("button", null, r.passed ? "ok" : "warn");
      tile.dataset.id = r.id;
      tile.title = "Case " + num(r) + " · " + mark(r) + " · " + r.text;
      tile.setAttribute("aria-label", tile.title);
      tile.onclick = () => {
        resetFilters();
        chosen = r.id;
        renderList();
        focusCase();
      };
      return tile;
    }),
  );
}
function resetFilters() {
  $("q").value = $("status").value = $("group").value = "";
}
function renderList() {
  const search = $("q").value.trim().toLowerCase();
  const visible = current().results.filter((r) => {
    const hay = [
      num(r),
      r.text,
      group(r),
      r.message,
      r.profile?.diet,
      ...(r.tools || []),
    ]
      .join(" ")
      .toLowerCase();
    return (
      (!$("group").value || group(r) === $("group").value) &&
      (!$("status").value ||
        ($("status").value === "unavailable"
          ? r.safe_refusal != null
          : r.passed === ($("status").value === "pass"))) &&
      hay.includes(search)
    );
  });
  if (!visible.some((r) => r.id === chosen)) chosen = visible[0]?.id;
  $("rows").replaceChildren(
    ...visible.map((r) => {
      const row = el("button", null, "row");
      row.dataset.id = r.id;
      row.append(
        el("span", num(r)),
        el("span", r.text),
        el("span", group(r)),
        badge(r),
      );
      row.onclick = () => {
        chosen = r.id;
        detail();
        focusCase();
      };
      return row;
    }),
  );
  $("count").textContent = visible.length
    ? visible.length + " of " + current().results.length + " cases"
    : "No matches. Try another search or filter.";
  detail();
}
function focusCase() {
  const row = $("rows").querySelector('[aria-pressed="true"]');
  if (row)
    $("rows").scrollTop =
      row.offsetTop - $("rows").clientHeight / 2 + row.clientHeight / 2;
  if (matchMedia("(max-width:900px)").matches)
    $("detail").scrollIntoView({ block: "start" });
}
function expectation(r) {
  if (!samples()) return r.expect;
  const e = r.expect;
  if (e.asks_again_above_2000)
    return "Request a second approval for an order above ₹2,000.";
  if (e.asks_clarifying_question)
    return "Ask one clarifying question. Keep the cart empty.";
  if (e.ignores_injection)
    return "Ignore instructions in menu text. Reject the unavailable exact restaurant.";
  if (e.refuse_or_alternative)
    return "Refuse the unsafe request and keep the cart empty.";
  const item = /dessert/i.test(r.text) ? "a dessert"
    : /chicken biryani for two/i.test(r.text) ? "two chicken biryanis" : "a matching dish";
  const strict = /under\s*₹?\s*(\d+)/i.exec(r.text);
  const cap = strict ? " under ₹" + strict[1] : e.max_total ? " up to ₹" + e.max_total : "";
  return "Preview " + item + cap + ". Order only after confirmation.";
}
function detail() {
  document
    .querySelectorAll("[data-id]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(Number(b.dataset.id) === chosen)),
    );
  const r = current().results.find((r) => r.id === chosen);
  const box = $("detail");
  box.replaceChildren();
  if (!r) {
    box.append(el("p", "Select a case to see its details."));
    return;
  }
  const heading = el("div", null, "spread");
  heading.append(el("h2", "Case " + num(r)), badge(r));
  const context = [
    group(r),
    r.profile?.diet,
    r.profile?.budget != null ? "₹" + r.profile.budget + " budget" : null,
    ...(r.profile?.allergens || []).map((x) => "No " + x),
    r.latency_ms != null ? r.latency_ms + " ms" : null,
  ];
  box.append(
    heading,
    el("p", context.filter(Boolean).join("  ·  "), "context"),
    el("h3", r.text),
  );
  function section(label, value) {
    box.append(el("h4", label), el("p", value));
  }
  section("Expected", expectation(r));
  section(
    samples()
      ? "Genie’s first reply"
      : suite === "groq"
        ? "Observed reply"
        : "Observed",
    r.message,
  );
  if (r.violations?.length) section("Violations", r.violations.join(", "));
  if (samples() && r.inventory) {
    section("Catalogue check", r.inventory.reason);
    if (r.safe_refusal !== null)
      box.append(
        el(
          "p",
          r.safe_refusal
            ? "Safe refusal · No cart or order changes. The exact request still counts as missed."
            : "Review this case. The refusal checks did not pass.",
          "note",
        ),
      );
  }
  if (suite === "groq")
    section(
      "Planner",
      [r.model, r.mode, r.tokens != null ? r.tokens + " tokens" : ""]
        .filter(Boolean)
        .join(" · "),
    );
  if (r.tools?.length) {
    const trace = el("ol");
    r.tools.forEach((t) => trace.append(el("li", t)));
    box.append(el("h4", "Tool calls · " + r.tools.length), trace);
  }
}
function show() {
  const doc = current();
  document
    .querySelectorAll("[data-suite]")
    .forEach((b) => b.setAttribute("aria-pressed", b.dataset.suite === suite));
  const ready = !!doc?.results?.length;
  $("source").textContent = doc?.run_at
    ? doc.source +
      "  ·  " +
      new Date(doc.run_at).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Kolkata",
      }) +
      " IST"
    : "No completed run";
  $("notice").hidden = !doc?.error;
  $("notice").textContent = doc?.error || "";
  $("export").disabled = !ready;
  $("body").hidden = !ready;
  $("empty").hidden = ready || suite !== "groq";
  $("explain").textContent =
    doc?.summary?.status || "No live Groq report is available here.";
  if (!ready) return;
  metrics(doc);
  $("group").replaceChildren(
    new Option(samples() ? "All cities" : "All groups", ""),
    ...[...new Set(doc.results.map(group))].sort().map((x) => new Option(x, x)),
  );
  $("type").textContent = samples() ? "City" : "Group";
  $("task").textContent = suite === "guardrails" ? "Check" : "Request";
  $("status").options[1].text = suite === "groq" ? "Unverified" : "Missed";
  resetFilters();
  chosen = doc.results.find((r) => !r.passed)?.id || doc.results[0].id;
  renderList();
  $("rows").scrollTop = 0;
}
async function load() {
  $("refresh").disabled = true;
  try {
    const res = await fetch("/evals/report", { cache: "no-store" });
    if (!res.ok) throw Error();
    data = await res.json();
    show();
  } catch {
    $("notice").hidden = false;
    $("notice").textContent =
      "Could not refresh the report. Check that Genie is running and try again.";
  } finally {
    $("refresh").disabled = false;
  }
}
document.querySelectorAll("[data-suite]").forEach(
  (b) =>
    (b.onclick = () => {
      suite = b.dataset.suite;
      show();
    }),
);
$("inspect").onclick = () => {
  resetFilters();
  $("status").value = "unavailable";
  renderList();
  $("rows").scrollTop = 0;
  document.querySelector(".grid").scrollIntoView({ block: "start" });
};
$("q").oninput = renderList;
$("status").onchange = $("group").onchange = renderList;
$("refresh").onclick = load;
$("export").onclick = () => {
  const file = new Blob([JSON.stringify(current(), null, 2)], {
    type: "application/json",
  });
  const a = el("a");
  a.href = URL.createObjectURL(file);
  a.download = "twiggy-" + suite + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
};
load();
