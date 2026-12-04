"""제출 증빙용 점검 도구. --run만 실제 수집·LLM 사용량이 발생합니다."""
import argparse
import json
from pathlib import Path

from settings import (DATA_PATH,CACHE_PATH,CHUNK_SIZE,CHUNK_OVERLAP,TOP_K,
                      get_chroma_client,get_embedding_function,get_openai_client)
from wiki_pipeline import CacheStore,DocumentCollector,split_text
from rag_pipeline import CafeRAG


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--graph',action='store_true')
    parser.add_argument('--stats',action='store_true')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--cafe-id',default='101')
    parser.add_argument('--question',default='이 카페의 공간 특징과 주변 공원을 알려줘.')
    parser.add_argument('--top-k',type=int,default=TOP_K)
    parser.add_argument('--tpo',action='store_true')
    parser.add_argument('--output',default='verification_run.json')
    args=parser.parse_args()
    if args.graph:
        print(CafeRAG(None,None,None,None,[]).graph.get_graph().draw_mermaid())
    if args.stats or args.run:
        cafes=json.loads(DATA_PATH.read_text(encoding='utf-8-sig'))
        db=get_chroma_client();ef=get_embedding_function()
        meta=db.get_collection('cafe_meta',embedding_function=ef)
        wiki=db.get_or_create_collection('cafe_wiki_docs',embedding_function=ef)
        if args.stats:
            expected={c['id'] for c in cafes};actual=set(meta.get(include=[])['ids'])
            wiki_ids={m.get('cafe_id') for m in wiki.get(include=['metadatas'])['metadatas']}
            print(json.dumps({'json_count':len(cafes),'meta_count':meta.count(),'wiki_chunks':wiki.count(),
                'missing_meta_ids':sorted(expected-actual),'extra_meta_ids':sorted(actual-expected),
                'missing_wiki_cafe_ids':sorted(expected-wiki_ids),'extra_wiki_cafe_ids':sorted(wiki_ids-expected),
                'chunk_size':CHUNK_SIZE,'overlap':CHUNK_OVERLAP,'top_k':TOP_K},ensure_ascii=False,indent=2))
        if args.run:
            cafe=next((c for c in cafes if c['id']==args.cafe_id),None)
            if cafe is None:raise ValueError('등록되지 않은 카페 ID입니다.')
            llm=get_openai_client()
            rag=CafeRAG(meta,wiki,llm,DocumentCollector(llm,wiki,CacheStore(CACHE_PATH)),cafes)
            result=rag.run(cafe,args.question,tpo=args.tpo,top_k=args.top_k,progress=print)
            # 전체 프롬프트·키는 결과 파일에 저장하지 않습니다.
            output={k:result[k] for k in ('question','tpo','top_k','answer','sources','elapsed_seconds','retrieval_seconds')}
            output['retrieved_sources']=result['all_sources']
            output['collection']={k:v for k,v in result['collection_result'].items() if k!='documents'}
            output['logs']=result['logs']
            Path(args.output).write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
            print('결과 파일:',args.output)
    if not (args.graph or args.stats or args.run):parser.print_help()


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(f'점검 실패: {type(exc).__name__}. API·색인·연락처 설정을 확인하세요.')
        raise SystemExit(1) from None
