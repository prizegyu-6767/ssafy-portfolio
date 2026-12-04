from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CompanySearchForm
from .models import CrawlResult
from .pipeline.service import run_pipeline


def index(request):
    if request.method == 'POST':
        form = CompanySearchForm(request.POST)
        if form.is_valid():
            company = form.cleaned_data['company']

            # F601: 입력값이 있을 때 터미널에 회사명 출력
            print(f'[사용자 입력 회사명] {company}')

            try:
                result = run_pipeline(
                    company,
                    limit=20,
                    headless=settings.CRAWLER_HEADLESS,
                )
            except Exception as exc:
                messages.error(request, f'처리 중 오류가 발생했습니다: {exc}')
                return render(
                    request,
                    'comments/index.html',
                    {'form': form, 'recent_results': CrawlResult.objects.all()[:5]},
                )

            if not result['ok']:
                messages.warning(request, result['message'])
                return render(
                    request,
                    'comments/index.html',
                    {'form': form, 'recent_results': CrawlResult.objects.all()[:5]},
                )

            saved = CrawlResult.objects.create(
                query_company=company,
                actual_company_name=result['actual_company_name'],
                stock_code=result['stock_code'],
                raw_comments=result['raw_comments'],
                cleaned_comments=result['cleaned_comments'],
                augmented_comments=result['augmented_comments'],
                integrated_records=result['integrated_records'],
                removed_inappropriate=result['removed_inappropriate'],
                iqr_info=result['iqr_info'],
                summary_text=result.get('summary_text', ''),
            )
            return redirect('comments:result_detail', pk=saved.pk)
    else:
        form = CompanySearchForm()

    return render(
        request,
        'comments/index.html',
        {
            'form': form,
            'recent_results': CrawlResult.objects.all()[:5],
        },
    )


def result_detail(request, pk):
    result = get_object_or_404(CrawlResult, pk=pk)
    return render(request, 'comments/result_detail.html', {'result': result})
