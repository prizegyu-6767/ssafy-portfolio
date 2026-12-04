import pytest
from django.core.management import call_command
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """Postman 처럼 JSON 을 받는 API 클라이언트"""
    return APIClient()


@pytest.fixture
def loaded_db(db):
    """제공된 fixture 4종을 테스트 DB 에 적재"""
    call_command('loaddata', 'categories', 'books', 'threads', 'comments', verbosity=0)
