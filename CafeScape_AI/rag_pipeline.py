"""Streamlit과 FastAPI에서 공유하는 retrieve → generate LangGraph."""
import json
import re
import time
from typing import TypedDict

from langgraph.graph import StateGraph, START, END
from prompts import PROMPT_GENERATE_ANSWER, TPO_RULES
from settings import CHAT_MODEL, TOP_K, TPO_MAX_DOCS, TPO_DOC_CHARS

NO_EVIDENCE = '제공된 문서 내용에서는 확인되지 않습니다.'


def cited_sources(answer, sources):
    numbers = set(re.findall(r'\[근거\s+(\d+)\]',answer))
    return [s for s in sources if s['tag'].split()[-1] in numbers]


def validate_answer(answer, sources):
    if not answer or not answer.strip():
        raise ValueError('API가 빈 답변을 반환했습니다.')
    cited = {int(n) for n in re.findall(r'\[근거\s+(\d+)\]',answer)}
    allowed = {int(s['tag'].split()[-1]) for s in sources}
    if cited-allowed:
        raise ValueError('답변에 제공되지 않은 근거 번호가 포함되어 있습니다.')
    if not cited and not any(x in answer for x in ('확인되지 않','확인할 수 없','확인 불가','근거가 없')):
        raise ValueError('근거 인용 없는 답변이 반환되었습니다. 다시 질문해 주세요.')
    return answer


class RAGState(TypedDict, total=False):
    cafe: dict
    question: str
    tpo: bool
    top_k: int
    progress: object
    logs: list
    all_sources: list
    sources: list
    answer: str
    collection_result: dict
    elapsed_seconds: float
    retrieval_seconds: float


class CafeRAG:
    def __init__(self, meta, wiki, llm, collector, cafes):
        self.meta, self.wiki, self.llm = meta, wiki, llm
        self.collector, self.cafes = collector, cafes
        graph = StateGraph(RAGState)
        graph.add_node('retrieve',self.retrieve)
        graph.add_node('generate',self.generate)
        graph.add_edge(START,'retrieve')
        graph.add_edge('retrieve','generate')
        graph.add_edge('generate',END)
        self.graph = graph.compile()

    def retrieve(self, state):
        start = time.perf_counter()
        cafe, question = state['cafe'],state['question']
        logs = []
        def emit(message):
            logs.append(message)
            if state.get('progress'):
                state['progress'](message)
        # 두 컬렉션의 메타 근거와 외부 문서를 실제로 병합합니다.
        meta = self.meta.get(ids=[cafe['id']],include=['documents','metadatas'])
        if not meta['ids']:
            raise ValueError('선택 카페의 메타 색인이 없습니다. index_cafe_meta.py를 실행하세요.')
        result = self.collector.ensure(cafe,question,emit)
        sources, seen = [],set()
        def add(text,title,url,source_type):
            if not text or text in seen:
                return
            seen.add(text)
            sources.append({'tag':f'근거 {len(sources)+1}','title':title,
                            'url':url or '', 'text':text, 'source_type':source_type})
        # 지역 위키 URL을 매장 등록 정보의 검증된 원출처로 표시하지 않음.
        add(meta['documents'][0],f"{cafe['name']} 등록 데이터",'','카페 등록 데이터')
        emit('메타 근거 1건 · 위키 근거 검색 중')
        active_keys = result.get('doc_keys', [])
        if active_keys:
            where = {'$and': [{'cafe_id':cafe['id']}, {'doc_key':{'$in':active_keys}}]}
            available = self.wiki.get(where=where,include=['metadatas'])
            if available['ids']:
                found = self.wiki.query(query_texts=[question],
                    n_results=min(state.get('top_k',TOP_K),len(available['ids'])),
                    where=where,include=['documents','metadatas'])
                for text,metadata in zip(found['documents'][0],found['metadatas'][0]):
                    m = metadata or {}
                    add(text,m.get('doc_title','지역 문서'),m.get('source_url',''),
                        m.get('source_type','외부 배경 문서'))
        if state.get('tpo'):
            self.add_regional(cafe,add,active_keys)
        emit(f'검색 근거 {len(sources)}건 확보 · 답변 생성 중')
        return {'all_sources':sources,'logs':logs,'collection_result':result,
                'retrieval_seconds':round(time.perf_counter()-start,3)}

    def add_regional(self, cafe, add, active_keys):
        # 기존 지역 탐방 보충: 동일 region 문자열의 카페에 연결된 위키 문서.
        regional = [c['id'] for c in self.cafes if c.get('region')==cafe.get('region')]
        if not regional:
            return
        where = {'cafe_id':regional[0]} if len(regional)==1 else {'cafe_id':{'$in':regional}}
        docs = self.wiki.get(where=where,include=['documents','metadatas'])
        grouped = {}
        for text,meta in zip(docs['documents'],docs['metadatas']):
            m = meta or {}
            if m.get('cafe_id') == cafe['id'] and m.get('doc_key') not in active_keys:
                continue
            if not text or '위키백과' not in m.get('source_type',''):
                continue
            key = m.get('doc_title','')
            group = grouped.setdefault(key,{'url':m.get('source_url',''),'chunks':{}})
            group['chunks'].setdefault(text,m.get('chunk_seq',0))
        # 검색 순위가 아닌 저장 문서의 제목 순으로 제한하는 보충 경로.
        for title in sorted(grouped)[:TPO_MAX_DOCS]:
            g = grouped[title]
            text = '\n\n'.join(t for t,_ in sorted(g['chunks'].items(),key=lambda x:x[1]))[:TPO_DOC_CHARS]
            add(text,title,g['url'],'같은 지역 위키백과 배경 문서')

    def generate(self, state):
        sources = state['all_sources']
        context = '\n\n'.join(f"[{s['tag']}] [{s['source_type']}] {s['title']}\n{s['text']}" for s in sources)
        extra = ''
        if state.get('tpo'):
            extra = TPO_RULES + '\n같은 지역 문서의 개별 명소도 검토하되 거리·동선·운영 여부를 추측하지 마세요.'
        response = self.llm.chat.completions.create(model=CHAT_MODEL,
            messages=[{'role':'system','content':PROMPT_GENERATE_ANSWER.format(extra_rules=extra,context=context)},
                      {'role':'user','content':f"대상 카페: {state['cafe']['name']}\n질문: {state['question']}"}],
            temperature=0)
        answer = validate_answer(response.choices[0].message.content,sources)
        used = cited_sources(answer,sources)
        if not used:
            # 인용이 없는 미확인 답변은 고정 안내로 정규화하여 부가 추측을 남기지 않음.
            answer = NO_EVIDENCE
        return {'answer':answer,'sources':used}

    def run(self,cafe,question,tpo=False,top_k=TOP_K,progress=None):
        if not question.strip() or not isinstance(top_k,int) or top_k<1 or top_k>20:
            raise ValueError('질문과 TOP_K(1~20)를 확인하세요.')
        start = time.perf_counter()
        result = self.graph.invoke({'cafe':cafe,'question':question.strip(),
            'tpo':tpo,'top_k':top_k,'progress':progress})
        result['elapsed_seconds'] = round(time.perf_counter()-start,3)
        # 상태에 포함된 콜백은 외부 응답·로그에 노출하지 않습니다.
        result.pop('progress',None)
        return result
