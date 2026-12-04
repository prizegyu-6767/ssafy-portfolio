import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from wiki_pipeline import DocumentCollector, CacheStore, split_text
from rag_pipeline import CafeRAG, cited_sources, validate_answer

CAFE = {'id': '101', 'name': '어니언 성수', 'region': '서울 성동구 성수동',
        'themes': ['재생건축'], 'wiki_keyword': '성수동', 'signature_menu': '팡도르',
        'spatial_features': '붉은 벽돌', 'overview': '공장을 재생한 카페'}

class MemoryCollection:
    def __init__(self):
        self.rows = {}
    def upsert(self, ids, documents, metadatas):
        for i, d, m in zip(ids, documents, metadatas): self.rows[i] = (d, m)
    def get(self, ids=None, where=None, include=None):
        def match(meta, cond):
            if not cond: return True
            if '$and' in cond: return all(match(meta,c) for c in cond['$and'])
            return all(meta.get(k) in v['$in'] if isinstance(v,dict) and '$in' in v else meta.get(k)==v
                       for k,v in cond.items())
        rows = [(i,d,m) for i,(d,m) in self.rows.items()
                if (ids is None or i in ids) and match(m,where)]
        return {'ids':[r[0] for r in rows], 'documents':[r[1] for r in rows], 'metadatas':[r[2] for r in rows]}
    def delete(self, ids):
        for i in ids: self.rows.pop(i,None)
    def count(self): return len(self.rows)
    def query(self, query_texts, n_results, where, include=None):
        r=self.get(where=where)
        return {k:[v[:n_results]] for k,v in r.items()}

def fake_llm(*answers):
    llm=Mock()
    llm.chat.completions.create.side_effect=[SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=a))]) for a in answers]
    return llm

def fake_wiki():
    w=Mock()
    w.search.return_value=[{'pageid': 10, 'title': '서울숲', 'snippet': '도시 공원'},
                           {'pageid': 20, 'title': '동음이의어', 'snippet': '다른 주제'}]
    w.fetch.return_value={'pageid':10,'title':'서울숲','url':'https://ko.wikipedia.org/wiki/서울숲',
                          'text':'서울숲은 도시 공원입니다. '*30, 'source_type':'위키백과 배경 문서'}
    return w

class PipelineTests(unittest.TestCase):
    def test_disk_cache_skips_llm_network_and_supports_rechunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            col=MemoryCollection();wiki=fake_wiki()
            first=DocumentCollector(fake_llm('["성수동"]','["서울숲"]'), col, CacheStore(Path(tmp)/'cache.db'), wiki, chunk_size=100, overlap=20)
            one=first.ensure(CAFE,'주변 공원');count=col.count()
            self.assertEqual(one['selected'],['서울숲'])
            self.assertEqual(one['rejected'],['동음이의어'])
            self.assertFalse(one['cache_hit']);self.assertGreater(count,1)
            # 새 객체에서도 디스크 캐시를 재사용. 유효하지 않은 모형도 호출되지 않아야 함.
            second=DocumentCollector(fake_llm(),col,CacheStore(Path(tmp)/'cache.db'),Mock(),chunk_size=200,overlap=20)
            two=second.ensure(CAFE,'주변 공원')
            self.assertTrue(two['cache_hit']);self.assertLess(col.count(),count)
            again=second.ensure(CAFE,'주변 공원')
            self.assertEqual(again['indexed_chunks'],col.count())
            self.assertEqual(wiki.fetch.call_count,1)
    def test_invalid_selection_does_not_fetch_invented_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            wiki=fake_wiki()
            c=DocumentCollector(fake_llm('["성수동"]','["없는 문서"]'),MemoryCollection(),CacheStore(Path(tmp)/'c.db'),wiki)
            self.assertRaises(ValueError,c.ensure,CAFE,'공원')
            wiki.fetch.assert_not_called()
    def test_chunking_validation_and_boundaries(self):
        self.assertEqual(split_text('abcdefgh',4,1),['abcd','defg','gh'])
        self.assertRaises(ValueError,split_text,'x',2,2)
    def test_unknown_citation_rejects_answer_and_uses_only_cited_sources(self):
        sources=[{'tag':'근거 1','text':'a'},{'tag':'근거 2','text':'b'}]
        self.assertEqual(cited_sources('설명 [근거 2]',sources),[sources[1]])
        self.assertEqual(cited_sources('확인되지 않습니다.',sources),[])
        self.assertRaises(ValueError,validate_answer,'설명 [근거 3]',sources)
        self.assertRaises(ValueError,validate_answer,'실제 영업시간은 10시입니다.',sources)
    def test_graph_retrieves_both_collections_and_respects_topk(self):
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록 카페 붉은 벽돌'],metadatas=[{'cafe_id':'101','name':'어니언 성수','region':'서울 성동구 성수동'}])
        wiki.upsert(ids=['w1','w2'],documents=['도시 공원','지역 역사'],metadatas=[{'cafe_id':'101','doc_title':'서울숲','doc_key':'dynamic:101:10','source_type':'위키백과 배경 문서','source_url':''}]*2)
        collector=Mock();collector.ensure.return_value={'cache_hit':True,'keywords':['성수동'],'selected':['서울숲'],'rejected':[],'indexed_chunks':2,'doc_keys':['dynamic:101:10']}
        rag=CafeRAG(meta,wiki,fake_llm('붉은 벽돌입니다. [근거 1]'),collector,[CAFE])
        one=rag.run(CAFE,'공간',top_k=1)
        self.assertEqual(len(one['all_sources']),2)
        self.assertEqual(one['sources'][0]['source_type'],'카페 등록 데이터')
        self.assertEqual(set(rag.graph.get_graph().nodes)-{'__start__','__end__'},{'retrieve','generate'})
        # 생성 응답은 같은 원칙, 검색 근거 수만 달라짐.
        rag.llm=fake_llm('붉은 벽돌입니다. [근거 1]')
        two=rag.run(CAFE,'공간',top_k=2)
        self.assertEqual(len(two['all_sources']),3)
        self.assertEqual(one['sources'],two['sources'])


