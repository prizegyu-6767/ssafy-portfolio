from .augment import augment_comments, integrate_records, summarize_comments
from .crawler import fetch_company_comments
from .preprocess import clean_comments


def run_pipeline(company_name, limit=20, headless=False):
    print(f'===== [{company_name}] 데이터 파이프라인 시작 =====')

    crawled = fetch_company_comments(
        company_name,
        limit=limit,
        headless=headless,
    )
    raw_comments = crawled['comments']

    if not raw_comments:
        return {
            'ok': False,
            'message': '회사 검색 결과 또는 커뮤니티 댓글을 찾지 못했습니다.',
        }

    cleaned, iqr_info, removed = clean_comments(raw_comments)
    augmented = augment_comments(cleaned)
    # F610: 부적절 댓글이 제거된 정제 댓글을 기준으로 전체 반응 요약
    summary_text = summarize_comments(cleaned if cleaned else raw_comments)
    integrated = integrate_records(raw_comments, cleaned, augmented)

    return {
        'ok': True,
        'actual_company_name': crawled['actual_company_name'] or company_name,
        'stock_code': crawled['stock_code'],
        'raw_comments': raw_comments,
        'cleaned_comments': cleaned,
        'augmented_comments': augmented,
        'integrated_records': integrated,
        'summary_text': summary_text,
        'removed_inappropriate': removed,
        'iqr_info': iqr_info,
        'counts': {
            'raw': len(raw_comments),
            'cleaned': len(cleaned),
            'augmented': len(augmented),
            'integrated': len(integrated),
        },
    }
