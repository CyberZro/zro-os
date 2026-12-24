// CyberZro Command Center. Plain JavaScript, no outside code, no inline styles or scripts.
// All text from the assistant, feeds and files is added as text, never as HTML.

const main = document.getElementById("main");
const dialog = document.getElementById("dialog");
const PAGES = [["home", "Home"], ["zro", "Zro"], ["approvals", "Approvals"], ["cases", "Cases"], ["tools", "Security tools"],
  ["brief", "Daily report"], ["apps", "Apps"], ["backups", "Backups"], ["settings", "Settings"]];
const FIXES = { "zro setup": "setup", "claude auth login": "setup", "zro vpn on": "vpn-on", "zro vpn import FILE": "vpn-import",
  "zro backup setup": "backup-setup", "zro backup run": "backup-run", "zro keys export FILE": "keys-export",
  "zro local start": "local-start", "zro local pull": "local-pull" };
const chat = { id: "", resume: "", job: "", case: "", local: false, items: [], draft: "" };
let page = "", drawn = 0, waiting = [];

// --- helpers -------------------------------------------------------------------------------------

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false && c !== ""));
  return node;
}

async function api(name, body) {
  let reply;
  try {
    reply = await fetch("/api/" + name, body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json", "X-Zro": "1" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("Command Center is not answering. It may be restarting.");
  }
  if (reply.status === 401) { location.reload(); throw new Error("Signed out."); }
  const data = await reply.json();
  if (!reply.ok) throw new Error(data.error || "That did not work.");
  return data;
}

let toastTimer;
function say(text, bad = false) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.className = bad ? "on bad" : "on";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ""; }, bad ? 9000 : 4000);
}

function button(label, action, kind = "") {
  const node = el("button", { type: "button", class: kind, onclick: async () => {
    node.disabled = true;
    try { await action(); } catch (error) { say(error.message, true); } finally { node.disabled = false; }
  } }, label);
  return node;
}

const terminal = async (action, extra = {}) => { await api("terminal", { action, ...extra }); say("Opened in a terminal window."); };
const heading = (text, about, ...actions) =>
  el("div", { class: "title" }, el("div", {}, el("h1", {}, text), about && el("p", {}, about)), actions.length > 0 && el("div", { class: "actions" }, actions));
const state = (kind, text) => el("span", { class: "state " + kind }, text);
const row = (name, about, actions, badge) =>
  el("li", { class: "row" }, el("div", {}, el("div", { class: "name" }, el("h3", {}, name), badge), about && el("p", {}, about)), actions && el("div", { class: "actions" }, actions));
const rows = (items, empty) => items.length ? el("ul", { class: "rows" }, items) : el("p", { class: "empty" }, empty);
const money = n => n.toLocaleString("en-US", { style: "currency", currency: "USD" });
const when = text => text ? new Date(text).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }) : "";
const day = text => text ? new Date(text).toLocaleDateString("en-US", { dateStyle: "medium" }) : "";
// Some feeds give a date without a time. Showing midnight UTC in local time would name the wrong day.
const newsDate = text => /T00:00:00/.test(text) ? new Date(text).toLocaleDateString("en-US", { dateStyle: "medium", timeZone: "UTC" }) : when(text);
const field = (label, input, hint) => el("label", { class: "field" }, label, input, hint && el("small", {}, hint));
const check = (label, on, change) => el("label", { class: "check" }, el("input", { type: "checkbox", checked: on, onchange: e => change(e.target.checked, e.target) }), label);

function link(url, text) {
  // Feeds and the assistant supply addresses, so only ordinary web links are clickable.
  return /^https?:\/\//i.test(url) ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text) : el("span", {}, text);
}

function ask(title, about, fields, label, action, kind = "main") {
  return new Promise(done => {
    const problem = el("p", { class: "problem", hidden: true });
    const send = el("button", { type: "submit", class: kind }, label);
    const form = el("form", { onsubmit: async event => {
      event.preventDefault();
      send.disabled = true;
      try {
        await action(Object.fromEntries(new FormData(form)));
        dialog.close();
      } catch (error) { problem.hidden = false; problem.textContent = error.message; } finally { send.disabled = false; }
    } }, el("h2", {}, title), about && el("p", {}, about), fields, problem,
      el("div", { class: "actions" }, send, el("button", { type: "button", class: "plain", onclick: () => dialog.close() }, "Cancel")));
    dialog.replaceChildren(form);
    dialog.onclose = () => done();
    dialog.showModal();
  });
}

