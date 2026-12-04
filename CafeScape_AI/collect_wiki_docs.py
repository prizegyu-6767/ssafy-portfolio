"""동적 수집과 같은 파이프라인으로 사전 색인. 실제 API 사용량이 발생합니다."""
import argparse
import json
from wiki_pipeline import DocumentCollector, CacheStore, split_text
from settings import (DATA_PATH,CACHE_PATH,get_embedding_function,
                      get_chroma_client,get_openai_client)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cafe-id',help='미지정 시 전체 카페 수집')
    parser.add_argument('--question',default='카페 공간과 지역 역사 및 공원·관광 명소를 알려줘.')
    args=parser.parse_args()
    cafes=json.loads(DATA_PATH.read_text(encoding='utf-8-sig'))
    selected=[c for c in cafes if not args.cafe_id or c['id']==args.cafe_id]
    if not selected:
        raise ValueError('등록되지 않은 카페 ID입니다.')
    db=get_chroma_client()
    col=db.get_or_create_collection('cafe_wiki_docs',embedding_function=get_embedding_function())
    collector=DocumentCollector(get_openai_client(),col,CacheStore(CACHE_PATH))
    for cafe in selected:
        print(f"\n[{cafe['id']}] {cafe['name']}")
        result=collector.ensure(cafe,args.question,print)
        print(f"캐시: {result['cache_hit']} | 대상 청크: {result['indexed_chunks']} | 전체: {col.count()}")


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(f'수집 실패: {type(exc).__name__}. API·WIKI_CONTACT·네트워크 설정을 확인하세요.')
        raise SystemExit(1) from None
