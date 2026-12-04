#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_llm.py — 명세서 2.7 '도구 연결 확인' 증빙
  (1) LLM API를 한 번 호출하여 응답을 받는다 (API 키, 접속 주소, 환경변수 로딩)
  (2) Tool 명세를 함께 넘겼을 때 LLM이 Tool 호출을 선택하는지 확인한다

.env
  OPENAI_API_KEY=...      # SSAFY GMS 키 또는 OpenAI 키
  OPENAI_BASE_URL=...     # GMS 사용 시 GMS 안내의 접속 주소. OpenAI 직접 사용 시 비워 둠
  LLM_MODEL=gpt-4o-mini   # 사용할 모델명

실행:  pip install openai python-dotenv  →  python verify_llm.py
출력:  표준출력 + verify_llm_output.txt
"""
import os, sys, json, time
from dotenv import load_dotenv
load_dotenv()

try:
    from openai import OpenAI
except ImportError:
    sys.exit("pip install openai python-dotenv")

_buf = []
def out(s=""):
    print(s); _buf.append(str(s))

KEY = os.environ.get("OPENAI_API_KEY", "")
BASE = os.environ.get("OPENAI_BASE_URL") or None
MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
mask = lambda v: "(설정됨)" if v else "(미설정)"  # 키 조각도 출력하지 않음

TOOLS = [
    {"type": "function", "function": {
        "name": "search_saving_products",
        "description": "사용자가 저축 목표 달성이나 예금·적금 상품 조회를 요청해 후보 상품 목록과 금리가 필요할 때 사용한다.",
        "parameters": {"type": "object", "properties": {
            "product_type": {"type": "string", "enum": ["saving", "deposit"], "description": "적금이면 saving, 정기예금이면 deposit"}},
            "required": ["product_type"]}}},
    {"type": "function", "function": {
        "name": "search_bank_branches",
        "description": "사용자가 지역을 말하고 은행 영업점 방문 상담을 원할 때, 그 지역의 은행 지점을 찾는다.",
        "parameters": {"type": "object", "properties": {
            "region": {"type": "string"}, "bank_name": {"type": "string"}},
            "required": ["region", "bank_name"]}}},
    {"type": "function", "function": {
        "name": "check_business_day",
        "description": "사용자가 영업점 방문 희망 날짜를 지정했을 때 그 날이 영업일(평일·비공휴일)인지 확인한다.",
        "parameters": {"type": "object", "properties": {
            "plan_date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["plan_date"]}}},
]
SYSTEM = "너는 목표 금액 저축 플래너다. 오늘은 2026-11-18이다. 필요한 경우에만 도구를 호출한다."

def main():
    out("=" * 70); out("SavePlan AI — LLM 도구 연결 확인 (명세서 2.7)"); out("=" * 70)
    out(f"OPENAI_API_KEY : {mask(KEY)}")
    out(f"OPENAI_BASE_URL: {BASE or '(기본 OpenAI)'}")
    out(f"LLM_MODEL      : {MODEL}")
    if not KEY:
        out("[FAIL] OPENAI_API_KEY 미설정"); return
    client = OpenAI(api_key=KEY, base_url=BASE)

    out(); out("-- 1. 단순 호출 (키·접속 주소·환경변수 로딩 확인)")
    try:
        t0 = time.time()
        r = client.chat.completions.create(model=MODEL, messages=[
            {"role": "user", "content": "한 문장으로 자기소개 해줘."}])
        out(f"  [OK] {int((time.time()-t0)*1000)}ms  응답: {r.choices[0].message.content.strip()[:120]}")
    except Exception as e:
        out(f"  [FAIL] {type(e).__name__}: {str(e)[:200]}"); return

    cases = [
        ("Tool 필요 (대표 요청 1)", "2년 안에 1,200만원 모으고 싶어. 월 50만까지 가능해. 판교에서 11월 21일 오후에 상담받을래", True),
        ("Tool 불필요 (대표 요청 5)", "적금이랑 예금이 뭐가 달라?", False),
    ]
    out(); out("-- 2. Tool 명세 전달 시 Tool 선택 여부")
    passed = 0
    for label, msg, expect in cases:
        try:
            r = client.chat.completions.create(model=MODEL, tools=TOOLS, messages=[
                {"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}])
            calls = r.choices[0].message.tool_calls or []
            chose = bool(calls)
            ok = chose == expect
            passed += ok
            out(f"  [{'OK' if ok else 'CHECK'}] {label}")
            out(f"     요청 : {msg}")
            out(f"     기대 : {'Tool 호출' if expect else 'Tool 호출 없음'}  →  실제: {'Tool 호출' if chose else 'Tool 호출 없음'}")
            for c in calls:
                out(f"       - {c.function.name}({c.function.arguments})")
            if not calls:
                out(f"       응답: {(r.choices[0].message.content or '').strip()[:120]}")
        except Exception as e:
            out(f"  [FAIL] {label}: {type(e).__name__}: {str(e)[:200]}")
    out(); out(f"판정: {passed}/{len(cases)} — {'도구 연결 확인 통과' if passed == len(cases) else '결과 확인 필요'}")
    out("※ 키 원문은 출력하지 않음 (NF3001/NF3002)")

if __name__ == "__main__":
    try:
        main()
    finally:
        open("verify_llm_output.txt", "w", encoding="utf-8").write("\n".join(_buf) + "\n")
        print("\n[저장 완료] verify_llm_output.txt")