// --- markdown, small and safe --------------------------------------------------------------------

function inline(text) {
  const parts = [], pattern = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;
  let last = 0;
  for (const found of text.matchAll(pattern)) {
    parts.push(text.slice(last, found.index));
    parts.push(found[1] ? el("code", {}, found[1]) : found[2] ? el("strong", {}, found[2]) : link(found[4], found[3]));
    last = found.index + found[0].length;
  }
  return [...parts, text.slice(last)];
}

function markdown(text) {
  const out = [];
  let list = null, kind = "", paragraph = [];
  const flush = () => { if (paragraph.length) out.push(el("p", {}, inline(paragraph.join(" ")))); paragraph = []; };
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trim().startsWith("```")) {
      flush(); list = null;
      const code = [];
      while (++i < lines.length && !lines[i].trim().startsWith("```")) code.push(lines[i]);
      out.push(el("pre", { tabindex: "0" }, el("code", {}, code.join("\n"))));
      continue;
    }
    const item = line.match(/^\s*(?:([-*])|\d+[.)])\s+(.*)/), head = line.match(/^#{1,6}\s+(.*)/);
    if (item) {
      flush();
      const wanted = item[1] ? "ul" : "ol";
      if (!list || kind !== wanted) { list = el(wanted); kind = wanted; out.push(list); }
      list.append(el("li", {}, inline(item[2])));
    } else if (head) { flush(); list = null; out.push(el("h3", {}, inline(head[1]))); }
    else if (!line.trim()) { flush(); list = null; }
    else { list = null; paragraph.push(line.trim()); }
  }
  flush();
  return out;
}

// --- pages ---------------------------------------------------------------------------------------

function fixButton(fix) {
  if (!fix) return null;
  return FIXES[fix] ? button("Fix this", () => terminal(FIXES[fix])) :
    button("Copy command", async () => { await navigator.clipboard.writeText(fix); say("Copied: " + fix); });
}

async function home() {
  const s = await api("status");
  const todo = s.checks.filter(c => c.state !== "ok"), good = s.checks.filter(c => c.state === "ok"), b = s.budget;
  const line = c => row(c.name, [c.detail, c.advice && " " + c.advice], fixButton(c.fix),
    state(c.state, c.state === "attention" ? "Needs attention" : c.state === "ok" ? "Good" : "Not known"));
  const box = el("textarea", { rows: 1, "aria-label": "Ask Zro", placeholder: "Ask Zro to do something" });
  const go = () => { if (box.value.trim()) { const text = box.value; location.hash = "zro"; startChat(text); } };
  box.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } });
  const active = s.cases.filter(c => c.status === "active");
  return [
    heading("Home"),
    el("section", {}, el("div", { class: "ask" }, box, el("button", { type: "button", class: "main", onclick: go }, "Ask"))),
    s.approvals > 0 && el("section", {}, el("h2", {}, "Waiting for you"), rows([row(`${s.approvals} ${s.approvals === 1 ? "request needs" : "requests need"} a decision`,
      "Zro is paused until you answer.", el("a", { class: "button", href: "#approvals" }, "Review"))])),
    (s.deletions.due.length > 0 || s.deletions.soon.length > 0) && el("section", {}, el("h2", {}, "Client files to delete"), rows([
      ...s.deletions.due.map(id => row(id, "The retention period is over.", button("Delete", () => terminal("case-purge", { target: id }), "danger"))),
      ...s.deletions.soon.map(c => row(c.id, `Can be deleted in ${c.days_left} ${c.days_left === 1 ? "day" : "days"}.`))])),
    todo.length > 0 && el("section", {}, el("h2", {}, "Needs attention"), rows(todo.map(line))),
    el("section", {}, el("h2", {}, "This month"), el("dl", { class: "figures" },
      el("div", {}, el("dt", {}, "AI spending"), el("dd", {}, `${money(b.total)} of ${money(b.limit)}`,
        el("small", {}, b.over ? "Limit reached. Zro is using the local model." : b.missing_prices.length ? `Plan price not entered: ${b.missing_prices.join(", ")}` : `${money(b.subscriptions)} plans, ${money(b.billed)} extra usage`))),
      el("div", {}, el("dt", {}, "Active cases"), el("dd", {}, String(active.length), el("small", {}, `${active.filter(c => c.open).length} unlocked`))))),
    good.length > 0 && el("section", {}, el("h2", {}, "Working"), rows(good.map(line))),
    el("p", { class: "quiet small" }, `CyberZro OS tools ${s.version}`),
  ];
}

