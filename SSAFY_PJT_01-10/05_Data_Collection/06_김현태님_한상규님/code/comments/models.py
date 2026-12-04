from django.db import models


class CrawlResult(models.Model):
    query_company = models.CharField(max_length=100)
    actual_company_name = models.CharField(max_length=100)
    stock_code = models.CharField(max_length=30, blank=True)

    raw_comments = models.JSONField(default=list)
    cleaned_comments = models.JSONField(default=list)
    augmented_comments = models.JSONField(default=list)
    integrated_records = models.JSONField(default=list)
    removed_inappropriate = models.JSONField(default=list)
    iqr_info = models.JSONField(default=dict)
    summary_text = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.actual_company_name} - {self.created_at:%Y-%m-%d %H:%M}'
