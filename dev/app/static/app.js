/* 자율 픽 앤 플레이스 시스템 — 화면 스크립트 (B 담당)
 *
 * 규칙
 *  - 서버와는 /api/... 와 /video/... 로만 이야기한다. cleaner.py 내부를 직접 기대하지 않는다
 *    (9주차에 FakeCleaner -> RealCleaner로 바뀌어도 화면은 그대로 돌아가야 함)
 *  - 물건 이름은 영어 키로 오니 화면에 보일 때만 한글로 바꾼다 (아래 OBJECTS/BINS)
 *  - 사용자는 로봇을 모르는 사람이다. "정책", "에피소드", "체크포인트" 같은 말은 쓰지 않는다
 *
 * 화면은 하나(index.html)다. 설정은 그 안의 드로어(오른쪽에서 열리는 창)이고, 상태 확인은 메인이 한 번만 돌리며
 * 설정 쪽에는 결과를 건네준다 (setupSettings).
 */

/* cleaner.py의 OBJECTS / BINS와 같아야 한다. 서버가 바뀌면 여기도 같이 고친다 */
const OBJECTS = { tape: "테이프", bottle: "물병", pen: "펜", eraser: "지우개", paper: "종이",
                  stepS: "짧은 부품", stepM: "중간 부품", stepL: "긴 부품" };
const BINS = { tape: "사무용품", bottle: "쓰레기", pen: "필기구", eraser: "필기구", paper: "쓰레기",
               stepS: "부품 A", stepM: "부품 B", stepL: "부품 C" };
// 유스케이스별 묶음 (11/13: 사무용품 정리 + 공장 부품 분류, doc/1113_수정요청.md)
const GROUPS = [
  { title: "사무용품 정리", objects: ["tape", "bottle", "pen", "eraser", "paper"] },
  { title: "부품 분류", objects: ["stepS", "stepM", "stepL"] },
];
// 집는 순서 기본값: 키 큰 것부터 (물병 → 테이프 → 지우개 → 펜 → 종이). 부품은 팀장 기본값에 없어 사무용품 뒤에 짧은 것부터 둔다
const DEFAULT_ORDER = ["bottle", "tape", "eraser", "pen", "paper", "stepS", "stepM", "stepL"];

/* 인식 박스 좌표의 기준 크기. ui_pack 영상이 640x480이라 그 좌표로 온다.
 * 9주차에 진짜 카메라 해상도가 다르면 박스가 어긋나므로, 그때는 서버가 status에
 * 화면 크기를 같이 주도록 A와 맞춰야 한다 (README_UI.md의 '서버에 부탁할 것' 참고) */
const FRAME_W = 640;
const FRAME_H = 480;

/* 상태별로 쓸 수 있는 버튼 — UI 개발 가이드 2-3 표를 그대로 옮긴 것.
 * 표에 없는 버튼은 꺼진다. 예: 비상정지(estop) 상태에서는 비상정지를 다시 누를 수 없고
 * 물건 놓기와 정리 시작만 된다 */
const STATES = {
  idle:     { label: "대기",     color: "--st-idle",     buttons: ["start", "estop"] },
  cleaning: { label: "정리 중",  color: "--st-cleaning", buttons: ["pause", "stop", "estop"] },
  paused:   { label: "일시정지", color: "--st-paused",   buttons: ["resume", "stop", "estop"] },
  done:     { label: "정리 끝",  color: "--st-done",     buttons: ["start", "estop"] },
  estop:    { label: "비상정지", color: "--st-danger",   buttons: ["start", "release"] },
  error:    { label: "오류",     color: "--st-danger",   buttons: ["estop"] },
};

/* 물건 하나를 정리하는 네 단계, 이 순서대로. 상태 칸의 단계 트랙(#steps)이 지나온 단계와 지금 단계를 켠다 */
const STEP_ORDER = ["detecting", "picking", "carrying", "returning"];

/** 걸린 시간을 "1분 24초"처럼 */
function duration(ms) {
  const sec = Math.max(0, Math.round(ms / 1000));
  const m = Math.floor(sec / 60), s = sec % 60;
  return m ? `${m}분 ${s}초` : `${s}초`;
}

const ALL_BUTTONS = ["start", "pause", "resume", "stop", "estop", "release"];

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- 서버와 이야기하기 ---------- */