function readable(detail) {
  if (detail.command) return detail.command;
  const path = detail.file_path || detail.notebook_path;
  if (path && typeof detail.content === "string") return `${path}\n\n${detail.content}`;
  if (path && typeof detail.old_string === "string") return `${path}\n\nRemove:\n${detail.old_string}\n\nAdd:\n${detail.new_string}${detail.replace_all ? "\n\nEverywhere in the file." : ""}`;
  return JSON.stringify(detail, null, 2);
}

function requestCard(r, compact) {
  const strong = r.level === "strong", detail = readable(r.detail);
  const answer = async (approve, forSession = false) => {
    const result = await api("decide", { id: r.id, approve, for_session: forSession });
    say(result.status === "approved" ? "Approved." : "Denied.");
    await refreshWaiting();
    if (page === "approvals") draw();
  };
  return el("article", { class: "request" + (strong ? " strong" : "") },
    el("p", { class: "quiet small" }, [strong ? "Password needed" : "Routine", r.case_id && `Case ${r.case_id}`, `Asked ${when(r.created)}`].filter(Boolean).join(" / ")),
    el("h3", {}, r.summary), el("p", { class: "quiet" }, r.reason),
    compact ? el("details", {}, el("summary", {}, "Exact request"), el("pre", { tabindex: "0" }, detail)) : el("pre", { tabindex: "0" }, detail),
    el("div", { class: "actions" }, button(strong ? "Approve with password" : "Approve", () => answer(true), "main"), button("Deny", () => answer(false)),
      !strong && button("Approve for this session", () => answer(true, true), "plain")));
}

async function approvalsPage() {
  const a = await api("approvals");
  return [
    heading("Approvals", "Zro waits here before it changes, sends, spends or deletes anything. No answer means no."),
    el("section", {}, a.pending.length ? a.pending.map(r => requestCard(r)) : el("p", { class: "empty" }, "Nothing is waiting.")),
    el("section", {}, el("h2", {}, "Recent decisions"), rows(a.history.map(r => row(r.summary, `${when(r.decided)}${r.method ? ", " + r.method.replace("+", " with ") : ""}`, null,
      state(r.status === "approved" ? "ok" : r.status === "denied" ? "bad" : "", r.status[0].toUpperCase() + r.status.slice(1)))), "No decisions yet.")),
  ];
}

function newCase() {
  return ask("New case", "Creates a separate encrypted workspace for one client.", [
    field("Case name", el("input", { name: "id", required: "", pattern: "[a-z0-9][a-z0-9\\-]{1,40}", autocomplete: "off", placeholder: "client-2027-01" }), "Lowercase letters, numbers and dashes."),
    field("Client", el("input", { name: "client", required: "", autocomplete: "off" })),
    field("Written authorization", el("input", { name: "authorization", autocomplete: "off" }), "Contract, statement of work or email reference. Needed before you can add targets."),
    field("Authorized targets", el("textarea", { name: "scope", rows: 3 }), "One per line: host names, *.domains, IP addresses or networks."),
  ], "Create case", async values => {
    await api("case", { action: "create", ...values });
    say("Case created and unlocked. Update your recovery kit so it can be recovered.");
    draw();
  });
}

