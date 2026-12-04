import shutil
import tempfile
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from accounts.models import User
from . import recommendations
from .models import Book, Category, Comment, Thread
from .recommendations import recommend, recommend_with_meta


class InteractionTests(TestCase):
    fixtures = ["categories", "books"]

    def setUp(self):
        self.reader = User.objects.create_user("reader", password="pw")
        self.author = User.objects.create_user("author", password="pw")
        self.book = Book.objects.first()
        self.thread = Thread.objects.create(book=self.book, user=self.author, title="독서 기록", content="본문")
        self.base = f"/books/{self.book.pk}/"
        self.likes = self.base + f"thread/{self.thread.pk}/likes/"
        self.create = self.base + f"comment/{self.thread.pk}/create/"

    # ---------------------------------------------------------------- 인증 ----
    def test_anonymous_ajax_gets_401_json(self):
        for url in [self.likes, self.create, f"/accounts/{self.author.pk}/follow/"]:
            response = self.client.post(url)
            self.assertEqual(response.status_code, 401, url)
            self.assertIn("login_url", response.json())

    # ---------------------------------------------------------- F1001 팔로우 ----
    def test_follow_toggle_json(self):
        self.client.force_login(self.reader)
        url = f"/accounts/{self.author.pk}/follow/"
        data = self.client.post(url).json()
        self.assertEqual(data, {"is_followed": True, "followers_count": 1, "followings_count": 0})
        data = self.client.post(url).json()
        self.assertEqual(data["is_followed"], False)
        self.assertEqual(data["followers_count"], 0)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_cannot_follow_self_and_no_button_on_own_profile(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(f"/accounts/{self.reader.pk}/follow/").status_code, 403)
        self.assertNotContains(self.client.get("/accounts/profile/reader/"), 'data-action="follow"')
        self.assertContains(self.client.get("/accounts/profile/author/"), 'data-action="follow"')

    # ---------------------------------------------------------- F1002 좋아요 ----
    def test_like_toggle_json(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(self.likes).json(), {"is_liked": True, "likes_count": 1})
        self.assertEqual(self.client.post(self.likes).json(), {"is_liked": False, "likes_count": 0})
        self.assertEqual(self.client.get(self.likes).status_code, 405)

    # ------------------------------------------------------------ F1003 댓글 ----
    def test_comment_create_returns_comment_data(self):
        self.client.force_login(self.reader)
        response = self.client.post(self.create, {"content": "<b>좋은 글</b>"})
        self.assertEqual(response.status_code, 201)
        data = response.json()
        comment = data["comment"]
        self.assertEqual(comment["content"], "<b>좋은 글</b>")  # 이스케이프는 클라이언트 textContent 가 담당
        self.assertEqual(comment["username"], "reader")
        self.assertEqual(data["comments_count"], 1)
        self.assertTrue(comment["delete_url"].endswith(f"comment/{comment['comment_pk']}/delete/"))
        self.assertEqual(self.client.post(self.create, {"content": " "}).status_code, 400)

    def test_comment_delete_only_by_author(self):
        comment = Comment.objects.create(user=self.author, thread=self.thread, content="원문")
        url = self.base + f"comment/{comment.pk}/delete/"
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())
        self.client.force_login(self.author)
        self.assertEqual(self.client.post(url).json(), {"comment_pk": comment.pk, "comments_count": 0})
        self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())

    def test_delete_button_only_for_own_comment(self):
        Comment.objects.create(user=self.author, thread=self.thread, content="작성자 댓글")
        self.client.force_login(self.reader)
        page = self.client.get(self.base + f"thread/{self.thread.pk}/")
        self.assertNotContains(page, 'data-action="comment-delete"')

    # ------------------------------------------------------- F1004 분류 필터 ----
    def test_public_filter_by_category_id(self):
        category = self.book.category
        data = self.client.get("/books/filter-category/", {"category": category.pk}).json()
        self.assertEqual(data["count"], category.books.count())
        self.assertEqual(data["category"]["name"], category.name)
        self.assertEqual(set(b["pk"] for b in data["books"]), set(category.books.values_list("pk", flat=True)))
        everything = self.client.get("/books/filter-category/").json()
        self.assertEqual(everything["count"], Book.objects.count())
        self.assertEqual(self.client.get("/books/filter-category/", {"category": "abc"}).status_code, 400)
        self.assertEqual(self.client.get("/books/filter-category/", {"category": 9999}).status_code, 404)

    def test_index_shows_all_books_first(self):
        response = self.client.get("/books/")
        self.assertEqual(response.content.decode().count("card book-card"), Book.objects.count())


