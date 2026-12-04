"""질문 기반 검색어 추출·후보 선별·문서 수집·디스크 캐시·멱등 색인."""
import hashlib
from contextlib import contextmanager
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

from prompts import PROMPT_SEARCH_KEYWORD, PROMPT_FILTER_CANDIDATES
from settings import (CHAT_MODEL, CHUNK_SIZE, CHUNK_OVERLAP, CACHE_TTL_SECONDS,
                      WIKI_CONTACT, WIKI_INTERVAL)

_LOCK = threading.RLock()
_HTTP_LOCK = threading.Lock()
_LAST_REQUEST = 0.0


def split_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError('0 <= overlap < chunk_size 조건을 만족해야 합니다.')
    return [text[i:i+chunk_size] for i in range(0, len(text), chunk_size-overlap)]


def json_list(text, limit):
    text = text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    value = json.loads(text)
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError('프롬프트 응답이 JSON 문자열 배열이 아닙니다.')
    return list(dict.fromkeys(x.strip() for x in value))[:limit]


class CacheStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, saved REAL NOT NULL)')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(str(self.path), timeout=30)
        try:
            # Connection context commits/rolls back; explicit close releases Windows handles.
            with db:
                yield db
        finally:
            db.close()

    def get(self, key):
        with self.connect() as db:
            row = db.execute('SELECT value,saved FROM cache WHERE key=?', (key,)).fetchone()
        if not row or time.time()-row[1] > CACHE_TTL_SECONDS:
            return None
        return json.loads(row[0])

    def put(self, key, value):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)',
                       (key, json.dumps(value, ensure_ascii=False), time.time()))


class WikiProvider:
    def __init__(self, contact=WIKI_CONTACT):
        # 캐시를 읽을 때에는 연락처나 외부 통신이 필요하지 않습니다.
        self.contact = contact
        self.session = None

    def request(self, **params):
        global _LAST_REQUEST
        if not self.contact or '@' not in self.contact or 'example.' in self.contact:
            raise ValueError('.env에 실제 연락 가능한 영문 이메일 WIKI_CONTACT를 설정하세요.')
        self.contact.encode('ascii')
        if self.session is None:
            import requests
            from requests.adapters import HTTPAdapter
            from urllib3.util.retry import Retry
            self.session = requests.Session()
            retry = Retry(total=3, backoff_factor=1, status_forcelist=[429,500,502,503,504],
                          allowed_methods=['GET'], respect_retry_after_header=True)
            self.session.mount('https://', HTTPAdapter(max_retries=retry))
            self.session.headers.update({'User-Agent': f'CafeScapeAI/2.0 ({self.contact})'})
        # HTTP 호출의 시작 간격은 프로세스 안에서 직렬화합니다.
        with _HTTP_LOCK:
            time.sleep(max(0, WIKI_INTERVAL - (time.monotonic()-_LAST_REQUEST)))
            _LAST_REQUEST = time.monotonic()
            response = self.session.get('https://ko.wikipedia.org/w/api.php',
                params={'action':'query','format':'json','formatversion':2,**params}, timeout=(10,30))
            response.raise_for_status()
            payload = response.json()
        if 'error' in payload:
            raise ValueError('위키백과 API가 오류 응답을 반환했습니다.')
        return payload.get('query', {})

    def search(self, keyword):
        result = self.request(list='search', srsearch=keyword, srlimit=3)
        return [{'pageid':x['pageid'], 'title':x['title'],
                 'snippet': re.sub('<[^>]+>', '', x.get('snippet',''))}
                for x in result.get('search', [])]

    def fetch(self, candidate):
        result = self.request(pageids=candidate['pageid'], prop='extracts|info',
                              explaintext=1, inprop='url')
        for page in result.get('pages', []):
            if not page.get('missing') and page.get('extract'):
                return {'pageid':page['pageid'], 'title':page['title'],
                        'url':page.get('fullurl',''), 'text':page['extract'],
                        'source_type':'위키백과 배경 문서'}
        raise ValueError('채택 문서의 위키 본문을 가져오지 못했습니다.')