class IntegrationTests(unittest.TestCase):
    def test_real_chroma_cache_rechunk_and_graph_without_network(self):
        import chromadb
        from chromadb.api.types import EmbeddingFunction
        class FixedEmbedding(EmbeddingFunction):
            def __init__(self): pass
            @staticmethod
            def build_from_config(config): return FixedEmbedding()
            def __call__(self, input):
                return [[1.0,0.5,0.25] for _ in input]
            @staticmethod
            def name(): return 'cafescape-test-fixed'
            def get_config(self): return {}
        with tempfile.TemporaryDirectory() as tmp:
            db=chromadb.EphemeralClient()
            import uuid
            suffix=uuid.uuid4().hex
            ef=FixedEmbedding()
            meta=db.create_collection('meta_'+suffix,embedding_function=ef)
            wiki=db.create_collection('wiki_'+suffix,embedding_function=ef)
            try:
                meta.upsert(ids=['101'],documents=['붉은 벽돌 카페'],metadatas=[{'cafe_id':'101'}])
                cache=CacheStore(Path(tmp)/'c.db')
                collector=DocumentCollector(fake_llm('["성수동"]','["서울숲"]'),wiki,cache,fake_wiki(),chunk_size=100,overlap=20)
                collector.ensure(CAFE,'공원');old=wiki.count()
                other=DocumentCollector(fake_llm(),wiki,cache,Mock(),chunk_size=200,overlap=20)
                result=other.ensure(CAFE,'공원')
                self.assertTrue(result['cache_hit']);self.assertLess(wiki.count(),old)
                service=CafeRAG(meta,wiki,fake_llm('도시 공원입니다. [근거 2]'),other,[CAFE])
                response=service.run(CAFE,'공원',top_k=1)
                self.assertEqual(len(response['all_sources']),2)
                self.assertEqual(response['sources'][0]['title'],'서울숲')
            finally:
                db.delete_collection('meta_'+suffix);db.delete_collection('wiki_'+suffix)
    def test_api_uses_shared_graph_and_reports_no_citation(self):
        import importlib
        import sys
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록 카페'],metadatas=[{'cafe_id':'101'}])
        db=Mock();db.get_collection.return_value=meta;db.get_or_create_collection.return_value=wiki
        with patch('settings.get_embedding_function',return_value=object()), \
             patch('settings.get_openai_client',return_value=fake_llm()), \
             patch('settings.get_chroma_client',return_value=db):
            sys.modules.pop('server_api',None)
            api=importlib.import_module('server_api')
        collector=Mock();collector.ensure.return_value={'cache_hit':True,'keywords':[],'selected':[],'rejected':[],'indexed_chunks':0}
        api._rag_service=CafeRAG(meta,wiki,fake_llm('제공된 문서상 확인되지 않습니다.'),collector,[CAFE])
        client=TestClient(api.app)
        result=client.post('/api/chat',json={'cafe_id':'101','question':'좌석 수'})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['sources'],[])
        self.assertTrue(result.json()['cache_hit'])
        self.assertEqual(client.post('/api/chat',json={'cafe_id':'bad','question':'질문'}).status_code,404)
        self.assertEqual(client.post('/api/chat',json={'cafe_id':'101','question':'   '}).status_code,400)
        api._rag_service.llm=fake_llm('잘못된 번호입니다. [근거 99]')
        failure=client.post('/api/chat',json={'cafe_id':'101','question':'정보'})
        self.assertEqual(failure.status_code,502)
        self.assertNotIn('Traceback',failure.text)
    def test_wiki_provider_normalizes_search_and_uses_pageid(self):
        from wiki_pipeline import WikiProvider
        wiki=WikiProvider('test@local.test')
        wiki.request=Mock(side_effect=[{'search':[{'pageid':10,'title':'서울숲','snippet':'<b>공원</b>'}]},
                                      {'pages':[{'pageid':10,'title':'서울숲','extract':'공원 본문','fullurl':'https://ko.wikipedia.org/wiki/서울숲'}]}])
        candidates=wiki.search('성수동')
        self.assertEqual(candidates[0]['snippet'],'공원')
        self.assertEqual(wiki.fetch(candidates[0])['pageid'],10)
        self.assertEqual(wiki.request.call_args.kwargs['pageids'],10)
    def test_no_selected_document_is_cached_and_does_not_create_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            col=MemoryCollection();wiki=fake_wiki()
            collector=DocumentCollector(fake_llm('["성수동"]','[]'),col,CacheStore(Path(tmp)/'c.db'),wiki)
            result=collector.ensure(CAFE,'아무 정보')
            self.assertEqual(result['selected'],[]);self.assertEqual(col.count(),0)
            self.assertTrue(collector.ensure(CAFE,'아무 정보')['cache_hit'])
            wiki.fetch.assert_not_called()

