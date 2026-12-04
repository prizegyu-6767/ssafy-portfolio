from .llm import parse_json_array, run_llm


def augment_comments(comments):
    if not comments:
        return []

    numbered = '\n'.join(f'{i}. {text}' for i, text in enumerate(comments))
    prompt = f'''다음 {len(comments)}개 주식 커뮤니티 댓글을 각각 자연스러운 한국어로 바꿔 써줘.

규칙:
- 원문의 핵심 의미와 감정(긍정/부정/중립)을 유지할 것
- 회사명, 종목명, 수치, 상승/하락 방향을 임의로 바꾸지 말 것
- 원문에 없는 사실, 전망, 투자 조언을 새로 추가하지 말 것
- 번역투나 부자연스러운 표현을 피하고 실제 한국인이 쓰는 자연스러운 문장으로 작성할 것
- 지나친 존댓말 변환이나 과장 표현을 피할 것
- 입력과 같은 순서, 같은 개수({len(comments)}개)를 반환할 것
- 반드시 ["문장1", "문장2"] 형태의 JSON 배열만 답할 것
- 번호, 설명, 코드블록은 출력하지 말 것

댓글 목록:
{numbered}'''

    values = parse_json_array(run_llm(prompt))
    if values is None or len(values) != len(comments):
        return []

    augmented = []
    for value in values:
        text = str(value).strip()
        if text:
            augmented.append(text)

    return augmented if len(augmented) == len(comments) else []


def summarize_comments(comments):
    """F610: 수집/정제 댓글의 전반적인 반응을 짧게 요약한다."""
    if not comments:
        return '요약할 댓글이 없습니다.'

    numbered = '\n'.join(f'{i + 1}. {text}' for i, text in enumerate(comments))
    prompt = f'''아래 주식 커뮤니티 댓글들을 전체적으로 요약해줘.

규칙:
- 댓글에 실제로 나타난 내용만 사용하고 없는 사실은 만들지 말 것
- 투자 추천이나 매수/매도 조언을 추가하지 말 것
- 긍정, 부정, 기대, 우려 등 주요 반응을 균형 있게 정리할 것
- 특정 댓글 하나에 치우치지 말고 전체 흐름을 요약할 것
- 자연스러운 한국어 2~4문장으로 작성할 것
- 제목, 번호, 불릿 없이 요약문만 출력할 것

댓글 목록:
{numbered}'''

    summary = run_llm(prompt).strip()
    return summary or '댓글 요약을 생성하지 못했습니다.'


def integrate_records(raw_comments, cleaned_comments, augmented_comments):
    records = []
    records.extend({'text': text, 'stage': 'raw'} for text in raw_comments)
    records.extend({'text': text, 'stage': 'cleaned'} for text in cleaned_comments)
    records.extend(
        {
            'text': text,
            'stage': 'augmented',
            'origin_index': i,
        }
        for i, text in enumerate(augmented_comments)
    )
    return records
