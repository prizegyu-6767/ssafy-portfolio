import re

import pandas as pd

from .llm import parse_json_array, run_llm

INAPPROPRIATE_CRITERIA = '욕설, 혐오, 비방, 선정성, 과도한 비난'


def _normalize_text(text):
    text = '' if text is None else str(text).strip()
    # ㅋㅋㅋ, ㅎㅎㅎ 등 의미 없는 반복 패턴 제거
    text = re.sub(r'[ㅋㅎㅠㅜ]{2,}', ' ', text)
    # 한글/영문/숫자/공백만 유지
    text = re.sub(r'[^가-힣a-zA-Z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _filter_inappropriate(comments):
    if not comments:
        return [], []

    numbered = '\n'.join(f'{i}. {text}' for i, text in enumerate(comments))
    prompt = f'''다음 댓글 목록에서 부적절한 댓글({INAPPROPRIATE_CRITERIA})의 번호(0부터 시작)만 JSON 배열로 알려줘.
반드시 [0, 2, 5] 또는 [] 형태의 JSON 배열만 답하고 설명은 하지 마.

댓글 목록:
{numbered}'''

    numbers = parse_json_array(run_llm(prompt))
    if numbers is None:
        return list(comments), []

    remove_set = {
        n for n in numbers
        if type(n) is int and 0 <= n < len(comments)
    }
    kept = [text for i, text in enumerate(comments) if i not in remove_set]
    removed = [text for i, text in enumerate(comments) if i in remove_set]
    return kept, removed


def clean_comments(raw_comments):
    """F605 전처리 후 (정제댓글, IQR정보, 부적절제거댓글)를 반환한다."""
    df = pd.DataFrame({'comment': raw_comments})
    df = df.dropna(subset=['comment'])
    df['clean'] = df['comment'].map(_normalize_text)
    df = df[df['clean'] != ''].copy()

    # 의미 없는 숫자만/영문만 댓글 제거
    meaningless = (
        df['clean'].str.fullmatch(r'\d+', na=False)
        | df['clean'].str.fullmatch(r'[A-Za-z\s]+', na=False)
        | (df['clean'].str.lower() == 'none')
    )
    df = df[~meaningless].copy()
    df['length'] = df['clean'].str.len()

    # 명세 필수 범위: 5자 이상 76자 이하
    df = df[(df['length'] >= 5) & (df['length'] <= 76)].copy()

    if df.empty:
        iqr_info = {
            'q1': None,
            'q3': None,
            'iqr': None,
            'lower': 5,
            'upper': 76,
            'fixed_min': 5,
            'fixed_max': 76,
        }
        return [], iqr_info, []

    lengths = df['length']
    q1 = float(lengths.quantile(0.25))
    q3 = float(lengths.quantile(0.75))
    iqr = q3 - q1

    # 고정 범위 5~76 안에서 IQR 범위를 추가 적용
    if len(df) >= 5:
        lower = max(5.0, q1 - 1.5 * iqr)
        upper = min(76.0, q3 + 1.5 * iqr)
        df = df[(df['length'] >= lower) & (df['length'] <= upper)].copy()
    else:
        lower, upper = 5.0, 76.0

    basic_cleaned = df['clean'].tolist()
    cleaned, removed = _filter_inappropriate(basic_cleaned)

    iqr_info = {
        'q1': round(q1, 2),
        'q3': round(q3, 2),
        'iqr': round(iqr, 2),
        'lower': round(lower, 2),
        'upper': round(upper, 2),
        'fixed_min': 5,
        'fixed_max': 76,
    }
    return cleaned, iqr_info, removed