async function casesPage() {
  const list = (await api("cases")).cases;
  const act = (id, action, done) => async () => { const result = await api("case", { id, action }); say(done || "Done."); draw(); return result; };
  const sure = (title, about, label, action, kind) => ask(title, about, [], label, action, kind);
  const one = c => {
    const actions = c.status === "closed" ? [button("Reopen", act(c.id, "reopen", "Active again. The deletion date is cleared.")), button("Delete", () => terminal("case-purge", { target: c.id }), "danger")] : [
      c.open ? button("Lock", act(c.id, "lock", "Locked.")) : button("Unlock", act(c.id, "open", "Unlocked in ~/Cases/" + c.id)),
      c.open && button("Ask Zro", () => { newChat(c.id); location.hash = "zro"; }),
      c.open && button("Build report", () => terminal("case-report", { target: c.id })),
      button("Close case", () => sure(`Close ${c.id}?`, "It is locked and the deletion countdown starts. You can reopen it until it is deleted.", "Close case", act(c.id, "close", "Closed.")), "plain"),
      c.cloud_ai && button("Turn cloud AI off", () => sure(`Turn cloud AI off for ${c.id}?`, "Zro will only use the local model for this case, and its chat history on this PC is deleted. What the AI companies already hold must be deleted in your accounts.",
        "Turn off", async () => { const result = await api("case", { id: c.id, action: "cloud-off" }); setTimeout(() => showSteps(result.steps), 50); draw(); }), "plain"),
    ];
    const about = [c.client, c.authorization ? `Authorized by ${c.authorization}` : "No written authorization recorded", c.scope.length ? `Targets: ${c.scope.join(", ")}` : "No targets yet",
      !c.cloud_ai && "Local AI only", c.delete_after && `Can be deleted from ${day(c.delete_after)}`].filter(Boolean).join(". ") + ".";
    return row(c.id, about, actions, state(c.status === "closed" ? "" : c.open ? "attention" : "ok", c.status === "closed" ? "Closed" : c.open ? "Unlocked" : "Locked"));
  };
  return [heading("Cases", "Each client has a separate encrypted folder and key. Lock a case when you stop working on it.", button("New case", newCase, "main")),
    rows(list.map(one), "No cases yet. Create one when you have a signed agreement.")];
}

function showSteps(steps) {
  dialog.replaceChildren(el("form", { method: "dialog" }, el("h2", {}, "Finish in your accounts"), el("p", {}, "Only you can delete what each company holds."),
    el("ol", {}, steps.map(s => el("li", {}, s))), el("div", { class: "actions" }, el("button", { type: "submit", class: "main" }, "Done"))));
  dialog.onclose = null;
  dialog.showModal();
}

async function toolsPage() {
  const t = await api("tools");
  const pick = el("select", { "aria-label": "Case to work in" }, el("option", { value: "" }, "No case"), t.open_cases.map(id => el("option", { value: id }, id)));
  return [heading("Security tools", "Each set runs in its own container, away from your files. Tools do not enforce a client's scope, so check targets first.", el("label", { class: "check" }, "Work in", pick)),
    el("section", {}, rows(t.boxes.map(b => {
      const usable = b.installed !== false, build = button(b.installed ? "Update" : "Build", () => terminal("tool-build", { target: b.id }), b.installed ? "plain" : "");
      const about = b.id === "wireless" ? "Uses your Wi-Fi adapter and radio, so it asks for your password. Client folders are never opened in it." : b.id === "forensics" ? "Has no network connection." : "";
      return row(b.name, about, [usable && button("Open", () => terminal("tool-run", { target: b.id, case: b.id === "wireless" ? "" : pick.value })), build],
        state(b.installed ? "ok" : "", b.installed === null ? "Checked when opened" : b.installed ? "Ready" : "Not built"));
    }))),
    el("section", {}, el("h2", {}, "Full systems"), rows(t.systems.map(name => row({ kali: "Kali Linux", blackarch: "BlackArch", parrot: "Parrot Security" }[name] || name,
      "A complete system with its own home folder. Good for a tool that is not in the sets above.", button("Open", () => terminal("distro", { target: name }))))))];
}

async function briefPage() {
  const r = (await api("brief")).report;
  const make = button("Make a new one", async () => { say("Reading the feeds. This takes a moment."); await api("brief", {}); draw(); }, r ? "" : "main");
  if (!r) return [heading("Daily report", "AI, cybersecurity and GitHub, every morning at 7.", make), el("p", { class: "empty" }, "No report yet.")];
  return [heading("Daily report", `Made ${when(r.made)} from public feeds.`, make),
    r.summary.length > 0 && el("section", {}, el("h2", {}, "What matters most"), el("ul", { class: "lead" }, r.summary.map(s => el("li", {}, s.text + " ", s.links.map((l, i) => [i ? ", " : "", link(l.link, l.title)])))),
      el("p", { class: "hint" }, "Written by AI from the headlines below. Open the source before you act on it.")),
    r.note && el("p", { class: "note" }, r.note),
    el("div", { class: "news" }, [["ai", "AI"], ["cybersecurity", "Cybersecurity"], ["github", "GitHub"]].filter(([key]) => r.topics[key]).map(([key, name]) => el("div", {}, el("h2", {}, name),
      key === "github" && el("p", { class: "hint" }, "New repositories are not reviewed, and stars can be bought. Read the code before you run any of it."),
      r.topics[key].length ? el("ul", { class: "rows" }, r.topics[key].map(i => el("li", {}, link(i.link, i.title), i.text && el("p", {}, i.text),
        el("p", { class: "from" }, `${i.source}, ${newsDate(i.date)}`, i.exploited ? ". Known to be exploited" : "")))) : el("p", { class: "empty" }, "Nothing new in the last day.")))),
    r.failed.length > 0 && el("p", { class: "note small" }, "Feeds that did not load: " + r.failed.join("; "))];
}