class StreamlitTests(unittest.TestCase):
    def test_streamlit_renders_and_answers_without_external_calls(self):
        import settings
        from streamlit.testing.v1 import AppTest
        from unittest.mock import patch
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록 카페'],metadatas=[{'cafe_id':'101'}])
        db=Mock();db.get_collection.side_effect=lambda name, **kw: meta if name=='cafe_meta' else wiki
        db.get_or_create_collection.return_value=wiki
        result={'answer':'붉은 벽돌입니다. [근거 1]',
                'sources':[{'tag':'근거 1','title':'등록 데이터','text':'붉은 벽돌','url':'','source_type':'카페 등록 데이터'}],
                'all_sources':[{}], 'logs':['검색어: 성수동','채택: 서울숲'],
                'elapsed_seconds':0.1,'collection_result':{'cache_hit':False}}
        with tempfile.TemporaryDirectory() as tmp, \
             patch('settings.get_embedding_function',return_value=object()), \
             patch('settings.get_openai_client',return_value=fake_llm()), \
             patch('settings.get_chroma_client',return_value=db), \
             patch.object(settings,'CACHE_PATH',Path(tmp)/'c.db'), \
             patch('rag_pipeline.CafeRAG.run',return_value=result):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=10)
            self.assertEqual(len(at.exception),0)
            self.assertEqual(len(at.selectbox),1)
            at.chat_input[0].set_value('공간 설명').run(timeout=10)
            self.assertEqual(len(at.exception),0)
            self.assertTrue(any('실제 인용' in e.label for e in at.expander))
            at.selectbox[0].select(at.selectbox[0].options[1]).run(timeout=10)
            self.assertEqual(len(at.exception),0)
            self.assertEqual(at.session_state['selected_cafe_id'],'102')
            self.assertEqual(at.session_state['messages'],[])
    def test_missing_api_key_shows_message_instead_of_traceback(self):
        from streamlit.testing.v1 import AppTest
        from unittest.mock import patch
        with patch('settings.get_embedding_function',side_effect=ValueError('private key should not appear')):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=10)
            self.assertEqual(len(at.exception),0)
            self.assertTrue(any('API 초기화 실패' in e.value for e in at.error))
            self.assertFalse(any('private key' in e.value for e in at.error))

