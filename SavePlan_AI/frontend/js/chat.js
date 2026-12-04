// 대화 화면: /api/chat 결과를 채팅, 후보 카드, 실행 과정 타임라인으로 보여준다.
const sessionId = sessionStorage.getItem("sid") || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
sessionStorage.setItem("sid", sessionId);

const $messages = document.getElementById("messages");
const $timeline = document.getElementById("timeline");
const $chips = document.getElementById("chips");
const $input = document.getElementById("input");
const $send = document.getElementById("send");
let lastConditions = {};
let lastDcls = null;
let lastBiz = null;

const NODE_LABEL = { analyze: "요청 분석", clarify: "조건 확인", plan: "계획 수립", execute: "Tool 실행",
                     judge: "제약 판단", replan: "재계획", respond: "응답 생성" };
const STRATEGY_LABEL = { extend_term: "기간 확장", required_monthly: "필요 월 납입액 역산", achievable_goal: "달성 가능 금액 역산" };

showHealthBanner();

function addMsg(kind, text) {
  const m = el("div", { class: "msg " + kind }, text);
  $messages.append(m);
  $messages.scrollTop = $messages.scrollHeight;
  return m;
}

function renderChips(c) {
  $chips.replaceChildren();
  const items = [];
  if (c.goal_amount) items.push("목표 " + won(c.goal_amount));
  if (c.save_trm) items.push("기간 " + c.save_trm + "개월");
  if (c.monthly_capacity) items.push("월 여력 " + won(c.monthly_capacity));
  if (c.region) items.push("지역 " + c.region);
  if (c.plan_date) items.push("방문 " + c.plan_date + (c.start_time ? " " + c.start_time : ""));
  if (c.product_type) items.push(c.product_type === "deposit" ? "정기예금" : "적금");
  items.forEach((t) => $chips.append(el("span", { class: "chip" }, t)));
}

function renderTimeline(data) {
  $timeline.replaceChildren();
  const rows = [];
  (data.steps || []).forEach((s) => rows.push({ seq: s.seq, s }));
  (data.tool_calls || []).forEach((t) => rows.push({ seq: t.seq, t }));
  rows.sort((a, b) => a.seq - b.seq);
  for (const r of rows) {
    if (r.s) {
      const s = r.s;
      if (s.kind === "replan") {
        $timeline.append(el("li", { class: "replan" }, `🔄 재계획 ${s.attempt}회차`, el("small", {}, STRATEGY_LABEL[s.strategy] || s.strategy)));
      } else if (s.kind === "node") {
        $timeline.append(el("li", {}, `✅ ${NODE_LABEL[s.node] || s.node}`, el("small", {}, `${s.elapsed_ms ?? 0}ms`)));
      } else if (s.kind === "decision") {
        $timeline.append(el("li", {}, `🧭 판단: ${s.decision}`, el("small", {}, s.reason || "")));
      } else if (s.kind === "error") {
        $timeline.append(el("li", { class: "fail" }, `❌ 오류 ${s.code}`));
      }
    } else {
      const t = r.t;
      const count = t.result_count === null || t.result_count === undefined ? "" : `${t.result_count}건 `;
      const detail = t.ok ? `${count}${t.cached ? "(캐시, 외부호출 없음) " : ""}${t.elapsed_ms ?? 0}ms`
                          : `${t.error_code} (${t.elapsed_ms ?? 0}ms)`;
      $timeline.append(el("li", { class: t.ok ? "" : "fail" }, `${t.ok ? "✅" : "❌"} ${t.tool}`, el("small", {}, detail)));
    }
  }
  if (!rows.length) $timeline.append(el("li", { class: "empty" }, "실행된 단계가 없습니다."));
}

function showPending() {
  $timeline.replaceChildren(el("li", {}, el("span", { class: "spinner" }), "처리 중… 응답을 만들고 있습니다."));
}