let appFilter = { text: "", group: "" };
async function appsPage() {
  const list = (await api("apps")).apps, holder = el("div");
  const groups = [...new Set(list.map(a => a.group))];
  const show = () => {
    const found = list.filter(a => (!appFilter.group || a.group === appFilter.group) && (a.name + " " + a.about).toLowerCase().includes(appFilter.text.toLowerCase()));
    const service = a => a.installed ? [link(a.url, "Open"), button("Stop", () => terminal("app-remove", { target: a.id }), "plain")] : button("Start", () => terminal("app-install", { target: a.id }));
    const lines = apps => rows(apps.map(a => row(a.name, a.about + ".", a.source === "web" ? link(a.url || a.ref, "Open website") : a.source === "service" ? service(a) :
      a.source === "built-in" ? null : a.installed ? button("Remove", () => terminal("app-remove", { target: a.id }), "plain") : button("Install", () => terminal("app-install", { target: a.id })),
      a.source === "web" ? state("", "Web app") : a.source === "service" ? state(a.installed ? "ok" : "", a.installed ? "Running" : "Stopped") : a.installed ? state("ok", "Installed") : null)));
    holder.replaceChildren(...(found.length ? groups.filter(g => found.some(a => a.group === g)).map(g => el("section", {}, el("h2", {}, g), lines(found.filter(a => a.group === g))))
      : [el("p", { class: "empty" }, "No app matches. The Bazaar app has everything else on Flathub.")]));
  };
  show();
  return [heading("Apps", "One list, whichever store an app comes from. For anything else, use Bazaar."),
    el("div", { class: "filters" }, el("input", { type: "search", placeholder: "Search apps", "aria-label": "Search apps", value: appFilter.text, oninput: e => { appFilter.text = e.target.value; show(); } }),
      el("select", { "aria-label": "Group", onchange: e => { appFilter.group = e.target.value; show(); } }, el("option", { value: "" }, "All groups"), groups.map(g => el("option", { value: g, selected: g === appFilter.group }, g)))), holder];
}

async function backupsPage() {
  const b = await api("backups");
  const names = { local: "Drive at home", offsite: "Drive kept elsewhere", cloud: "Encrypted cloud" };
  const any = Object.values(b.targets).some(Boolean);
  return [heading("Backups", "Three encrypted copies. A daily run backs up to every place that is connected.", button("Back up now", () => terminal("backup-run"), "main")),
    el("section", {}, rows(Object.entries(b.targets).map(([id, where]) => row(names[id] || id, where ? (b.last[id] ? `Last backup ${when(b.last[id])}.` : "No backup yet.") : "Not set up.",
      !where && button("Set up", () => terminal("backup-setup")), state(where && b.last[id] ? "ok" : "attention", where ? (b.last[id] ? "Set up" : "Waiting") : "Missing"))))),
    el("section", {}, el("h2", {}, "Recovery"), rows([
      row("Recovery kit", b.kit.made ? `Made ${when(b.kit.made)}.${b.kit.missing_cases.length ? " Does not include: " + b.kit.missing_cases.join(", ") + "." : ""}` : "Without it, nobody can open your backups if this drive fails.",
        button(b.kit.made ? "Make a new kit" : "Make the kit", () => terminal("keys-export")), state(b.kit.made && !b.kit.missing_cases.length ? "ok" : "attention", b.kit.made ? "Made" : "Missing")),
      any && row("Test a restore", "Restores your Documents to a temporary folder and compares them with the originals.", button("Run test", () => terminal("backup-test"))),
      any && row("Restore everything", "For a new drive. Your files go to a new folder, so nothing here is overwritten.", button("Restore", () => terminal("backup-restore")))].filter(Boolean))),
    b.waiting.length > 0 && el("p", { class: "note" }, "Client copies still to be deleted when their drive is connected: " + b.waiting.map(w => `${w.case} (${w.target})`).join(", "))];
}