class SearchFilterTests(unittest.TestCase):
    QUERY='바다 보이는 통창 한옥 카페 찾아줘'
    def load_api(self):
        import importlib
        import sys
        from unittest.mock import patch
        meta=MemoryCollection();wiki=MemoryCollection()
        db=Mock();db.get_collection.return_value=meta;db.get_or_create_collection.return_value=wiki
        with patch('settings.get_embedding_function',return_value=object()), \
             patch('settings.get_openai_client',return_value=fake_llm()), \
             patch('settings.get_chroma_client',return_value=db):
            sys.modules.pop('server_api',None)
            return importlib.import_module('server_api')
    def test_space_conditions_keep_only_cafes_matching_every_condition(self):
        api=self.load_api()
        found,conditions=api.filter_candidates('바다가 보이는 통창 카페')
        self.assertEqual(conditions,['공간: 바다 조망','공간: 통창'])
        self.assertTrue(found)
        for cafe in found:
            text=api.space_text(cafe)
            self.assertTrue(any(w in text for w in ('바다','오션','해변','해안','바닷')),cafe['name'])
            self.assertTrue(any(w in text for w in ('통창','통유리')),cafe['name'])
    def test_api_returns_notice_instead_of_unmatched_cafes(self):
        from fastapi.testclient import TestClient
        api=self.load_api()
        found,conditions=api.filter_candidates(self.QUERY)
        self.assertEqual(found,[])
        self.assertEqual(conditions,['공간: 바다 조망','공간: 통창','공간: 한옥'])
        result=TestClient(api.app).post('/api/search',json={'query':self.QUERY})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['results'],[])
        self.assertIn('모두 만족하는 카페가',result.json()['notice'])
    def test_streamlit_shows_notice_instead_of_unmatched_cafes(self):
        import settings
        from streamlit.testing.v1 import AppTest
        from unittest.mock import patch
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록 카페'],metadatas=[{'cafe_id':'101'}])
        db=Mock();db.get_collection.side_effect=lambda name, **kw: meta if name=='cafe_meta' else wiki
        db.get_or_create_collection.return_value=wiki
        with tempfile.TemporaryDirectory() as tmp, \
             patch('settings.get_embedding_function',return_value=object()), \
             patch('settings.get_openai_client',return_value=fake_llm()), \
             patch('settings.get_chroma_client',return_value=db), \
             patch.object(settings,'CACHE_PATH',Path(tmp)/'c.db'):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=10)
            at.text_input[0].set_value(self.QUERY)
            next(b for b in at.button if 'AI로 탐색' in b.label).click().run(timeout=10)
            self.assertEqual(len(at.exception),0)
            self.assertEqual(at.session_state['search_results'],[])
            self.assertIn('공간: 한옥',at.session_state['search_conditions'])
            self.assertTrue(any('모두 만족하는 카페가' in w.value for w in at.warning))

class EvidenceScopeTests(unittest.TestCase):
    def test_rejected_and_legacy_documents_are_not_retrieved(self):
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록 카페'],metadatas=[{'cafe_id':'101'}])
        wiki.upsert(ids=['old','selected','rejected'],
            documents=['과거 대체문','선정된 서울숲','이번에 제외된 다른 문서'],metadatas=[
                {'cafe_id':'101','doc_title':'이전 대체문'},
                {'cafe_id':'101','doc_key':'dynamic:101:10','doc_title':'서울숲'},
                {'cafe_id':'101','doc_key':'dynamic:101:20','doc_title':'다른 문서'}])
        collector=Mock();collector.ensure.return_value={'cache_hit':True,'doc_keys':['dynamic:101:10']}
        service=CafeRAG(meta,wiki,fake_llm('서울숲입니다. [근거 2]'),collector,[CAFE])
        response=service.run(CAFE,'공원',top_k=3)
        self.assertEqual([s['text'] for s in response['all_sources']],['등록 카페','선정된 서울숲'])
        self.assertEqual(wiki.count(),3,'원본 DB의 기존 문서는 자동 삭제하지 않는다')
    def test_empty_selection_does_not_silently_fall_back_to_historical_wiki(self):
        meta=MemoryCollection();wiki=MemoryCollection()
        meta.upsert(ids=['101'],documents=['등록'],metadatas=[{'cafe_id':'101'}])
        wiki.upsert(ids=['legacy'],documents=['지난 질문의 문서'],metadatas=[{'cafe_id':'101'}])
        collector=Mock();collector.ensure.return_value={'cache_hit':True,'doc_keys':[]}
        service=CafeRAG(meta,wiki,fake_llm('제공된 문서상 확인되지 않습니다.'),collector,[CAFE])
        response=service.run(CAFE,'질문')
        self.assertEqual(len(response['all_sources']),1)


class EmbeddingCredentialTests(unittest.TestCase):
    def test_gms_embedding_uses_selected_key_even_when_openai_key_is_empty_or_different(self):
        import os
        from unittest.mock import patch
        import settings
        for other in ('','different-openai-key'):
            with self.subTest(openai_key_empty=not bool(other)), patch.dict(os.environ,{'GMS_KEY':'test-gms','OPENAI_API_KEY':other}):
                ef=settings.get_embedding_function()
                try:
                    self.assertEqual(ef.client.api_key,'test-gms')
                    self.assertEqual(ef.get_config()['api_key_env_var'],'CAFE_EMBEDDING_API_KEY')
                    self.assertNotIn('test-gms',str(ef.get_config()))
                finally:ef.client.close()

if __name__=='__main__': unittest.main()
