import os
import uuid

from pathlib import Path
from django.conf import settings

import base64
from dotenv import load_dotenv


load_dotenv()

DEFAULT_GMS_URL = "https://gms.ssafy.io/gmsapi/api.openai.com/v1"


def get_gms_config():
    """GMS(OpenAI Proxy) 접속 정보를 돌려준다. 키가 없으면 (None, url)."""
    key = (os.getenv("GMS_KEY") or "").strip().strip("'\"") or None
    url = (os.getenv("GMS_URL") or "").strip().strip("'\"") or DEFAULT_GMS_URL
    return key, url.rstrip("/")


def ajax_login_required(view_func):
    """비동기 요청용 로그인 검사.

    @login_required 는 비로그인 사용자를 로그인 페이지로 302 리다이렉트하기 때문에
    Axios 는 로그인 페이지 HTML 을 200 으로 받게 된다. 대신 401 JSON 을 돌려준다.
    """
    from functools import wraps
    from django.http import JsonResponse
    from django.urls import reverse

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse(
                {"error": "로그인이 필요합니다.", "login_url": reverse("accounts:login")},
                status=401,
            )
        return view_func(request, *args, **kwargs)

    return wrapper


def csrf_failure(request, reason=""):
    """CSRF 검증 실패 시 비동기 요청에는 HTML 대신 403 JSON 을 돌려준다 (settings.CSRF_FAILURE_VIEW)."""
    from django.http import JsonResponse
    from django.views.csrf import csrf_failure as default_csrf_failure

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse(
            {"error": "보안 토큰이 만료되었습니다. 페이지를 새로고침한 뒤 다시 시도하세요."},
            status=403,
        )
    return default_csrf_failure(request, reason=reason)


def generate_image_with_openai(thread_title, thread_content, book_title, book_author):
    import logging
    try:
        return _generate_cover(thread_title, thread_content, book_title, book_author)
    except Exception:
        logging.getLogger(__name__).warning("표지 생성에 실패해 쓰레드만 저장했습니다.")
        return None


def _generate_cover(thread_title, thread_content, book_title, book_author):

    if not all(os.getenv(key) for key in ("GMS_KEY", "GMS_URL", "GMS_IMG_URL")):
        return None
    from openai import OpenAI
    from google import genai
    keyword_extractor_prompt = (
        f"""
        {book_author}의 책 {book_title}을 읽고 쓴 독서 다이어리의 감정을 분석해 키워드 5개를 추출하시오.
        키워드 추출이 완료됐다면 키워드를 기반으로 이미지 생성 AI에 제공할 프롬프트를 작성하시오.
        해당 프롬프트를 통해 해당 독서 다이어리 페이지의 썸네일 이미지를 생성 예정.
        생성할 최종 이미지는 추상적이고 모호한 형태의 초현실주의적인 그림이어야 함. 

        <독서 다이어리>
            <제목>{thread_title}</제목>
            <본문>{thread_content}</본문>
        </독서 다이어리>

        <답변 예시>
            불안, 격정, 찬란함, 노스텔지아, 희망이 담긴 Abstract expressionism 스타일의 추상화
        </답변 예시>

        답변 : 
        """
    )
    api_key = os.getenv('GMS_KEY')
    base_url = os.getenv('GMS_URL')
    client = OpenAI(base_url=base_url, api_key=api_key)
    keyword_extractor_response = client.chat.completions.create(
        model="gpt-5-nano",
        messages=[
            {"role": "system", "content": "당신은 이미지 생성 AI를 위한 프롬프트 작성 비서입니다."},
            {"role": "user", "content": keyword_extractor_prompt},
        ]
    )
    keyword_extractor_response = keyword_extractor_response.choices[0].message.content
    
    img_generator_prompt = keyword_extractor_response + " 어떠한 텍스트, 글자, 숫자, 심볼도 포함하지 않을 것"
    print(img_generator_prompt)

    base_img_url = os.getenv('GMS_IMG_URL')

    img_client = genai.Client(
        api_key=api_key,
        http_options={"base_url": base_img_url}
    )
    response_img = img_client.interactions.create(
        model="gemini-3.1-flash-lite-image",
        input=img_generator_prompt,
    )

    # print(response_img.output_image)
    if response_img.output_image:
        output_dir = Path(settings.MEDIA_ROOT) / "thread_cover_img"
        output_dir.mkdir(parents=True, exist_ok=True)
        file_name = f"{uuid.uuid4()}.png"
        file_path = output_dir / file_name
        
        with open(file_path, "wb") as f:
            f.write(base64.b64decode(response_img.output_image.data))
        return (Path("thread_cover_img") / file_name).as_posix()

    return None