function card(c, data, isAlt = false) {
  const kids = [el("h3", {}, `${isAlt ? "🔧 " : ""}${c.kor_co_nm} ${c.fin_prdt_nm}`)];
  if (isAlt) kids.push(el("div", { class: "note" }, `월 납입액을 ${won(c.monthly)}으로 늘린 조정안입니다 (요청하신 월 여력보다 큽니다).`));
  const rtype = c.rate_type === "M" ? "월복리" : "단리";
  kids.push(el("div", {}, `기본금리 ${Number(c.intr_rate)}% (${rtype}) · ${c.save_trm}개월` + (c.monthly ? ` · 월 ${won(c.monthly)}` : "")));
  if (c.after_tax_total) {
    kids.push(el("div", { class: "money" }, `세후 약 ${won(c.after_tax_total)}`));
    kids.push(el("div", { class: "orig" }, `원금 ${won(c.principal)} + 세후이자 약 ${won(c.interest_after_tax)} (기본금리 기준, 공시 ${c.dcls_month})`));
  }
  if (c.intr_rate2 && Number(c.intr_rate2) > Number(c.intr_rate)) {
    kids.push(el("div", { class: "note" }, `최고 우대금리 ${Number(c.intr_rate2)}%는 우대조건을 모두 충족할 때만 적용되어 계산에 넣지 않았습니다.` +
      (c.max_after_tax_total ? `\n(모두 충족 시 최대 약 ${won(c.max_after_tax_total)})` : "")));
  }
  if (c.join_warning) kids.push(el("div", { class: "note" }, c.join_warning));
  kids.push(el("div", { class: "orig" }, `가입방법: ${c.join_way || "미공시"} | ` + (c.limit_verified ? `월 납입 한도 ${won(c.max_limit)}` : "한도 미공시, 창구 확인 필요")));
  if (c.branch) {
    const b = c.branch;
    const link = b.place_url ? el("a", { href: b.place_url, target: "_blank", rel: "noopener" }, "카카오맵") : null;
    kids.push(el("div", {}, `📍 ${b.place_name} · ${b.road_address_name}`, b.phone ? ` · ${b.phone_label} ${b.phone}` : "", " ", link));
  } else if (c.branch_error) {
    kids.push(el("div", { class: "orig" }, `📍 ${c.branch_error}`));
  }
  if (c.monthly) {
    kids.push(el("button", { class: "ghost", onclick: () => openSave(c, data) }, isAlt ? "이 조정안 저장" : "이 계획 저장"));
  }
  return el("div", { class: "card" }, kids);
}

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $input.value.trim();
  if (!text) return;
  addMsg("user", text);
  $input.value = "";
  $send.disabled = true;
  showPending();
  try {
    const { data } = await api("/api/chat", { method: "POST", body: { session_id: sessionId, message: text } });
    addMsg("bot", data.reply);
    if (data.candidates && data.candidates.length) {
      $messages.append(el("div", { class: "cards" }, data.candidates.slice(0, 3).map((c) => card(c, data))));
    } else if (data.alternatives && data.alternatives.length) {
      // 조건 그대로는 0건 -> 재계획으로 찾은 조정안(월 납입액을 올린 계획)을 저장 가능한 카드로 보여준다
      $messages.append(el("div", { class: "cards" },
        el("div", { class: "alt-title" }, "🔧 조정안 — 월 납입액을 늘리면 목표를 달성할 수 있는 상품"),
        data.alternatives.slice(0, 3).map((c) => card(c, data, true))));
    }
    $messages.scrollTop = $messages.scrollHeight;
    lastConditions = data.conditions || {};
    lastDcls = data.dcls_month;
    lastBiz = data.business_day;
    renderChips(lastConditions);
    renderTimeline(data);
  } catch (err) {
    addMsg("err", err.message);
    $timeline.replaceChildren(el("li", { class: "fail" }, "❌ " + err.message));
  } finally {
    $send.disabled = false;
    $input.focus();
  }
});

// ---- 계획 저장 ----
const dlg = document.getElementById("save-dialog");
let pending = null;
function openSave(c, data) {
  pending = c;
  document.getElementById("save-summary").textContent = `${c.kor_co_nm} ${c.fin_prdt_nm} · 월 ${won(c.monthly)} · ${c.save_trm}개월`;
  document.getElementById("s-date").value = (data.conditions || {}).plan_date || "";
  const st = (data.conditions || {}).start_time || "";
  document.getElementById("s-start").value = st;
  document.getElementById("s-end").value = st ? addHour(st) : "";
  dlg.showModal();
}
function addHour(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return String(Math.min(h + 1, 23)).padStart(2, "0") + ":" + String(m).padStart(2, "0");
}
document.getElementById("s-cancel").addEventListener("click", () => dlg.close());
document.getElementById("save-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const c = pending;
  const body = {
    goal_amount: lastConditions.goal_amount || c.after_tax_total, save_trm: c.save_trm, monthly_amount: c.monthly,
    fin_co_no: c.fin_co_no, fin_prdt_cd: c.fin_prdt_cd, bank_name: c.kor_co_nm, product_name: c.fin_prdt_nm,
    applied_intr_rate: Number(c.intr_rate), max_intr_rate: c.intr_rate2 ? Number(c.intr_rate2) : null,
    rate_type: c.rate_type, rsrv_type: c.rsrv_type, dcls_month: c.dcls_month || lastDcls || "", join_way: c.join_way,
    expected_after_tax_total: c.after_tax_total,
    plan_date: document.getElementById("s-date").value,
    start_time: document.getElementById("s-start").value || null,
    end_time: document.getElementById("s-end").value || null,
    // 카카오 지점 정보는 저장하지 않는다(카카오맵 이용 정책). 사용자가 말한 지역만 보내고,
    // 지점은 '저장한 계획' 화면에서 그때그때 다시 조회한다.
    region: lastConditions.region || null,
  };
  try {
    const { data } = await api("/api/plans", { method: "POST", body });
    dlg.close();
    const warns = [data.conflict_warning && data.conflict_warning.message, data.business_day_warning && data.business_day_warning.message].filter(Boolean);
    addMsg("bot", `계획을 저장했습니다 (번호 ${data.plan_id}).` + (warns.length ? "\n⚠️ " + warns.join("\n⚠️ ") : "") + "\n'저장한 계획' 메뉴에서 확인·수정할 수 있습니다.");
  } catch (err) {
    addMsg("err", err.message);
  }
});