/** fetch에 시간 제한을 걸어서, 서버가 죽었을 때 화면이 영원히 기다리지 않게 한다 */
async function api(path, options = {}, timeoutMs = 2500) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(path, { ...options, signal: ctrl.signal, cache: "no-store" });
    if (!res.ok) throw new Error(`${path} ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

const postCommand = (name) => api("/api/" + name, { method: "POST" });

/* ---------- 확인 창 ---------- */

// 마지막 Tab이 브라우저 도구 막대로 빠지지 않게 한다. 설정과 확인 창 각각의 조작 안에서 순환한다.
function containFocus(dlg) {
  dlg.addEventListener("keydown", event => {
    if (event.key !== "Tab") return;
    const controls = [...dlg.querySelectorAll('button, input, select, [tabindex="0"]')]
      .filter(node => !node.disabled && node.getClientRects().length)
      .filter(node => node.type !== "radio" || node.checked ||
        !dlg.querySelector(`input[type="radio"][name="${node.name}"]:checked`));
    const first = controls[0], last = controls[controls.length - 1];
    if (!first) return;
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  });
}

/** window.confirm 대신 쓰는 확인 창.
 *  휴대폰에서 기본 confirm은 작고 글씨를 못 바꿔서 직접 만들었다 */
// danger=false면 실행 버튼을 primary(검정)로 둔다. 되돌리기 어려운 실행(물건 놓기, 저장 안 하고 닫기)만 destructive
function ask(title, text, okLabel = "확인", danger = true) {
  const dlg = document.getElementById("ask");
  if (!dlg || !dlg.showModal) return Promise.resolve(window.confirm(`${title}\n\n${text}`));
  if (dlg.open) return Promise.resolve(false);

  dlg.querySelector(".ask-title").textContent = title;
  dlg.querySelector(".ask-text").textContent = text;
  const okBtn = dlg.querySelector(".ask-ok");
  okBtn.textContent = okLabel;
  okBtn.classList.toggle("danger", danger);
  okBtn.classList.toggle("primary", !danger);

  return new Promise((resolve) => {
    const done = (answer) => {
      okBtn.onclick = null;
      dlg.querySelector(".ask-cancel").onclick = null;
      dlg.onclose = null;
      dlg.close();
      resolve(answer);
    };
    okBtn.onclick = () => done(true);
    dlg.querySelector(".ask-cancel").onclick = () => done(false);
    dlg.onclose = () => resolve(false);   // esc 키로 닫은 경우
    dlg.showModal();
    dlg.querySelector(".ask-cancel").focus();
  });
}

/* ---------- 메인 화면 ---------- */

/* 서버 문구의 조사 표기를 읽기 쉽게 바꾼다. 서버가 주는 오류 내용은 그대로 보존한다. */
function readable(text) {
  return String(text || "").replace(/([가-힣]+)을\(를\)/g, (_, word) =>
    word + ((word.charCodeAt(word.length - 1) - 0xac00) % 28 ? "을" : "를"))
    .replace(/ 중(?= \(\d+번째\)$|$)/g, " 중이에요");
}

function startMain() {
  const el = (id) => document.getElementById(id);
  const cams = { head: el("cam-head"), wrist: el("cam-wrist") };
  const stream = { head: {}, wrist: {} };
  let connected = false;
  let lastStatus = null;
  let healthy = 0;
  let misses = 0;        // 상태 확인이 연속으로 실패한 횟수
  let refreshing = false;
  let commandVersion = 0;
  let request = null;
  let waiting = null;
  let feedbackState = null;
  let notifications = [];
  let notificationKey = "";
  let logFilter = "all";  // 작업 기록 보기: all(전체) | important(주의와 오류)
  let newestSeen = null;  // 마지막으로 본 가장 새 기록. 그 위에 쌓인 줄이 '새 줄'이라 잠깐 밝혀 준다
  let logInitialized = false;
  let askingSafety = false;  // 비상정지 뒤의 확인 창(다시 시작·물건 놓기)이 열려 있는 동안 true
  // 이 화면이 지켜본 이번 정리의 시작·끝 시각. 서버는 시각을 주지 않으므로 상태가 바뀌는 순간을 여기서 잰다
  // (정리 중에 화면을 새로 열면 시작을 모르니 다음 정리부터 보여 준다)
  let session = { start: null, end: null, state: null };
  containFocus(el("ask"));

  // 설정 드로어. 비상정지는 메인의 버튼 규칙(run)을 그대로 쓴다
  const settings = setupSettings({ el, estop: () => run("estop") });

  /* 비상정지 상태가 끝나면 그 확인 창은 뜻을 잃으므로 render()가 닫는다. 설정 창의 확인(저장 안 하고 닫기)은
   * 같은 창을 쓰지만 상태와 무관하니 닫지 않는다 — 그래서 어느 쪽이 열었는지 표시해 둔다 */
  async function askSafety(...args) {
    askingSafety = true;
    try { return await ask(...args); } finally { askingSafety = false; }
  }

  function feedback(text = "", bad = false, state = null) {
    feedbackState = state;
    el("command-msg").textContent = text;
    el("command-msg").hidden = !text;
    el("command-msg").classList.toggle("bad", bad);
  }

  function emergencyHint(text) { el("emergency-hint").textContent = text; }

  function cameraNote(cam, text) {
    el(`note-${cam}`).textContent = text;
    el(`note-${cam}`).hidden = !text;
    el(`live-${cam}`).hidden = !!text;   // 영상이 실제로 오는 동안만 '실시간'
    cams[cam].closest(".cam-frame").classList.toggle("stale", !!text);
    if (cam === "head" && text) el("overlay").replaceChildren();
  }

  function dropStream(cam, text) {
    cams[cam].removeAttribute("src");
    stream[cam] = {};
    cameraNote(cam, text);
  }

  function reloadStream(cam) {
    dropStream(cam, "영상을 불러오고 있어요.");
    stream[cam].started = Date.now();
    cams[cam].src = `/video/${cam}?t=${Date.now()}`;
  }

  for (const cam of Object.keys(cams)) {
    cams[cam].addEventListener("error", () => {
      if (!cams[cam].getAttribute("src")) return;
      dropStream(cam, "영상을 받을 수 없어요. 다시 연결하고 있어요.");
      stream[cam].retryAt = Date.now() + 2000;
    });
    cams[cam].addEventListener("load", () => {
      if (connected && cams[cam].getAttribute("src")) cameraNote(cam, "");
    });
  }

  function checkStreams() {
    if (!connected || document.hidden || healthy < 2) return;
    for (const cam of Object.keys(cams)) {
      const meta = stream[cam];
      if (!cams[cam].getAttribute("src")) {
        if (!meta.retryAt || Date.now() >= meta.retryAt) reloadStream(cam);
      } else if (cams[cam].naturalWidth > 0) {
        // MJPEG는 응답이 끝나지 않아 load가 늦는 브라우저도 있다.
        cameraNote(cam, "");
      } else if (Date.now() - meta.started > 8000) {
        dropStream(cam, "영상을 받을 수 없어요. 다시 연결하고 있어요.");
        stream[cam].retryAt = Date.now() + 2000;
      }
    }
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      for (const cam of Object.keys(cams)) dropStream(cam, "화면을 다시 열면 영상을 연결해요.");
      el("ask").close();
    } else {
      healthy = 0;
      refresh();
    }
  });
  window.addEventListener("pagehide", () => {
    for (const cam of Object.keys(cams)) dropStream(cam, "영상을 연결하고 있어요.");
  });

  /* 서버가 받아들였지만 아직 멈추지 못한 요청. 일시정지는 지금 물건을 마칠 때까지(길면 20초),
   * 중지는 지금 동작을 마칠 때까지(길면 4초) 걸린다. 그동안 같은 버튼을 또 누르지 않게 잠그고
   * '멈추는 중…'으로 바꿔 요청이 들어갔다는 걸 보여 준다 */
  function pendingName() {
    if (!waiting?.accepted) return null;
    if (waiting.name === "pause" && lastStatus?.state === "cleaning") return "pause";
    if (waiting.name === "stop" && lastStatus?.state !== "idle") return "stop";
    if (waiting.name === "estop" && lastStatus?.state !== "estop") return "estop";
    return null;
  }

  function applyButtons() {
    const allowed = lastStatus && STATES[lastStatus.state]?.buttons || [];
    const pending = pendingName();
    for (const name of ALL_BUTTONS) {
      // 다른 요청을 보내는 동안에도 비상정지는 바로 보낼 수 있다.
      const busy = request && (name !== "estop" || request.name === "estop");
      // 서버의 명령 칸은 하나라, 중지·비상정지가 멈추기를 기다리는 동안 일시정지를 보내면 그 명령이
      // 덮여 멈추지 않는다. 그동안은 다른 일반 조작을 잠근다. 비상정지는 언제나 보낼 수 있다
      const overridden = (pending === "stop" && ["pause", "resume", "start"].includes(name)) ||
        (pending === "estop" && ["pause", "resume", "stop", "start"].includes(name));
      el(name).disabled = !connected || !allowed.includes(name) || !!busy || (name === pending && name !== "estop") || overridden;
      if (name === "release") el(name).hidden = !connected || !allowed.includes(name);
    }
    // 설정 창 안의 비상정지는 메인 버튼과 같은 규칙으로 켜고 끈다
    el("drawer-estop").disabled = el("estop").disabled;
    el("drawer-emergency-hint").textContent = !connected
      ? (lastStatus ? "연결이 끊겨 비상정지를 보낼 수 없어요." : "연결을 확인해야 비상정지를 보낼 수 있어요.")
      : lastStatus?.state === "estop" ? "비상정지 상태예요. 물건 놓기와 정리 시작은 설정 창을 닫고 해 주세요."
      : request?.name === "estop" || pending === "estop"
        ? (waiting?.timedOut ? "비상정지 요청 결과를 확인하지 못했어요. 로봇에 가까이 가지 마세요."
          : "비상정지를 요청했어요. 멈춘 상태를 확인하고 있어요.")
        : "설정 중에도 위험하면 바로 누르세요.";
    el("pause").textContent = pending === "pause" ? "멈추는 중…" : "일시정지";
    el("stop").textContent = pending === "stop" ? "멈추는 중…" : "중지";
    // 멈추기를 기다리는 버튼은 바쁨 표시(고리)를 단다. toggleAttribute는 값이 비어 aria-busy="true"가 아니다
    for (const name of ["pause", "stop"]) {
      if (pending === name) el(name).setAttribute("aria-busy", "true");
      else el(name).removeAttribute("aria-busy");
    }
  }

  function drawBoxes(s) {
    const overlay = el("overlay");
    overlay.replaceChildren();
    if (!connected || document.hidden || s.state !== "cleaning" ||
        !["detecting", "picking"].includes(s.step) ||
        cams.head.closest(".cam-frame").classList.contains("stale")) return;
    for (const d of s.detected || []) {
      if (!Array.isArray(d.box) || d.box.length !== 4 || !d.box.every(Number.isFinite)) continue;
      const [x1, y1, x2, y2] = d.box;
      const box = document.createElement("div");
      box.className = "det";
      box.style.cssText = `left:${x1 / FRAME_W * 100}%;top:${y1 / FRAME_H * 100}%;width:${(x2 - x1) / FRAME_W * 100}%;height:${(y2 - y1) / FRAME_H * 100}%`;
      const label = document.createElement("span");
      label.textContent = (OBJECTS[d.object] || "물건") + (Number.isFinite(d.conf) ? ` ${Math.round(d.conf * 100)}%` : "");
      box.append(label);
      overlay.append(box);
    }
  }

  /* ---------- 작업 기록 ---------- */
  function notificationList(target, items, fresh) {
    // 과거 기록을 읽는 중에는 새 줄이 앞에 들어와도 읽던 줄의 화면 위치를 유지한다.
    const top = target.scrollTop;
    const anchor = top > 0 ? [...target.children].find(li => li.getBoundingClientRect().bottom > target.getBoundingClientRect().top) : null;
    const offset = anchor ? anchor.getBoundingClientRect().top - target.getBoundingClientRect().top : 0;
    const fragment = document.createDocumentFragment();
    for (const n of items) {
      const li = document.createElement("li");
      li.className = ["warn", "error"].includes(n.level) ? n.level : "info";
      li.dataset.key = JSON.stringify([n.time, n.level, n.text]);
      if (fresh.has(n)) li.classList.add("new");
      const time = document.createElement("time");
      time.textContent = n.time || "";
      const text = document.createElement("span");
      const label = n.level === "error" ? "오류: " : n.level === "warn" ? "주의: " : "";
      text.textContent = label + readable(n.text);
      li.append(time, text);
      fragment.append(li);
    }
    target.replaceChildren(fragment);
    target.scrollTop = top;
    const kept = anchor && [...target.children].find(li => li.dataset.key === anchor.dataset.key);
    if (kept) target.scrollTop += kept.getBoundingClientRect().top - target.getBoundingClientRect().top - offset;
  }

  function renderNotifications() {
    const newest = [...notifications].reverse();
    // 지난번 가장 새 기록보다 위에 쌓인 줄만 '새 줄'. 처음 열 때와 필터만 바꿀 때는 아무 줄도 밝히지 않는다
    const mark = newestSeen ? newest.findIndex(n => n.time === newestSeen.time && n.text === newestSeen.text) : -1;
    const fresh = new Set(logInitialized ? (mark < 0 ? newest : newest.slice(0, mark)) : []);
    logInitialized = true;
    newestSeen = newest[0] || null;
    const important = newest.filter(n => ["warn", "error"].includes(n.level));
    const shown = logFilter === "important" ? important : newest;
    notificationList(el("notis"), shown, fresh);
    el("notis").hidden = !shown.length;
    el("important-count").textContent = String(important.length);
    el("important-count").hidden = !important.length;
    el("notis-caption").textContent = !newest.length ? ""
      : logFilter === "important" ? `주의와 오류 ${important.length}개` : `${newest.length}개, 새것부터`;
    el("log-empty").hidden = !!shown.length;
    el("log-empty").textContent = !newest.length ? "정리를 시작하면 로봇이 하는 일이 여기에 쌓여요."
      : "주의나 오류로 남긴 기록이 없어요.";
  }
  for (const radio of document.querySelectorAll('input[name="log-filter"]')) {
    radio.onchange = () => { logFilter = radio.value; el("notis").scrollTop = 0; renderNotifications(); };
  }

  function renderWaiting(s) {
    if (!waiting || !waiting.accepted) return;
    const expected = { start: ["cleaning", "done"], pause: ["paused"], resume: ["cleaning", "done"], stop: ["idle"], estop: ["estop"] };
    if (expected[waiting.name]?.includes(s.state)) {
      waiting = null;
      feedback();
      return;
    }
    // 다른 화면에서 비상정지했거나 정리가 이미 끝났다면 중지 대기는 더는 필요 없다.
    if (waiting.name === "stop" && ["estop", "done", "error"].includes(s.state)) {
      waiting = null;
      feedback();
      return;
    }
    if (waiting.name === "pause") {
      if (s.state !== "cleaning") { waiting = null; feedback(); }
      else feedback("일시정지를 받았어요. 지금 물건까지 정리하고 멈춰요. 위험하면 ‘비상정지’를 누르세요.");
      return;
    }
    // 중지는 지금 동작(옮기기·돌아오기)을 마친 뒤 멈추므로 4초쯤 걸릴 수 있다. 그 안에는 경고하지 않는다
    const limit = waiting.name === "stop" ? 8000 : 4000;
    if (Date.now() - waiting.at > limit && !waiting.timedOut) {
      waiting.timedOut = true;
      const action = waiting.name === "estop" ? "비상정지" : "동작";
      feedback(`${action} 요청 결과를 확인하지 못했어요. 로봇에 가까이 가지 마세요.`, true);
    }
  }

  /* 이번 정리가 언제 시작해 얼마나 걸리는지. 정리 중·일시정지에는 경과 시간, 끝나면 걸린 시간 */
  function trackRun(s, total) {
    const active = ["cleaning", "paused"].includes(s.state);
    const wasActive = ["cleaning", "paused"].includes(session.state);
    if (active && !wasActive) session = { start: session.state === null ? null : Date.now(), end: null, state: s.state };
    else if (!active && wasActive) session = { ...session, end: Date.now(), state: s.state };
    else session.state = s.state;
    const text = !session.start ? (["cleaning", "paused", "done"].includes(s.state) ? "시간 확인 불가" : "")
      : active ? `${duration(Date.now() - session.start)} 경과`
      : session.end && s.state === "done" ? `${duration(session.end - session.start)} 걸림`
      : session.end && s.state === "idle" && total ? `${duration(session.end - session.start)} 후 중지`
      : "";
    el("elapsed").textContent = text;
    el("elapsed").hidden = !text;
    el("elapsed").title = session.start ? "이 화면에서 잰 시간이에요. 일시정지 시간도 포함해요."
      : "시작 시각을 받지 못했어요. 다음 정리부터 이 화면에서 시간을 재요.";
  }

  /* 단계 트랙: 정리 중에만 보이고, 지나온 단계는 done, 지금 단계는 aria-current */
  function renderSteps(s, stopping) {
    const show = s.state === "cleaning" && !stopping;
    el("steps").hidden = !show;
    const at = show ? STEP_ORDER.indexOf(s.step) : -1;
    for (const li of el("steps").children) {
      const i = STEP_ORDER.indexOf(li.dataset.step);
      li.classList.toggle("done", at >= 0 && i < at);
      if (i === at) li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
    }
  }

  function render(s) {
    if (feedbackState && feedbackState !== s.state) feedback();
    lastStatus = s;
    renderWaiting(s);
    const info = STATES[s.state] || STATES.error;
    const known = !!STATES[s.state];
    document.documentElement.style.setProperty("--state", `var(${info.color})`);
    el("badge").closest(".status").dataset.state = known ? s.state : "error";
    el("badge").textContent = info.label;
    const p = s.progress || { done: 0, failed: 0, remaining: 0 };
    const total = p.done + p.failed + p.remaining;
    el("message").textContent = known ? readable(s.message) : "로봇 상태를 확인할 수 없어요.";
    const guidance = {
      idle: "주변에 손이나 장애물이 없는지 확인한 뒤 ‘정리 시작’을 누르세요.",
      cleaning: "로봇이 움직이고 있어요. 팔 주변을 비워 주세요.",
      paused: "지금은 멈춰 있어요. 이어서 하려면 ‘계속’, 끝내려면 ‘중지’를 누르세요.",
      done: p.failed ? `${p.failed}개는 로봇이 정리하지 못했어요. 남겨 둔 물건을 직접 정리해 주세요.` : "선택한 물건을 모두 정리했어요. 작업대를 확인해 주세요.",
      estop: "들고 있는 물건이 있으면 아래를 비우고 ‘물건 놓기’를 누르세요. 다시 시작하기 전에 주변을 확인해 주세요.",
      error: "로봇과 카메라 연결을 확인해 주세요. 위험하면 비상정지를 누르세요.",
    };
    el("next-action").textContent = guidance[s.state] || "로봇에 가까이 가지 말고 연결을 확인해 주세요.";
    if (s.state === "done") el("message").textContent = "정리를 마쳤어요";
    el("attempt").hidden = s.state !== "cleaning" || !(s.current?.attempt > 1);
    el("attempt").textContent = s.current?.attempt > 1 ? `${s.current.attempt}번째 시도` : "";
    // 중지·비상정지를 받아들인 뒤 멈추기까지의 몇 초 동안은 서버가 다음 물건을 '찾았어요'라고
    // 보내도 그대로 보여 주지 않는다. 사용자가 누른 건 멈추기다
    const stopping = (pendingName() === "stop" && !waiting.timedOut) ||
      (waiting?.accepted && !waiting.timedOut && waiting.name === "estop" && s.state !== "estop");
    if (stopping) {
      el("message").textContent = "멈추는 중이에요";
      el("next-action").textContent = waiting.name === "estop"
        ? "그 자리에서 멈춰요. 로봇에 가까이 가지 마세요."
        : "지금 동작을 마치고 처음 자세로 돌아가요.";
      el("attempt").hidden = true;
    }
    renderSteps(s, stopping);
    trackRun(s, total);
    for (const key of ["done", "failed", "remaining"]) el(key).textContent = known ? `${p[key]}개` : "—";
    const percent = total ? Math.round((p.done + p.failed) / total * 100) : 0;
    el("bar-fill").style.width = `${percent}%`;
    el("progress").setAttribute("aria-valuenow", String(percent));
    el("progress").setAttribute("aria-valuetext", `${p.done}개 정리 완료, ${p.failed}개 직접 정리, ${p.remaining}개 정리할 물건`);
    el("progress-note").textContent = !total ? "정리를 시작하면 물건 수를 알려 드려요."
      : s.state === "idle" ? "중지하기 전의 결과예요. 새로 시작하면 다시 세요."
      : s.state === "done" ? `이번에 ${total}개 중 ${p.done}개를 정리했어요.`
      : `이번에 정리할 물건은 ${total}개예요. 남겨 둔 물건은 직접 정리가 필요해요.`;
    el("controls-hint").textContent = "일시정지는 지금 물건까지, 중지는 놓고 처음 자세로 돌아와요.";
    el("controls-hint").hidden = s.state !== "cleaning";
    emergencyHint(s.state === "estop" ? "비상정지 상태예요. 다시 시작하기 전에 주변을 확인하세요" : "위험하면 바로 누르세요");
    if (askingSafety && s.state !== "estop" && el("ask").open) el("ask").close();
    applyButtons();
    checkStreams();
    drawBoxes(s);
    const key = JSON.stringify(s.notifications || []);
    if (key !== notificationKey) {
      notificationKey = key;
      notifications = s.notifications || [];
      renderNotifications();
    }
  }

  function setOffline() {
    connected = false;
    healthy = 0;
    misses = 0;
    waiting = null;
    // 끊긴 사이 정리가 끝나거나 새 정리가 시작됐는지 알 수 없다. 이전 시간을 이어 붙이지 않는다.
    session = { start: null, end: null, state: null };
    feedback();
    el("conn").className = "conn off";
    el("conn").textContent = "연결 끊김";
    el("offline").classList.add("show");
    document.documentElement.style.setProperty("--state", "var(--st-danger)");
    el("badge").closest(".status").dataset.state = "offline";
    el("badge").textContent = "상태 확인 불가";
    el("message").textContent = "지금 로봇이 멈췄는지 알 수 없어요.";
    el("next-action").textContent = "이 화면에서 조작할 수 없어요. 전원과 와이파이를 확인해 주세요.";
    el("steps").hidden = true;
    el("elapsed").hidden = true;
    el("elapsed").textContent = "";
    el("attempt").hidden = true;
    for (const key of ["done", "failed", "remaining"]) el(key).textContent = "—";
    el("bar-fill").style.width = "0%";
    el("progress").removeAttribute("aria-valuenow");
    el("progress").setAttribute("aria-valuetext", "연결이 끊겨 진행 상황을 알 수 없어요");
    el("progress-note").textContent = "연결되면 최신 상태로 바뀌어요. 아래 기록은 끊기기 전 내용이에요.";
    el("controls-hint").hidden = true;
    emergencyHint("연결이 끊겨 비상정지도 보낼 수 없어요");
    el("ask").close();
    for (const cam of Object.keys(cams)) dropStream(cam, "연결이 끊겨 영상을 볼 수 없어요.");
    applyButtons();
    settings.update(false);
  }

  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    const version = commandVersion;
    try {
      const s = await api("/api/status");
      if (version !== commandVersion) return;
      connected = true;
      healthy++;
      misses = 0;
      el("conn").className = "conn";
      el("conn").textContent = "연결됨";
      el("offline").classList.remove("show");
      render(s);
      settings.update(true, s.state);
    } catch {
      // 한 번 늦은 응답으로 영상을 끊었다 붙였다 하지 않게, 두 번 연속 실패해야 끊김으로 본다.
      // (명령 전송이 실패한 경우는 run()에서 바로 끊김 처리한다)
      if (version === commandVersion && ++misses >= 2) setOffline();
    } finally {
      refreshing = false;
    }
  }

  const sending = {
    start: "정리 시작을 요청하고 있어요.", pause: "일시정지를 요청하고 있어요. 아직 움직일 수 있어요.",
    resume: "계속 정리하도록 요청하고 있어요.", stop: "중지를 요청하고 있어요. 멈춘 상태를 확인할게요.",
    estop: "비상정지를 요청하고 있어요. 멈춘 상태를 확인할게요.", release: "물건 놓기를 요청하고 있어요.",
  };
  async function run(name) {
    if (el(name).disabled) return;
    const version = ++commandVersion;
    request = { name, version };
    waiting = null;
    feedback(sending[name]);
    applyButtons();
    try {
      const res = await postCommand(name);
      if (version !== commandVersion) return;
      if (!res?.ok) feedback(readable(res?.error) || "로봇이 요청을 받아들이지 않았어요. 현재 상태를 확인해 주세요.", true);
      else if (name === "release") feedback("물건 놓기를 요청했어요. 비상정지는 유지돼요. 주변을 확인한 뒤 ‘정리 시작’을 누르세요.", false, "estop");
      else waiting = { name, accepted: true, at: Date.now() };
    } catch {
      if (version !== commandVersion) return;
      feedback("요청이 전달됐는지 확인하지 못했어요. 연결이 돌아오면 현재 상태를 확인해 주세요.", true);
      setOffline();
    } finally {
      if (version === commandVersion) { request = null; applyButtons(); refresh(); }
    }
  }

  for (const name of ["pause", "resume", "stop", "estop"]) el(name).onclick = () => run(name);
  el("start").onclick = async () => {
    if (lastStatus?.state === "estop") {
      const yes = await askSafety("다시 정리할까요?", "로봇 팔이 다시 움직여요. 주변에 사람이나 장애물이 없는지, 들고 있던 물건은 안전하게 놓았는지 확인해 주세요.", "정리 시작", false);
      if (!yes || !connected || lastStatus?.state !== "estop") return;
    }
    run("start");
  };
  el("release").onclick = async () => {
    const yes = await askSafety("물건을 놓을까요?", "팔은 움직이지 않고 손만 열려요. 들고 있는 물건이 그 자리에서 떨어져요. 아래에 손이나 깨질 물건이 없는지 확인해 주세요.", "물건 놓기");
    if (yes && connected && lastStatus?.state === "estop") run("release");
  };

  setInterval(refresh, 500);
  refresh();
}

/* ---------- 설정 드로어 ---------- */
/* 메인이 상태를 건네주면(update) 잠금과 불러오기를 맞춘다. 저장은 PUT /api/settings.
 * 바꾸고 저장하지 않은 채 닫으려 하면 확인을 받고, 닫으면 저장된 값으로 되돌린다 */
function setupSettings({ el, estop }) {
  const dlg = el("settings");
  const form = el("form");
  let state = null;
  let connected = false;
  let loaded = false;
  let loading = false;
  let saving = false;
  let saved = "";
  let dirty = false;
  let closing = false;
  containFocus(dlg);

  // 물건과 수거함은 유스케이스별 두 묶음으로 보여 준다
  el("bins").innerHTML = GROUPS.map(g => `<tr class="group"><th colspan="2" scope="colgroup">${g.title}</th></tr>` +
    g.objects.map(k => `<tr><td>${OBJECTS[k]}</td><td>${BINS[k]}</td></tr>`).join("")).join("");
  el("objects").innerHTML = GROUPS.map(g => `<div class="check-group"><h3>${g.title}</h3><div class="checks">` +
    g.objects.map(k => `<label class="check"><input type="checkbox" name="obj" value="${k}" disabled><span>${OBJECTS[k]}</span><small>${BINS[k]}</small></label>`).join("") +
    `</div></div>`).join("");

  // 집는 순서 — 앞에 있는 물건부터. 서버가 준 목록에서 모르는 이름은 빼고, 빠진 물건은 기본 순서대로 뒤에 붙인다
  let order = [...DEFAULT_ORDER];
  function normalizeOrder(list) {
    const known = Array.isArray(list) ? list.filter(k => OBJECTS[k]) : [];
    return [...new Set([...known, ...DEFAULT_ORDER])];
  }
  function renderOrder() {
    const on = {};
    for (const box of form.querySelectorAll('input[name="obj"]')) on[box.value] = box.checked;
    el("order").replaceChildren(...order.map((k, i) => {
      const li = document.createElement("li");
      li.dataset.obj = k;
      li.className = on[k] ? "" : "off";
      li.innerHTML = `<span class="order-num">${i + 1}</span>` +
        `<span class="order-name">${OBJECTS[k]}<small>${on[k] ? BINS[k] : "꺼 둔 물건"}</small></span>` +
        `<span class="order-btns">` +
        `<button type="button" class="icon icon-btn up" aria-label="${OBJECTS[k]} 위로" data-edge="${i === 0 ? 1 : 0}"></button>` +
        `<button type="button" class="icon icon-btn down" aria-label="${OBJECTS[k]} 아래로" data-edge="${i === order.length - 1 ? 1 : 0}"></button></span>`;
      return li;
    }));
    lock();
  }
  function move(k, dir) {
    const i = order.indexOf(k), j = i + dir;
    if (i < 0 || j < 0 || j >= order.length) return;
    [order[i], order[j]] = [order[j], order[i]];
    renderOrder();
    touched();
    // 키보드로 옮기는 사람의 초점을 같은 물건에 남긴다. 끝에 닿아 꺼진 버튼이면 반대쪽 버튼으로
    const li = el("order").querySelector(`li[data-obj="${k}"]`);
    const same = li.querySelector(dir < 0 ? ".up" : ".down"), other = li.querySelector(dir < 0 ? ".down" : ".up");
    (same.disabled ? other : same).focus();
  }
  el("order").addEventListener("click", event => {
    const btn = event.target.closest("button");
    if (!btn || btn.disabled) return;
    move(btn.closest("li").dataset.obj, btn.classList.contains("up") ? -1 : 1);
  });
  el("order-reset").onclick = () => { order = [...DEFAULT_ORDER]; renderOrder(); touched(); };

  function fill(s) {
    for (const box of form.querySelectorAll('input[name="obj"]')) box.checked = !!s.objects?.[box.value];
    form.querySelector(`input[name="speed"][value="${s.speed === "slow" ? "slow" : "normal"}"]`).checked = true;
    el("retries").value = String(s.max_retries ?? 1);
    order = normalizeOrder(s.order);
    renderOrder();
  }
  function collect() {
    const objects = {};
    for (const box of form.querySelectorAll('input[name="obj"]')) objects[box.value] = box.checked;
    return { objects, speed: form.querySelector('input[name="speed"]:checked')?.value || "normal", max_retries: Number(el("retries").value), order: [...order] };
  }
  function say(text, kind = "") {
    el("save-msg").textContent = text;
    el("save-msg").className = "save-msg " + kind;
  }
  function lock() {
    let reason = "";
    if (!connected) reason = state === null ? "로봇 상태와 저장된 설정을 확인하고 있어요." : "로봇과 연결이 끊겨 설정을 바꿀 수 없어요. 자동으로 다시 연결할게요.";
    else if (loading || !loaded) reason = "저장된 설정을 불러오고 있어요. 읽기 전에는 바꿀 수 없어요.";
    else if (state === "cleaning") reason = "정리 중에는 설정을 바꿀 수 없어요. 정리가 끝나거나 ‘중지’를 누른 뒤 바꿔 주세요.";
    else if (state === "paused") reason = "일시정지 중에도 설정은 잠겨 있어요. ‘중지’를 누르면 바꿀 수 있어요.";
    else if (!STATES[state]) reason = "로봇 상태를 확인할 수 없어 설정을 잠갔어요.";
    el("locked").textContent = reason;
    el("locked").classList.toggle("show", !!reason);
    for (const input of form.querySelectorAll("input, select")) input.disabled = !!reason || saving;
    for (const btn of form.querySelectorAll(".order button, #order-reset")) btn.disabled = !!reason || saving || btn.dataset.edge === "1";
    el("save").disabled = !!reason || saving || !dirty;
    el("save").textContent = saving ? "저장 중…" : "설정 저장";
    form.setAttribute("aria-busy", String(saving || loading || !loaded));
  }
  function touched() {
    dirty = JSON.stringify(collect()) !== saved;
    say(dirty ? "아직 저장하지 않은 변경이 있어요." : "저장된 설정과 같아요.");
    lock();
  }
  form.addEventListener("change", () => { renderOrder(); touched(); });

  async function load(force = false) {
    if (loading || (loaded && !force)) return;
    loading = true;
    loaded = false;
    say("저장된 설정을 불러오고 있어요.");
    lock();
    try {
      fill(await api("/api/settings"));
      loaded = true;
      saved = JSON.stringify(collect());
      dirty = false;
      say("저장된 설정을 불러왔어요.");
    } catch {
      say("설정을 읽지 못했어요. 자동으로 다시 불러올게요.", "bad");
    } finally { loading = false; lock(); }
  }

  /** 메인의 상태 확인 결과를 받는다. 연결되면 설정도 한 번 불러온다 */
  function update(isConnected, newState) {
    const reconnected = isConnected && !connected;
    connected = isConnected;
    if (isConnected) state = newState;
    else if (state === null) state = "offline";
    if (connected && !dirty && !saving && (!loaded || reconnected)) load(reconnected);
    lock();
  }

  el("save").onclick = async () => {
    if (el("save").disabled) return;
    const draft = collect();
    if (!Object.values(draft.objects).some(Boolean)) {
      say("정리할 물건을 하나 이상 선택해 주세요.", "bad");
      return;
    }
    saving = true;
    lock();
    say("저장하고 있어요.");
    try {
      const res = await api("/api/settings", {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(draft),
      });
      if (!res?.ok) {
        say(readable(res?.error) || "저장하지 못했어요. 로봇이 정리 중인지 확인해 주세요. 바꾼 값은 그대로 있어요.", "bad");
      } else {
        // 성공 응답 뒤 실제 저장값까지 읽고 나서 성공을 표시한다.
        const actual = await api("/api/settings");
        fill(actual);
        saved = JSON.stringify(collect());
        dirty = false;
        say("설정을 저장했어요. 다음 정리부터 적용돼요.", "ok");
      }
    } catch {
      say("저장 여부를 확인하지 못했어요. 연결이 돌아오면 값을 확인하고 다시 저장해 주세요.", "bad");
    } finally { saving = false; lock(); }
  };

  /* 열고 닫기. 닫을 때는 오른쪽으로 미끄러져 나간다 (움직임 줄이기면 바로) */
  function open() {
    if (dlg.open) return;
    // 열 때마다 최신 저장값을 다시 읽는다 (바꾸는 중이 아닐 때만)
    if (loaded && !dirty && !saving && connected) load(true);
    dlg.showModal();
    lock();
  }
  async function close() {
    if (!dlg.open || closing) return;
    if (saving) { say("저장 중이에요. 결과를 확인한 뒤 닫아 주세요."); return; }
    closing = true;
    try {
      if (dirty) {
        const leave = await ask("저장하지 않고 닫을까요?", "바꾼 설정이 아직 저장되지 않았어요. 닫으면 변경한 내용은 사라지고 저장된 설정으로 돌아가요.", "저장하지 않고 닫기");
        if (!leave || !dlg.open) return;
        fill(JSON.parse(saved));
        dirty = false;
        say("저장된 설정으로 되돌렸어요.");
        lock();
      }
      const style = getComputedStyle(dlg);
      const anim = dlg.animate([{ transform: "translateX(0)" }, { transform: "translateX(100%)" }],
        { duration: reducedMotion() ? 0 : parseFloat(style.getPropertyValue("--duration-medium")),
          easing: style.getPropertyValue("--ease-standard").trim(), fill: "forwards" });
      await anim.finished.catch(() => {});
      dlg.close();
      anim.cancel();
      if (location.hash === "#settings") history.replaceState(null, "", location.pathname + location.search);
      el("open-settings").focus({ preventScroll: true });
    } finally { closing = false; }
  }
  el("open-settings").onclick = open;
  el("close-settings").onclick = close;
  dlg.addEventListener("cancel", event => { event.preventDefault(); close(); });   // esc 키
  dlg.addEventListener("click", event => { if (event.target === dlg) close(); }); // 뒤 가림을 눌렀을 때
  el("drawer-estop").onclick = estop;
  // settings.html(예전 주소)에서 넘어오면 바로 열린다
  const openFromHash = () => { if (location.hash === "#settings") open(); };
  window.addEventListener("hashchange", openFromHash);
  openFromHash();
  window.addEventListener("beforeunload", event => {
    if (dirty || saving) { event.preventDefault(); event.returnValue = ""; }
  });
  lock();

  return { update, open, close };
}
