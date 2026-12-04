// 계획 관리 화면: 목록(날짜순) · 상세 · 수정 · 삭제. 수정·삭제 후 목록을 즉시 다시 불러온다.
const $root = document.getElementById("list-root");
const $toast = document.getElementById("toast");
let openId = null;

showHealthBanner();

function toast(msg, ok = false) {
  $toast.className = "toast" + (ok ? " ok" : "");
  $toast.textContent = msg;
  $toast.hidden = !msg;
}

// 같은 날짜에 시간이 겹치는 계획 찾기 (화면 배지용)
function overlapsOf(p, all) {
  if (!p.start_time || !p.end_time) return [];
  return all.filter((q) => q.plan_id !== p.plan_id && q.plan_date === p.plan_date && q.start_time && q.end_time
    && q.start_time < p.end_time && q.end_time > p.start_time);
}

async function load() {
  try {
    const { data } = await api("/api/plans");
    render(data.plans);
  } catch (e) {
    $root.replaceChildren(el("div", { class: "toast" }, e.message));
  }
}

function render(plans) {
  if (!plans.length) {
    $root.replaceChildren(el("div", { class: "empty" }, "저장한 계획이 없습니다. 대화 화면에서 상품을 조회한 뒤 '이 계획 저장'을 눌러 보세요."));
    return;
  }
  const tbody = el("tbody");
  for (const p of plans) {
    const ov = overlapsOf(p, plans);
    const when = p.plan_date + (p.start_time ? ` ${p.start_time}~${p.end_time || ""}` : "");
    tbody.append(el("tr", { class: "row", onclick: () => { openId = openId === p.plan_id ? null : p.plan_id; render(plans); } },
      el("td", {}, when, ov.length ? el("span", { class: "badge" }, "⚠️ 시간 겹침") : null),
      el("td", {}, `${p.bank_name} ${p.product_name}`),
      el("td", {}, `월 ${won(p.monthly_amount)} × ${p.save_trm}개월`),
      el("td", {}, `세후 약 ${won(p.expected_after_tax_total)}`),
      el("td", {}, p.region || "-")));
    if (openId === p.plan_id) tbody.append(el("tr", {}, el("td", { colspan: 5, class: "detail" }, detail(p, ov))));
  }
  $root.replaceChildren(el("table", {},
    el("thead", {}, el("tr", {}, ["방문 일시", "상품", "납입", "예상 수령액(세후)", "방문 지역"].map((h) => el("th", {}, h)))), tbody));
}

function detail(p, ov) {
  const dl = el("dl", {},
    el("dt", {}, "목표 금액"), el("dd", {}, won(p.goal_amount)),
    el("dt", {}, "적용 금리"), el("dd", {}, `기본금리 ${p.applied_intr_rate}% (${p.rate_type === "M" ? "월복리" : "단리"})` + (p.max_intr_rate ? ` / 최고우대 ${p.max_intr_rate}% (참고)` : "")),
    el("dt", {}, "공시 기준월"), el("dd", {}, p.dcls_month),
    el("dt", {}, "가입방법"), el("dd", {}, p.join_way || "미공시"),
    el("dt", {}, "방문 지역"), el("dd", {}, p.region || "-"),
    el("dt", {}, "저장 일시"), el("dd", {}, p.created_at + (p.updated_at ? ` (수정 ${p.updated_at})` : "")));
  const f = {
    monthly_amount: el("input", { type: "number", min: 0, value: p.monthly_amount }),
    plan_date: el("input", { type: "date", value: p.plan_date }),
    start_time: el("input", { type: "time", value: p.start_time || "" }),
    end_time: el("input", { type: "time", value: p.end_time || "" }),
    region: el("input", { type: "text", value: p.region || "", maxlength: 50, placeholder: "예) 판교" }),
  };
  const form = el("div", { class: "editform" },
    el("label", {}, "월 납입액(원)", f.monthly_amount), el("label", {}, "날짜", f.plan_date),
    el("label", {}, "시작", f.start_time), el("label", {}, "종료", f.end_time), el("label", {}, "방문 지역", f.region));
  const save = el("button", { onclick: async (e) => {
    e.stopPropagation();
    const body = {
      monthly_amount: Number(f.monthly_amount.value), plan_date: f.plan_date.value,
      start_time: f.start_time.value || null, end_time: f.end_time.value || null, region: f.region.value.trim() || null,
    };
    try {
      const { data } = await api(`/api/plans/${p.plan_id}`, { method: "PUT", body });
      const warns = [data.conflict_warning && data.conflict_warning.message, data.business_day_warning && data.business_day_warning.message].filter(Boolean);
      toast("수정했습니다." + (warns.length ? "\n⚠️ " + warns.join("\n⚠️ ") : ""), !warns.length);
      await load();
    } catch (err) { toast(err.message); }
  } }, "수정 저장");
  const del = el("button", { class: "danger", onclick: async (e) => {
    e.stopPropagation();
    if (!confirm("이 계획을 삭제할까요?")) return;
    try { await api(`/api/plans/${p.plan_id}`, { method: "DELETE" }); openId = null; toast("삭제했습니다.", true); await load(); }
    catch (err) { toast(err.message); }
  } }, "삭제");
  return el("div", { onclick: (e) => e.stopPropagation() },
    ov.length ? el("div", { class: "toast" }, `⚠️ 같은 날짜에 시간이 겹치는 계획이 ${ov.length}건 있습니다.`) : null,
    dl, branchBox(p), form, el("div", { style: "display:flex;gap:8px" }, save, del));
}

// 지점은 저장하지 않고, 버튼을 누를 때마다 카카오에서 실시간으로 조회해 보여주기만 한다 (카카오맵 이용 정책)
function branchBox(p) {
  const out = el("div", { class: "branches" });
  const btn = el("button", { class: "ghost", onclick: async (e) => {
    e.stopPropagation();
    out.replaceChildren(el("small", {}, "지점을 찾는 중…"));
    try {
      const { data } = await api(`/api/plans/${p.plan_id}/branches`);
      out.replaceChildren(el("small", {}, data.source),
        el("ul", {}, data.branches.map((b) => el("li", {},
          `${b.place_name} · ${b.road_address_name || "-"}` + (b.phone ? ` · ${b.phone_label} ${b.phone}` : "") + " ",
          b.place_url ? el("a", { href: b.place_url, target: "_blank", rel: "noopener" }, "카카오맵") : null))));
    } catch (err) { out.replaceChildren(el("small", {}, "📍 " + err.message)); }
  } }, `📍 ${p.region || "지역"} 근처 ${p.bank_name} 지점 찾기`);
  return el("div", { style: "margin:8px 0" }, btn, out);
}

load();
