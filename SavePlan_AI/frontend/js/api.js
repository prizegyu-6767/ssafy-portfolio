// 백엔드 호출은 전부 여기 fetch 래퍼 하나로 모은다. (카카오 등 외부 API는 프론트에서 직접 부르지 않는다)
const API_BASE = "";   // 같은 서버(FastAPI)가 프론트를 서빙한다

async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(API_BASE + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
  } catch (e) {
    throw new Error("서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인해 주세요.");
  }
  let json = null;
  try { json = await res.json(); } catch (e) { /* 본문 없음 */ }
  if (!res.ok || !json || json.ok === false) {
    // 사용자에게는 서버가 준 안내 문구만 보여준다 (스택 트레이스·키는 서버에서 이미 제거됨)
    throw new Error((json && json.error && json.error.message) || "요청을 처리하지 못했습니다.");
  }
  return json;
}

const won = (n) => (n === null || n === undefined ? "-" : Number(n).toLocaleString("ko-KR") + "원");

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined) continue;
    node.append(c.nodeType ? c : document.createTextNode(String(c)));   // textContent 방식: HTML 주입 방지
  }
  return node;
}

async function showHealthBanner() {
  const box = document.getElementById("banner");
  if (!box) return;
  try {
    const { data } = await api("/api/health");
    const names = { fss: "금융감독원", kakao: "카카오 로컬", holiday: "특일 정보" };
    const missing = Object.entries(data.api_keys).filter(([, ok]) => !ok).map(([k]) => names[k]);
    if (missing.length) {
      box.textContent = `⚠️ API 키가 설정되지 않았습니다 (${missing.join(", ")}). .env 파일을 확인하고 서버를 다시 시작해 주세요.`;
      box.hidden = false;
    }
  } catch (e) {
    box.textContent = "⚠️ " + e.message;
    box.hidden = false;
  }
}