async function settingsPage() {
  const s = await api("settings");
  const save = async (section, key, value, box) => { try { await api("settings", { [section]: { [key]: value } }); say("Saved."); } catch (e) { if (box) box.checked = !value; say(e.message, true); } };
  const amount = (label, value, change, hint) => field(label, el("input", { type: "number", min: 0, step: "any", value: value === null ? "" : String(value), onchange: e => change(e.target.value === "" ? null : Number(e.target.value)) }), hint);
  return [heading("Settings"),
    el("section", {}, el("h2", {}, "Zro"),
      check("Always use the local model", s.assistant.engine === "local", (on, box) => save("assistant", "engine", on ? "local" : "claude", box)),
      check("Let Zro see and control the screen", s.assistant.screen_control, (on, box) => save("assistant", "screen_control", on, box)),
      el("p", { class: "hint" }, "While screen control is on, every approval needs your password, so Zro cannot click Approve for itself.")),
    el("section", {}, el("h2", {}, "AI spending"),
      amount("Monthly limit in dollars", s.budget.monthly_limit_usd, v => save("budget", "monthly_limit_usd", v), "At the limit, Zro switches to the local model. It cannot stop charges in other apps."),
      s.budget.subscriptions.map(p => amount(`${p.name} plan, per month`, p.monthly_usd, v => save("budget", "subscriptions", [{ name: p.name, monthly_usd: v }])))),
    el("section", {}, el("h2", {}, "Daily report"), check("Add a short AI summary", s.brief.ai_summary, (on, box) => save("brief", "ai_summary", on, box))),
    el("section", {}, el("h2", {}, "Client files"), amount("Days to keep a case after it closes", s.retention.days, v => save("retention", "days", v), "Applies to cases you close from now on. You always confirm before anything is deleted.")),
    el("section", {}, el("h2", {}, "Phone approvals"), el("p", {}, s.phone.enabled ? "On for routine requests." : "Off."),
      el("p", { class: "hint" }, "To change it, run "), el("code", {}, s.phone.enabled ? "zro phone off" : "zro phone on"))];
}

// --- chat ----------------------------------------------------------------------------------------

let log = null, strip = null, composer = null;

function newChat(caseId = "") { Object.assign(chat, { id: "", resume: "", job: "", case: caseId, items: [], draft: "" }); }

function chatItem(item) {
  if (item.kind === "you") return el("p", { class: "you" }, item.text);
  if (item.kind === "text") return el("div", { class: "reply" }, markdown(item.text));
  if (item.kind === "error") return el("p", { class: "problem" }, item.text);
  if (item.kind === "notice") return el("p", { class: "note" }, item.text);
  if (item.kind === "steps") return el("details", { class: "steps", open: item.open }, el("summary", {}, `${item.list.length} ${item.list.length === 1 ? "step" : "steps"}`),
    el("ul", {}, item.list.map(s => el("li", {}, `${s.helper ? "Helper: " : ""}${s.tool}${s.detail ? ": " + s.detail : ""}`))));
  return null;
}

function showChat() {
  if (!log?.isConnected) return;
  const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  const intro = el("div", { class: "quiet" }, el("p", {}, chat.case ? `Working in case ${chat.case}. Zro can read this case and nothing from other clients.` : "Zro can read your files, draft in ~/Zro, start helpers and use tools. It asks first before it changes anything."));
  log.replaceChildren(...(chat.items.length ? chat.items.map(chatItem).filter(Boolean) : [intro]), ...(chat.job ? [el("p", { class: "note", role: "status" }, waiting.length ? "Waiting for your decision." : "Working.")] : []));
  if (atEnd) log.scrollTop = log.scrollHeight;
  if (composer) { composer.send.hidden = Boolean(chat.job); composer.stop.hidden = !chat.job; }
}

function showStrip() {
  if (strip?.isConnected) strip.replaceChildren(...waiting.map(r => requestCard(r, true)));
}

