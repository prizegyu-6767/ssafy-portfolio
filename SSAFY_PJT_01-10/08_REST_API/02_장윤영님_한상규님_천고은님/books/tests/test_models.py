import datetime

import pytest
from django.utils import timezone

from books.models import Book, Category, Comment, Thread


@pytest.mark.django_db
class TestFixtureLoading:
    def test_object_counts(self, loaded_db):
        assert Category.objects.count() == 7
        assert Book.objects.count() == 70
        assert Thread.objects.count() == 9
        assert Comment.objects.count() == 18

    def test_field_values_and_types(self, loaded_db):
        book = Book.objects.get(pk=1)
        assert book.title == '소년이 온다'
        assert book.author == '한강'
        assert book.isbn == '9788936434120'
        assert book.pub_date == datetime.date(2014, 5, 19)
        assert book.customer_review_rank == 10
        assert isinstance(book.customer_review_rank, int)
        assert book.category.name == '소설/시/희곡'

    def test_fixture_timestamps_are_preserved(self, loaded_db):
        thread = Thread.objects.get(pk=1)
        assert thread.created_at == datetime.datetime(
            2024, 1, 1, 10, 0, tzinfo=datetime.timezone.utc
        )

    def test_empty_description_allowed(self, loaded_db):
        assert Book.objects.filter(description='').exists()

    def test_related_names(self, loaded_db):
        book = Book.objects.get(pk=1)
        assert book.threads.count() == 3
        assert Thread.objects.get(pk=1).comments.count() == 2
        assert Category.objects.get(pk=1).books.exists()


@pytest.mark.django_db
class TestCascadeAndTimestamps:
    def test_cascade_delete(self, loaded_db):
        Book.objects.get(pk=1).delete()
        assert not Thread.objects.filter(pk__in=[1, 2, 3]).exists()
        assert not Comment.objects.filter(thread_id__in=[1, 2, 3]).exists()

    def test_auto_timestamps(self, loaded_db):
        book = Book.objects.get(pk=1)
        thread = Thread.objects.create(
            book=book, title='t', content='c', reading_date='2025-01-01'
        )
        assert thread.created_at is not None
        assert thread.updated_at is not None

        # 수정 전 updated_at 을 하루 전으로 돌려 둔다.
        # (Windows 는 시계 단위가 커서 생성 직후 바로 저장하면 같은 시각이 찍힐 수 있음)
        # queryset.update() 는 auto_now 를 적용하지 않으므로 값이 그대로 들어간다.
        old = timezone.now() - datetime.timedelta(days=1)
        Thread.objects.filter(pk=thread.pk).update(updated_at=old)
        thread.refresh_from_db()
        created = thread.created_at

        thread.title = 'changed'
        thread.save()
        thread.refresh_from_db()
        assert thread.updated_at > old          # auto_now: 저장 시 갱신됨
        assert thread.created_at == created     # auto_now_add: 수정해도 그대로
