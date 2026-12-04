"""실제 키로 Tool 4개를 한 번씩 호출해 본다. 키 값은 출력하지 않는다.

실행: python -m scripts.try_tools
"""
import json

from dotenv import load_dotenv

load_dotenv()

from backend.tools.registry import call_tool  # noqa: E402

SID = "try"


def show(label: str, res: dict) -> None:
    summary = res["error"] if not res["ok"] else {k: v for k, v in res["data"].items() if k != "products"}
    print(f"[{'OK' if res['ok'] else 'FAIL'}] {label} meta={res['meta']}")
    print("   ", json.dumps(summary, ensure_ascii=False)[:300])


r = call_tool("search_saving_products", {"product_type": "saving"}, SID)
show("search_saving_products", r)
first = r["data"]["products"][0] if r["ok"] else None
if first:
    show("get_product_detail", call_tool("get_product_detail", {
        "product_type": "saving", "fin_co_no": first["fin_co_no"],
        "fin_prdt_cd": first["fin_prdt_cd"], "save_trm": 24}, SID))
show("search_bank_branches", call_tool("search_bank_branches", {"region": "판교", "bank_name": "국민은행"}, SID))
show("check_business_day(토요일)", call_tool("check_business_day", {"plan_date": "2026-11-21"}, SID))
show("search_bank_branches(결과없음)", call_tool("search_bank_branches", {"region": "존재하지않는지역12345", "bank_name": "은행"}, SID))
