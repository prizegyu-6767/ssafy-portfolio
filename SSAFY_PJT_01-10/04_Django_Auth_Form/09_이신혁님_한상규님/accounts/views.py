from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .forms import (
    CustomAuthenticationForm,
    CustomPasswordChangeForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
)


# F406 : 로그인 (GET : 로그인 화면 / POST : 검증 후 세션 생성)
@require_http_methods(['GET', 'POST'])
def login(request):
    # 이미 로그인한 사용자는 로그인 화면을 볼 필요 없음
    if request.user.is_authenticated:
        return redirect('books:index')

    if request.method == 'POST':
        # AuthenticationForm 은 첫 번째 인자로 request 를 받음
        form = CustomAuthenticationForm(request, request.POST)
        if form.is_valid():
            auth_login(request, form.get_user())
            # @login_required 가 붙여 준 ?next= 주소가 우리 사이트일 때만 그곳으로 이동
            next_url = request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}
            ):
                return redirect(next_url)
            return redirect('books:index')
    else:
        form = CustomAuthenticationForm()
    context = {'form': form}
    return render(request, 'accounts/login.html', context)


# F407 : 로그아웃 (POST 요청만 허용)
@require_POST
def logout(request):
    if request.user.is_authenticated:
        auth_logout(request)
    return redirect('books:index')


# F408 · F418 : 회원가입 (가입 후 바로 로그인)
@require_http_methods(['GET', 'POST'])
def signup(request):
    if request.user.is_authenticated:
        return redirect('books:index')

    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            # 관심 장르 리스트를 콤마 문자열로 바꿔 저장
            user = form.save(commit=False)
            user.interested_genres = ','.join(form.cleaned_data['interested_genres'])
            user.save()
            auth_login(request, user)
            return redirect('books:index')
    else:
        form = CustomUserCreationForm()
    context = {'form': form}
    return render(request, 'accounts/signup.html', context)


# F409 · F418 : 회원정보 수정
@login_required
@require_http_methods(['GET', 'POST'])
def update(request):
    if request.method == 'POST':
        form = CustomUserChangeForm(request.POST, instance=request.user)
        if form.is_valid():
            user = form.save(commit=False)
            user.interested_genres = ','.join(form.cleaned_data['interested_genres'])
            user.save()
            messages.success(request, '회원정보를 수정했습니다.')
            return redirect('books:index')
    else:
        # DB 의 'NOVEL,SCIENCE' 를 리스트로 바꿔 체크된 상태로 보여 줌
        form = CustomUserChangeForm(
            instance=request.user,
            initial={'interested_genres': request.user.get_genre_list()},
        )
    context = {'form': form}
    return render(request, 'accounts/update.html', context)


# F410 : 회원탈퇴 (로그인 사용자 + POST 요청만)
# ※ POST 전용 view 에 @login_required 를 붙이면 로그인 후 ?next= 로 GET 이동 -> 405 가 나므로 직접 확인
@require_POST
def delete(request):
    if request.user.is_authenticated:
        # 순서 주의 : 회원을 먼저 지운 뒤 세션 정리(로그아웃)
        request.user.delete()
        auth_logout(request)
    return redirect('books:index')


# F411 : 비밀번호 변경 (변경 후에도 로그인 유지)
@login_required
@require_http_methods(['GET', 'POST'])
def change_password(request):
    if request.method == 'POST':
        # PasswordChangeForm 은 첫 번째 인자로 "누구의" 비밀번호인지(user) 를 받음
        form = CustomPasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            # 세션을 새 비밀번호 기준으로 갱신해 강제 로그아웃 방지
            update_session_auth_hash(request, user)
            messages.success(request, '비밀번호를 변경했습니다.')
            return redirect('books:index')
    else:
        form = CustomPasswordChangeForm(request.user)
    context = {'form': form}
    return render(request, 'accounts/change_password.html', context)


# F419 : 사용자별 개인 프로필
@login_required
@require_http_methods(['GET'])
def profile(request, username):
    User = get_user_model()
    # 템플릿의 {{ user }} 는 로그인한 사람이므로 'person' 으로 넘김
    person = get_object_or_404(User, username=username)
    context = {'person': person}
    return render(request, 'accounts/profile.html', context)