class RecommendationTests(TestCase):
    fixtures = ["categories", "books"]

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.override = override_settings(RECOMMENDATION_CACHE_DIR=self.tmp)
        self.override.enable()
        recommendations._memory_index.clear()
        recommendations._gms_failed_at = None
        self.book = Book.objects.get(pk=1)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)
        recommendations._memory_index.clear()

    @patch.dict("os.environ", {"GMS_KEY": ""})
    def test_local_fallback_without_key_and_pickle_cache(self):
        result, source = recommend_with_meta(self.book)
        self.assertEqual(source, "local")
        self.assertEqual(len(result), 3)
        self.assertNotIn(self.book.pk, [b.pk for b in result])
        self.assertTrue(all(hasattr(b, "similarity") for b in result))
        self.assertTrue((recommendations.cache_dir() / "similarity_local.pkl").exists())
        # 메모리 캐시를 비워도 pickle 에서 다시 읽어 같은 결과를 낸다.
        recommendations._memory_index.clear()
        with patch.object(recommendations, "_local_vectors", side_effect=AssertionError("재계산하면 안 됨")):
            self.assertEqual([b.pk for b in recommend(self.book)], [b.pk for b in result])

    @patch.dict("os.environ", {"GMS_KEY": "test", "GMS_URL": "https://example.invalid/v1"})
    @patch("books.recommendations.requests.post")
    def test_gms_embedding_ranks_same_category(self, post):
        # 분류마다 서로 다른 축의 단위 벡터를 돌려주는 가짜 임베딩 → 같은 분류끼리 유사도 1
        names = list(Category.objects.order_by("pk").values_list("name", flat=True))

        def fake_embeddings(url, headers, json, timeout):
            vectors = []
            for text in json["input"]:
                vector = [0.0] * len(names)
                vector[next(i for i, n in enumerate(names) if f"분류 {n}" in text)] = 1.0
                vectors.append(vector)
            response = MagicMock()
            response.json.return_value = {"data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}
            return response

        post.side_effect = fake_embeddings
        result, source = recommend_with_meta(self.book)
        self.assertEqual(source, "gms")
        self.assertTrue(all(b.category_id == self.book.category_id for b in result))
        calls = post.call_count
        self.assertGreater(calls, 1)  # 100권 단위 배치 요청
        recommendations._memory_index.clear()
        recommend(self.book)
        self.assertEqual(post.call_count, calls)  # pickle 캐시 덕분에 재요청 없음

    @patch.dict("os.environ", {"GMS_KEY": "test", "GMS_URL": "https://example.invalid/v1"})
    @patch("books.recommendations.requests.post", side_effect=recommendations.requests.ConnectionError)
    def test_network_error_falls_back_safely(self, post):
        result, source = recommend_with_meta(self.book)
        self.assertEqual(source, "local")
        self.assertEqual(len(result), 3)
        self.assertEqual(self.client.get(f"/books/{self.book.pk}/").status_code, 200)
        self.assertEqual(post.call_count, 1)  # 쿨다운 동안 GMS 재시도 안 함

    def test_rule_based_when_everything_fails(self):
        with patch.object(recommendations, "get_index", side_effect=RuntimeError):
            result, source = recommend_with_meta(self.book)
        self.assertEqual(source, "rule")
        self.assertEqual(len(result), 3)


class CsrfJsonTests(TestCase):
    fixtures = ["categories", "books"]

    def test_ajax_csrf_failure_is_json(self):
        client = self.client_class(enforce_csrf_checks=True)
        response = client.post("/books/1/thread/1/likes/", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 403)
        self.assertIn("error", response.json())

    def test_anonymous_page_sets_csrf_cookie(self):
        page = self.client.get("/books/")  # 폼이 없는 비로그인 화면
        self.assertIn("csrftoken", page.cookies)
