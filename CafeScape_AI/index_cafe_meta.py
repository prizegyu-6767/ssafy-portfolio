import json
import requests
from settings import DATA_PATH, get_embedding_function, get_chroma_client

def main():
    emb_fn = get_embedding_function()
    client = get_chroma_client()
    collection = client.get_or_create_collection(name="cafe_meta", embedding_function=emb_fn)

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        cafes = json.load(f)

    documents, metadatas, ids = [], [], []
    for cafe in cafes:
        doc_text = (
            f"[카페명] {cafe['name']} ({cafe['english_name']})\n"
            f"[지역/위치] {cafe['region']}\n"
            f"[설립연도] {cafe['established_year']}년\n"
            f"[테마] {', '.join(cafe['themes'])}\n"
            f"[대표메뉴] {cafe['signature_menu']}\n"
            f"[공간특징] {cafe['spatial_features']}\n"
            f"[상세소개] {cafe['overview']}"
        )
        documents.append(doc_text)
        ids.append(cafe["id"])
        metadatas.append({"cafe_id": cafe["id"], "name": cafe["name"], "region": cafe["region"], "url": cafe["url"]})

    collection.upsert(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ cafe_meta 컬렉션 색인 완료! 총 청크 수: {collection.count()}건")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"실행 실패: {type(exc).__name__}. python check_api.py로 연결을 확인하세요. DB 오류라면 분석 보고서의 재색인 절차를 확인하세요.")
        raise SystemExit(1) from None
