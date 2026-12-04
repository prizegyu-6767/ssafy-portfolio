"""심화 F417 : 위키백과 + GMS(gpt-5-nano) 로 작가 정보 생성

흐름
1) 작가 이름을 위키백과 검색 API 의 쿼리로 전달 -> 가장 관련 있는 문서의 요약 + 프로필 사진
2) 사용자 입력(도서 정보) + 위키백과 검색 정보를 GMS API 에 전달
   -> 작가 정보 · 대표작 목록을 JSON 으로 응답받음
3) 실패(키 없음, 네트워크 오류 등)해도 도서 저장은 계속되도록 빈 값으로 돌려줌
"""

import json
import re
import urllib.parse
import urllib.request

from django.conf import settings

WIKI_API_URL = 'https://ko.wikipedia.org/w/api.php'
USER_AGENT = 'ThRead-04pjt/1.0 (SSAFY study project)'


def search_wikipedia(author):
    """위키백과 검색 API 로 작가 소개 · 사진 주소 검색 -> {'extract': str, 'image': str}"""
    params = {
        'action': 'query',
        'format': 'json',
        # 작가 이름을 검색어(쿼리)로 전달, 가장 관련 있는 문서 1개
        'generator': 'search',
        'gsrsearch': author,
        'gsrlimit': 1,
        # 문서 첫 문단(요약) + 대표 이미지
        'prop': 'extracts|pageimages',
        'exintro': 1,
        'explaintext': 1,
        'piprop': 'thumbnail',
        'pithumbsize': 300,
    }
    url = f'{WIKI_API_URL}?{urllib.parse.urlencode(params)}'
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode('utf-8'))
        page = next(iter(data['query']['pages'].values()))
    except Exception:
        # 네트워크 오류 · 검색 결과 없음(data 에 'query' 가 없음) 모두 빈 값
        return {'extract': '', 'image': ''}
    return {
        'extract': page.get('extract', ''),
        'image': (page.get('thumbnail') or {}).get('source', ''),
    }


def parse_json(text):
    """AI 응답에서 JSON 만 꺼내기 (```json ... ``` 으로 감싸서 오는 경우 대비)"""
    match = re.search(r'\{.*\}', text or '', re.DOTALL)
    return json.loads(match.group()) if match else None


def ask_gms(book, wiki_extract):
    """GMS API 에 작가 정보 · 대표작을 JSON 으로 요청 -> {'author_info': str, 'author_works': list}"""
    if not settings.GMS_KEY:
        return None

    # openai 라이브러리는 이 기능에서만 필요하므로 함수 안에서 import
    from openai import OpenAI

    client = OpenAI(api_key=settings.GMS_KEY, base_url=settings.GMS_BASE_URL, timeout=60)
    prompt = f"""다음 도서의 저자에 대해 알려 주세요.

[도서 제목] {book.title}
[저자] {book.author}
[도서 설명] {book.description}
[위키백과 검색 결과] {wiki_extract or '검색 결과 없음'}

대표작은 국내에 출간된 한국어 번역 제목으로 쓰세요. (예: Demian -> 데미안)
반드시 아래 JSON 형식으로만 응답하세요. 다른 문장은 쓰지 마세요.
{{
  "author_info": "작가 소개 (한국어 2~3문장)",
  "author_works": ["대표작1", "대표작2", "대표작3"]
}}"""
    try:
        response = client.chat.completions.create(
            model=settings.GMS_MODEL,
            messages=[
                {'role': 'system', 'content': '너는 도서와 작가 정보를 JSON 으로만 답하는 도우미야.'},
                {'role': 'user', 'content': prompt},
            ],
            response_format={'type': 'json_object'},
        )
        return parse_json(response.choices[0].message.content)
    except Exception as e:
        # 개발 중 원인 확인용 (runserver 터미널에 출력)
        print('[GMS API 오류]', e)
        return None


def fill_author_info(book):
    """book 객체의 author_info · author_works · author_image 를 채움 (저장은 호출한 쪽에서)"""
    wiki = search_wikipedia(book.author)
    book.author_image = wiki['image']

    result = ask_gms(book, wiki['extract'])
    if result:
        book.author_info = result.get('author_info', '')
        works = result.get('author_works', [])
        book.author_works = ', '.join(works) if isinstance(works, list) else str(works)
    else:
        # AI 응답이 없으면 위키백과 요약이라도 저장
        book.author_info = wiki['extract']
        book.author_works = ''
    return book