class DocumentCollector:
    def __init__(self, llm, collection, cache, wiki=None,
                 chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
        split_text('',chunk_size,overlap)
        self.llm, self.collection, self.cache = llm, collection, cache
        self.wiki = wiki or WikiProvider()
        self.chunk_size, self.overlap = chunk_size, overlap

    def complete(self, prompt):
        reply = self.llm.chat.completions.create(model=CHAT_MODEL,
            messages=[{'role':'user','content':prompt}], temperature=0)
        return reply.choices[0].message.content or ''

    def ensure(self, cafe, question, progress=None):
        emit = progress or (lambda message: None)
        record = json.dumps(cafe,ensure_ascii=False,sort_keys=True)
        key = hashlib.sha256((record+question+CHAT_MODEL+PROMPT_SEARCH_KEYWORD+
                              PROMPT_FILTER_CANDIDATES).encode()).hexdigest()
        # 동일 프로세스의 UI/API 요청이 동일 캐시를 동시에 만들지 않도록 보호.
        with _LOCK:
            saved = self.cache.get('request:'+key)
            if saved is not None:
                emit('문서 수집 캐시 재사용 · 외부 수집 생략')
                result = dict(saved, cache_hit=True)
            else:
                emit('검색어 추출 중')
                keywords = json_list(self.complete(PROMPT_SEARCH_KEYWORD.format(
                    cafe_json=record,question=question)),3)
                baseline = cafe.get('wiki_keyword','').strip()
                if baseline and baseline not in keywords:
                    keywords = [baseline]+keywords[:2]
                if not keywords:
                    raise ValueError('검색어가 추출되지 않았습니다.')
                emit('검색어: '+', '.join(keywords))
                candidates = {}
                for keyword in keywords:
                    for item in self.wiki.search(keyword):
                        candidates.setdefault(item['title'],item)
                emit(f'위키 검색 후보 {len(candidates)}개 · 문서 선별 중')
                selected = []
                if candidates:
                    selected = json_list(self.complete(PROMPT_FILTER_CANDIDATES.format(
                        cafe_json=record, question=question,
                        candidates=json.dumps(list(candidates.values()),ensure_ascii=False))),2)
                if any(title not in candidates for title in selected):
                    raise ValueError('문서 선별 응답에 후보에 없는 제목이 있습니다.')
                rejected = [title for title in candidates if title not in selected]
                emit('채택: '+(', '.join(selected) or '없음'))
                emit('제외: '+(', '.join(rejected) or '없음'))
                documents = []
                for title in selected:
                    candidate = candidates[title]
                    doc_key = 'page:'+str(candidate['pageid'])
                    document = self.cache.get(doc_key)
                    if document is None:
                        emit('위키 본문 수집: '+title)
                        document = self.wiki.fetch(candidate)
                        self.cache.put(doc_key, document)
                    documents.append(document)
                result = {'keywords':keywords,'selected':selected,'rejected':rejected,
                          'documents':documents,'cache_hit':False}
                # 실패한 네트워크 응답/선별 파싱은 저장하지 않음.
                self.cache.put('request:'+key,result)
            emit('문서 청킹 및 색인 확인 중')
            result['indexed_chunks'] = self.index_documents(cafe,result['documents'])
            result['doc_keys'] = [f"dynamic:{cafe['id']}:{d['pageid']}" for d in result['documents']]
            return result

    def index_documents(self, cafe, documents):
        total = 0
        for document in documents:
            content = document['text']
            doc_key = f"dynamic:{cafe['id']}:{document['pageid']}"
            fingerprint = hashlib.sha256((content+str(self.chunk_size)+':'+str(self.overlap)).encode()).hexdigest()
            chunks = split_text(content,self.chunk_size,self.overlap)
            ids = [f'{doc_key}:{fingerprint[:12]}:{i:03d}' for i in range(len(chunks))]
            existing = self.collection.get(where={'doc_key':doc_key},include=['metadatas'])
            # 같은 내용·설정은 임베딩 API까지 재호출하지 않습니다.
            if set(existing['ids']) != set(ids):
                metas = [{'cafe_id':cafe['id'],'cafe_name':cafe['name'],
                          'source_type':document.get('source_type','위키백과 배경 문서'),
                          'doc_title':document['title'],'source_url':document['url'],
                          'page_id':str(document['pageid']),'chunk_seq':i,
                          'doc_key':doc_key,'fingerprint':fingerprint}
                         for i in range(len(chunks))]
                if ids:
                    self.collection.upsert(ids=ids,documents=chunks,metadatas=metas)
                stale = list(set(existing['ids'])-set(ids))
                if stale:
                    self.collection.delete(ids=stale)
            total += len(ids)
        return total