async function startChat(text) {
  if (!text.trim() || chat.job) return;
  chat.items.push({ kind: "you", text });
  chat.draft = "";
  chat.job = "starting";
  showChat();
  try {
    const started = await api("chat", { text, chat: chat.id, resume: chat.resume, case: chat.case, local: chat.local });
    chat.id = started.chat;
    chat.job = started.job;
    let after = 0, done = false, failures = 0;
    while (!done) {
      let part;
      try { part = await api(`events?job=${chat.job}&after=${after}`); failures = 0; } catch (error) {
        if (++failures > 3) throw error;
        await new Promise(r => setTimeout(r, 1500));
        continue;
      }
      after += part.events.length;
      done = part.done && part.events.length === 0;
      for (const event of part.events) {
        if (event.kind === "session") { chat.resume = event.id; continue; }
        if (event.kind === "step") {
          const last = chat.items.at(-1);
          if (last?.kind === "steps") last.list.push(event); else chat.items.push({ kind: "steps", list: [event] });
        } else chat.items.push(event);
      }
      showChat();
    }
  } catch (error) { chat.items.push({ kind: "error", text: error.message }); }
  chat.job = "";
  showChat();
}

async function zroPage() {
  const cases = (await api("cases")).cases.filter(c => c.open);
  if (chat.case && !cases.some(c => c.id === chat.case)) newChat();
  const box = el("textarea", { rows: 2, "aria-label": "Message to Zro", placeholder: "Message Zro", oninput: e => { chat.draft = e.target.value; } });
  box.value = chat.draft;
  const send = () => { const text = box.value; if (!text.trim() || chat.job) return; box.value = ""; startChat(text); box.focus(); };
  box.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
  composer = { send: el("button", { type: "button", class: "main", onclick: send }, "Send"), stop: button("Stop", () => api("stop", { job: chat.job })) };
  log = el("div", { class: "talk", tabindex: "0", "aria-label": "Conversation" });
  strip = el("div", { class: "strip" });
  const place = el("select", { "aria-label": "Case", onchange: e => { newChat(e.target.value); draw(); } },
    el("option", { value: "" }, "No case"), cases.map(c => el("option", { value: c.id, selected: c.id === chat.case }, c.id)));
  setTimeout(() => { showChat(); showStrip(); log.scrollTop = log.scrollHeight; box.focus(); });
  return [heading(chat.case ? `Zro in ${chat.case}` : "Zro", "", button("New conversation", () => { if (chat.job) throw new Error("Stop the current task first."); newChat(chat.case); draw(); })),
    log, strip, el("div", { class: "ask" }, box, el("div", {}, composer.send, composer.stop)),
    el("div", { class: "controls" }, el("label", { class: "check small" }, "Work in", place), check("Local model for this conversation", chat.local, on => { chat.local = on; }))];
}

// --- shell ---------------------------------------------------------------------------------------

const VIEWS = { home, zro: zroPage, approvals: approvalsPage, cases: casesPage, tools: toolsPage, brief: briefPage, apps: appsPage, backups: backupsPage, settings: settingsPage };

function drawNav() {
  document.getElementById("nav").replaceChildren(...PAGES.map(([id, name]) => el("a", { href: "#" + id, "aria-current": id === page ? "page" : null }, name,
    id === "approvals" && waiting.length > 0 && el("span", { class: "count", "aria-label": `${waiting.length} waiting` }, String(waiting.length)))));
  const nav = document.getElementById("nav"), here = nav.querySelector("[aria-current]");
  if (here && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = here.offsetLeft - nav.offsetLeft - 16;
}

async function draw(focus = false) {
  const turn = ++drawn;
  page = VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : "home";
  document.body.classList.toggle("chatting", page === "zro");
  document.title = `${PAGES.find(p => p[0] === page)[1]} | CyberZro Command Center`;
  drawNav();
  let content;
  try { content = await VIEWS[page](); } catch (error) {
    content = [heading("This page did not load"), el("p", { class: "problem" }, error.message), button("Try again", () => draw())];
  }
  if (turn !== drawn) return;
  main.replaceChildren(...content.flat().filter(Boolean));
  if (focus) { main.focus({ preventScroll: true }); window.scrollTo(0, 0); }
}

async function refreshWaiting() {
  const before = waiting.map(r => r.id).join();
  try { waiting = (await api("approvals")).pending; } catch { return; }
  if (waiting.map(r => r.id).join() === before) return;
  drawNav();
  showStrip();
  showChat();
  if (page === "approvals" || page === "home" && !main.querySelector("textarea")?.value) draw();
}

window.addEventListener("hashchange", () => draw(true));
window.addEventListener("focus", () => { if (["backups", "tools", "cases"].includes(page) && !dialog.open) draw(); });
setInterval(() => { if (!document.hidden) refreshWaiting(); }, 2000);
await refreshWaiting();
draw();
