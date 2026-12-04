from django.contrib import admin
from .models import CrawlResult


@admin.register(CrawlResult)
class CrawlResultAdmin(admin.ModelAdmin):
    list_display = ('actual_company_name', 'query_company', 'stock_code', 'created_at')
    search_fields = ('actual_company_name', 'query_company', 'stock_code')
