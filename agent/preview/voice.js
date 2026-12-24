/* The voice page: carries your voice and ROX's over WebRTC, and shows what was said and which jobs are running. */
(() => {
"use strict";
const LK = window.LivekitClient, $ = (s) => document.querySelector(s), face = window.voiceFace ?? { setState() {}, setLevel() {} };
const names = Object.fromEntries([...$("#language").options].slice(1).map((o) => [o.value, o.text]));
const encode = (m) => new TextEncoder().encode(JSON.stringify(m));
let room = null, meters = null, rest = 0, testing = false, talking = false, heard = "", awake = null;

const say = (text, live = false) => { $("#said").textContent = text; $("#said").dataset.who = "you"; $("#said").classList.toggle("live", live); };
const you = (text) => { $("#you").textContent = text; };
const note = (text, bad = false) => { $("#note").textContent = text; $("#note").classList.toggle("bad", bad); };
const mic = () => ({ echoCancellation: true, noiseSuppression: $("#noise").checked, autoGainControl: true });
const send = (m) => room?.localParticipant.publishData(encode(m), { reliable: true });

function show(on) {
  $("#start").hidden = on;
  document.body.classList.toggle("oncall", on);
  $("#phone").hidden = on || location.hostname !== "localhost";
  $("#mute").hidden = $("#end").hidden = $("#echo").hidden = !on;
  showCards();
}

// ---------- the face follows real loudness ----------
function meter(track) {
  const node = meters.createMediaStreamSource(new MediaStream([track])), an = meters.createAnalyser(), buf = new Float32Array(512);
  an.fftSize = 512;
  node.connect(an);
  return { read() { an.getFloatTimeDomainData(buf); let s = 0; for (const v of buf) s += v * v; return Math.min(1, Math.pow(Math.sqrt(s / buf.length) * 7, .7)); }, stop() { node.disconnect(); } };
}
let mine = null, theirs = null;
function tick() {
  if (!room) return;
  face.setLevel((testing || talking ? theirs : mine)?.read() ?? 0);
  requestAnimationFrame(tick);
}
function listen() { clearTimeout(rest); face.setState("listening"); }
function relax(ms) { clearTimeout(rest); rest = setTimeout(() => face.setState("idle"), ms); }

// ---------- what the agent's ears report ----------
const on = {
  speech() { if (testing) return; talking = false; listen(); note("Listening"); },
  resume() { if (!testing) listen(); },
  text(m) { if (testing) return; you(""); say(m.text, !m.final); },
  noise() { if (testing) return; note("Heard a sound, but no words."); relax(600); },
  turn(m) {
    if (testing) return;
    say(m.text);
    const parts = [names[m.language] ?? (names[$("#language").value] || ""), m.ms.text === null ? "final text never arrived" : `text ready ${m.ms.text} ms after you stopped`, m.pauses ? `joined ${m.pauses} pause${m.pauses > 1 ? "s" : ""}` : ""];
    heard = parts[0];
    note(parts.filter(Boolean).join(", "));
    relax(3000);
  },
  thinking() { if (!talking) listen(); },
  speaking() { talking = true; clearTimeout(rest); face.setState("speaking"); },
  agent(m) { if ($("#said").dataset.who !== "rox") you($("#said").textContent); say(m.text); $("#said").dataset.who = "rox"; },
  latency(m) { note(`${heard ? heard + ". " : ""}Answered in ${(m.ms / 1000).toFixed(1)} s${m.hum ? ", hmm first" : ""}`); },
  quiet() { talking = false; relax(200); },
  carry_on() { note("ROX kept going."); },
  job(m) { job(m); },
  echo_start(m) { testing = true; clearTimeout(rest); face.setState("speaking"); say("Stay quiet and keep your speakers on"); note(`Playing the agent's voice for ${m.seconds} seconds.`); $("#echo").disabled = true; },
  echo_result(m) {
    testing = false;
    $("#echo").disabled = false;
    say(m.triggers ? `It heard itself ${m.triggers} time${m.triggers > 1 ? "s" : ""}` : "No echo got through");
    note(m.triggers ? "Lower the speaker volume or use headphones, then test again." : `It never mistook its own voice for yours in ${m.seconds} seconds.`);
    relax(0);
  },
  error(m) { note(m.message, true); },
};

// ---------- background jobs ----------
const el = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text ?? "", className: cls ?? "" });
const icon = (paths) => { const t = document.createElement("template"); t.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`; return t.content.firstChild; };
const CHECK = '<path d="M5 12.5l4.5 4.5L19 7.5"/>', CROSS = '<path d="M6 6l12 12M18 6L6 18"/>';
// Each pattern gives the nine pixels their place in the wave. A dot stays dark.
const WORK = {
  check_email: { verb: "Reading", name: "Inbox", color: "#ff9a3d", wave: "000222444", icon: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M4 7.5l8 5.5 8-5.5"/>' },
  draft_email: { verb: "Writing", name: "Email draft", color: "#ff86b4", wave: ".34.2.01.", icon: '<path d="M4 20l1-4.5L16 4.5a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3L8.5 19 4 20z"/>' },
  send_email: { verb: "Sending", name: "Send email", color: "#b79bff", wave: ".2.024.2.", icon: '<path d="M21 3L10 14M21 3l-7 18-4-7-7-4 18-7z"/>' },
  search_web: { verb: "Searching", name: "Web search", color: "#6f8bff", wave: "0127.3654", icon: '<circle cx="11" cy="11" r="7"/><path d="M20.5 20.5L16 16"/>' },
  github_tool: { verb: "Analyzing", name: "GitHub", color: "#4fd1a1", wave: "..4.23012", icon: '<circle cx="6" cy="5" r="2.2"/><circle cx="6" cy="19" r="2.2"/><circle cx="18" cy="8" r="2.2"/><path d="M6 7.2v9.6M18 10.2c0 4-6 3-11 6.8"/>' },
  slack_tool: { verb: "Checking Slack", name: "Slack", color: "#ffd24a", wave: "052716384", icon: '<path d="M9.5 3.5l-3 17M17.5 3.5l-3 17M4 9h16.5M3.5 15H20"/>' },
  meet_tool: { verb: "Scheduling", name: "Calendar", color: "#5cc8ff", wave: "012345678", icon: '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>' },
  workspace_tool: { verb: "Looking it up", name: "Notion", color: "#ff7a5c", wave: "024024024", icon: '<path d="M6 3.5h8l4.5 4.5v12.5H6zM14 3.5V8h4.5M9 12.5h6M9 16.5h6"/>' },
};
const THINKING = { verb: "Thinking", color: "#8f9bff", wave: "012123234" }, ASKING = { verb: "Needs your OK", color: "#ffd24a", wave: "0.0.6.0.0" };
const began = new Map();                                    // job id -> [when it started, when it ended]
const clock = (id) => { const [a, b] = began.get(id), s = Math.round(((b ?? Date.now()) - a) / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
setInterval(() => { for (const t of document.querySelectorAll("#jobs time")) t.textContent = clock(t.dataset.job); }, 1000);

function pixels({ color, wave }) {
  const box = el("span", "", "px");
  box.style.setProperty("--c", color);
  for (const c of wave) { const i = el("i"); if (c !== ".") i.style.animationDelay = `${c * .11 - 1.35}s`; box.append(i); }
  return box;
}
function job(m) {
  if (!began.has(m.id)) began.set(m.id, [Date.now()]);
  const over = !["running", "waiting"].includes(m.state);
  if (over) began.get(m.id)[1] ??= Date.now();
  const current = m.steps.findLast((s) => !s.done), work = m.approval ? ASKING : (current && WORK[current.tool]) ?? THINKING;
  const li = el("li", "", m.state), head = el("div", "", "head"), text = el("div"), time = el("time", clock(m.id));
  li.id = m.id;
  time.dataset.job = m.id;
  const old = document.getElementById(m.id), look = over ? m.state : work.verb;
  let tile = old?.querySelector(".tile");
  if (tile?.dataset.look !== look) {                        // the same tile stays, so its animation doesn't jump
    tile = el("span", "", "tile");
    tile.dataset.look = look;
    tile.append(over ? icon(m.state === "done" ? CHECK : CROSS) : pixels(work));
  }
  text.append(el("b", m.title), el("p", { done: "Done", failed: "Failed", cancelled: "Stopped" }[m.state] ?? work.verb));
  head.append(tile, text, time);
  li.append(head);

  if (m.steps.length) {
    const steps = el("ol", "", "steps");
    for (const s of m.steps) {
      const w = WORK[s.tool] ?? { name: s.tool, icon: "" }, row = el("li", "", s.refused ? "refused" : s.done ? "" : "now");
      row.append(icon(w.icon), el("span", s.done || m.approval ? w.name : s.doing));
      if (s.done) row.append(icon(s.refused ? CROSS : CHECK));
      steps.append(row);
    }
    li.append(steps);
  }
  if (m.approval) {
    const dl = el("dl"), row = el("div", "", "ask");
    for (const [k, v] of Object.entries(m.approval.details)) dl.append(el("dt", k[0].toUpperCase() + k.slice(1)), el("dd", Array.isArray(v) ? v.join(", ") : v));
    for (const [label, yes] of [["Approve", true], ["Reject", false]]) {
      const b = el("button", label);
      b.addEventListener("click", () => { row.querySelectorAll("button").forEach((x) => { x.disabled = true; }); send({ type: "decide", job: m.id, approval: m.approval.id, yes }); });
      row.append(b);
    }
    const more = el("button", "Details", "more");
    more.addEventListener("click", () => { more.textContent = dl.classList.toggle("all") ? "Hide" : "Details"; });
    row.append(more);
    text.lastChild.textContent = `${m.approval.action}?`;
    li.append(dl, row);
  } else if (over && m.result) {
    if (m.result.length > 130) {
      const d = el("details", "", "result"), sum = el("summary");
      sum.append(el("span", m.result));
      d.append(sum);
      li.append(d);
    } else li.append(el("p", m.result, "result"));
  }
  if (old?.classList.contains(m.state)) old.replaceWith(li);
  else { old?.remove(); $("#jobs").prepend(li); }
  if (over) setTimeout(() => { li.dataset.seen = ""; pickTop(); }, 8000);
  pickTop();
}
function pickTop() {                                        // the one card a phone shows: your OK first, then work, then fresh results
  const cards = [...$("#jobs").children], top = cards.find((c) => c.matches(".waiting")) ?? cards.find((c) => c.matches(".running")) ?? cards.find((c) => c.dataset.seen === undefined);
  for (const c of cards) c.classList.toggle("top", c === top);
  showCards();
}
let open = localStorage.getItem("cards") !== "closed";
function showCards() {
  const b = $("#cards"), asks = !open && !!$("#jobs > .waiting");
  $("#jobs").hidden = !open;
  b.hidden = !room && !$("#jobs").children.length;
  b.setAttribute("aria-pressed", open);
  b.classList.toggle("asks", asks);
  b.title = open ? "Hide tasks" : asks ? "Show tasks. ROX needs your OK" : "Show tasks";
  b.setAttribute("aria-label", b.title);
}

// ---------- call ----------
async function start() {
  $("#start").disabled = true;
  say("");
  you("");
  $("#jobs").replaceChildren();
  began.clear();
  note("Connecting. Allow the microphone if your browser asks.");
  meters = new AudioContext();
  const r = room = new LK.Room({ audioCaptureDefaults: mic() });
  try {
    const res = await fetch("/call", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ language: $("#language").value }) });
    const call = await res.json();
    if (!res.ok) throw new Error(call.error);
    r.on(LK.RoomEvent.DataReceived, (bytes, _who, _kind, topic) => { if (topic === "ears") { const m = JSON.parse(new TextDecoder().decode(bytes)); on[m.type]?.(m); } })
      .on(LK.RoomEvent.TrackSubscribed, (t) => { if (t.kind === "audio") { t.attach($("#agent")); theirs = meter(t.mediaStreamTrack); } })
      .on(LK.RoomEvent.Reconnecting, () => note("Connection dropped. Reconnecting.", true))
      .on(LK.RoomEvent.Reconnected, () => note("Reconnected. Keep talking."))
      .on(LK.RoomEvent.Disconnected, () => { if (room === r) stop("The call ended."); });
    await r.connect(call.url, call.token);
    r.startAudio().catch(() => {});                         // iPhones need this after the tap
    awake = await navigator.wakeLock?.request("screen").catch(() => null);
    const pub = await r.localParticipant.setMicrophoneEnabled(true, mic());
    mine = meter(pub.track.mediaStreamTrack);
    show(true);
    note("Say something. ROX is listening.");
    tick();
  } catch (e) {
    const denied = e.name === "NotAllowedError", missing = e.name === "NotFoundError";
    stop(denied ? "The microphone is blocked. Allow it in the address bar, then start again." : missing ? "No microphone found. Plug one in, then start again."
      : e instanceof TypeError ? "The preview server isn't answering. Start server.py, then try again." : `Could not start: ${e.message}`, true);
  }
}
function stop(why = "Call ended.", bad = false) {
  const r = room;
  room = null;
  testing = talking = false;
  mine = theirs = null;
  r?.disconnect();
  awake?.release();
  awake = null;
  meters?.close();
  meters = null;
  show(false);
  $("#start").disabled = $("#echo").disabled = false;
  $("#mute").setAttribute("aria-pressed", false);
  relax(0);
  note(why, bad);
}

$("#phone").hidden = location.hostname !== "localhost";
$("#start").addEventListener("click", start);
$("#end").addEventListener("click", () => stop());
$("#cards").addEventListener("click", () => { open = !open; localStorage.setItem("cards", open ? "open" : "closed"); showCards(); });
$("#mute").addEventListener("click", async () => {
  const mute = $("#mute").getAttribute("aria-pressed") !== "true", pub = room.localParticipant.getTrackPublication(LK.Track.Source.Microphone);
  await (mute ? pub.mute() : pub.unmute());
  $("#mute").setAttribute("aria-pressed", mute);
  $("#mute").title = mute ? "Unmute microphone" : "Mute microphone";
  $("#mute").setAttribute("aria-label", $("#mute").title);
  if (!mute) mine = meter(pub.track.mediaStreamTrack);
  note(mute ? "Microphone is off." : "Microphone is on.");
});
$("#echo").addEventListener("click", () => send({ type: "echo_test" }));
$("#language").addEventListener("change", () => send({ type: "language", code: $("#language").value }));
$("#noise").addEventListener("change", async () => {
  const track = room?.localParticipant.getTrackPublication(LK.Track.Source.Microphone)?.track;
  if (!track) return;
  await track.restartTrack(mic());
  mine = meter(track.mediaStreamTrack);
});
if (!LK) { $("#start").disabled = true; note("Could not load the LiveKit library. Check your internet connection and reload.", true); }
})();
