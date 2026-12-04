import json
import os


def _client():
    # OpenAI 패키지는 LLM을 실제 호출하는 시점에만 불러온다.
    # 이렇게 하면 크롤링/일반 전처리 코드가 패키지 버전 문제에 덜 영향을 받는다.
    from openai import OpenAI

    api_key = os.getenv('GMS_KEY')
    if not api_key:
        raise RuntimeError('.env 파일의 GMS_KEY를 입력해주세요.')

    return OpenAI(
        api_key=api_key,
        base_url=os.getenv(
            'GMS_BASE_URL',
            'https://gms.ssafy.io/gmsapi/api.openai.com/v1',
        ),
    )


def run_llm(prompt):
    response = _client().responses.create(
        model=os.getenv('MODEL', 'gpt-5-nano'),
        input=prompt,
    )
    return response.output_text.strip()


def parse_json_array(response):
    text = response.strip()
    if text.startswith('```'):
        text = text.strip('`').removeprefix('json').strip()

    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, list) else None
