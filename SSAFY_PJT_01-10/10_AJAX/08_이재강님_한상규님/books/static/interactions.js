/**
 * ThRead 공통 비동기 상호작용 (base.html 에서 axios 다음에 로드)
 *
 *  F1001 팔로우        [data-action="follow"]          POST → is_followed / followers_count / followings_count
 *  F1002 좋아요        [data-action="like"]            POST → is_liked / likes_count
 *  F1003 댓글 생성     #comment-form (submit)          POST → comment / comments_count
 *        댓글 삭제     [data-action="comment-delete"]  POST → comment_pk / comments_count  (이벤트 위임)
 *  F1004 분류 필터     .category-link (#category-filter) GET → books[] / count / category
 *
 * 사용자 입력이 들어가는 문자열은 모두 textContent 로만 넣는다(XSS 방지).
 */
(() => {
  'use strict'

  // ---------------------------------------------------------------- 공통 ----
  const getCookie = (name) => {
    const found = document.cookie
      .split(';')
      .map((c) => c.trim())
      .find((c) => c.startsWith(`${name}=`))
    return found ? decodeURIComponent(found.slice(name.length + 1)) : ''
  }

  const csrfToken = () =>
    getCookie('csrftoken') ||
    document.querySelector('meta[name="csrf-token"]')?.content ||
    document.querySelector('input[name="csrfmiddlewaretoken"]')?.value ||
    ''

  // axios 기본값도 Django 쿠키·헤더 이름에 맞춘다(axios 기본은 XSRF-TOKEN / X-XSRF-TOKEN).
  axios.defaults.xsrfCookieName = 'csrftoken'
  axios.defaults.xsrfHeaderName = 'X-CSRFToken'

  const http = axios.create({
    headers: { 'X-Requested-With': 'XMLHttpRequest' },
  })

  // 모든 POST 요청 헤더에 X-CSRFToken 을 붙인다.
  const post = (url, data = new FormData()) =>
    http.post(url, data, { headers: { 'X-CSRFToken': csrfToken() } })

  const handleError = (error, fallback = '요청을 처리하지 못했습니다.') => {
    const status = error.response?.status
    const data = error.response?.data || {}
    if (status === 401) {
      if (confirm(`${data.error || '로그인이 필요합니다.'}\n로그인 페이지로 이동할까요?`)) {
        window.location.href = data.login_url || '/accounts/login/'
      }
      return
    }
    alert(data.error || fallback)
  }

  // 같은 버튼을 연타해 토글이 꼬이지 않도록 요청 중에는 비활성화
  const withBusy = async (element, task) => {
    if (element.dataset.busy === 'true') return
    element.dataset.busy = 'true'
    element.disabled = true
    try {
      await task()
    } finally {
      element.dataset.busy = 'false'
      element.disabled = false
    }
  }

  const setText = (selector, value) => {
    const el = document.querySelector(selector)
    if (el) el.textContent = value
  }

  // ------------------------------------------------------- F1001 팔로우 ----
  const renderFollowButton = (button, isFollowed) => {
    button.textContent = isFollowed ? '언팔로우' : '팔로우'
    button.classList.toggle('btn-outline-success', isFollowed)
    button.classList.toggle('btn-success', !isFollowed)
    button.setAttribute('aria-pressed', String(isFollowed))
  }

  const toggleFollow = (button) =>
    withBusy(button, async () => {
      try {
        const { data } = await post(button.dataset.url)
        renderFollowButton(button, data.is_followed)
        setText('#followers-count', data.followers_count)
        setText('#followings-count', data.followings_count)
      } catch (error) {
        handleError(error, '팔로우 요청을 처리하지 못했습니다.')
      }
    })

  // ------------------------------------------------------- F1002 좋아요 ----
  const renderLikeButton = (button, isLiked) => {
    button.classList.toggle('btn-success', isLiked)
    button.classList.toggle('btn-outline-success', !isLiked)
    button.setAttribute('aria-pressed', String(isLiked))
    const icon = button.querySelector('.like-icon')
    const label = button.querySelector('.like-label')
    if (icon) icon.textContent = isLiked ? '♥' : '♡'
    if (label) label.textContent = isLiked ? '좋아요 취소' : '좋아요'
  }

  const toggleLike = (button) =>
    withBusy(button, async () => {
      try {
        const { data } = await post(button.dataset.url)
        renderLikeButton(button, data.is_liked)
        setText('#likes-count', data.likes_count)
      } catch (error) {
        handleError(error, '좋아요 요청을 처리하지 못했습니다.')
      }
    })

  // --------------------------------------------------------- F1003 댓글 ----
  const NO_COMMENTS_ID = 'no-comments'

  // comments.html 과 같은 구조의 댓글 요소를 만든다.
  const buildComment = (comment) => {
    const item = document.createElement('div')
    item.id = `comment-${comment.comment_pk}`
    item.className = 'comment-item d-flex flex-row align-items-baseline gap-2 mb-2'

    const content = document.createElement('p')
    content.className = 'comment-content mb-0'
    content.textContent = comment.content

    const author = document.createElement('small')
    const authorLink = document.createElement('a')
    authorLink.href = comment.profile_url
    authorLink.textContent = `(${comment.username})`
    author.appendChild(authorLink)

    const createdAt = document.createElement('small')
    createdAt.className = 'text-body-secondary'
    createdAt.textContent = comment.created_at

    const deleteButton = document.createElement('button')
    deleteButton.type = 'button'
    deleteButton.className = 'btn btn-sm btn-outline-danger'
    deleteButton.dataset.action = 'comment-delete'
    deleteButton.dataset.url = comment.delete_url
    deleteButton.textContent = '삭제'

    item.append(content, author, createdAt, deleteButton)
    return item
  }

  const syncEmptyMessage = (list) => {
    const hasComments = list.querySelector('.comment-item') !== null
    const empty = document.getElementById(NO_COMMENTS_ID)
    if (hasComments && empty) empty.remove()
    if (!hasComments && !empty) {
      const p = document.createElement('p')
      p.id = NO_COMMENTS_ID
      p.textContent = '작성된 댓글이 없습니다.'
      list.appendChild(p)
    }
  }

  const createComment = async (form) => {
    const list = document.getElementById('comment-list')
    const input = form.querySelector('[name="content"]')
    const submit = form.querySelector('[type="submit"]')
    if (!input.value.trim()) {
      input.focus()
      return
    }
    await withBusy(submit, async () => {
      try {
        const { data } = await post(form.action, new FormData(form))
        list.appendChild(buildComment(data.comment))
        syncEmptyMessage(list)
        setText('#comments-count', data.comments_count)
        form.reset()
        input.focus()
      } catch (error) {
        handleError(error, '댓글을 작성하지 못했습니다.')
      }
    })
  }

  const deleteComment = (button) =>
    withBusy(button, async () => {
      if (!confirm('댓글을 삭제할까요?')) return
      try {
        const { data } = await post(button.dataset.url)
        document.getElementById(`comment-${data.comment_pk}`)?.remove()
        const list = document.getElementById('comment-list')
        if (list) syncEmptyMessage(list)
        setText('#comments-count', data.comments_count)
      } catch (error) {
        handleError(error, '댓글을 삭제하지 못했습니다.')
      }
    })

  // ---------------------------------------------------- F1004 분류 필터 ----
  const buildBookCard = (book) => {
    const col = document.createElement('div')
    col.className = 'col'

    const card = document.createElement('div')
    card.className = 'card book-card h-100'

    if (book.cover) {
      const img = document.createElement('img')
      img.loading = 'lazy'
      img.src = book.cover
      img.className = 'card-img-top'
      img.alt = `${book.title} 표지`
      card.appendChild(img)
    }

    const body = document.createElement('div')
    body.className = 'card-body'

    const title = document.createElement('h5')
    title.className = 'card-title'
    title.textContent = book.title

    const text = document.createElement('p')
    text.className = 'card-text'
    text.textContent = book.description

    const subtitle = document.createElement('h6')
    subtitle.className = 'card-subtitle mb-2'
    const link = document.createElement('a')
    link.href = book.detail_url
    link.className = 'btn btn-success'
    link.textContent = 'Detail'
    subtitle.appendChild(link)

    body.append(title, text, subtitle)
    card.appendChild(body)
    col.appendChild(card)
    return col
  }

  const renderBooks = (list, books) => {
    const fragment = document.createDocumentFragment()
    if (books.length === 0) {
      const empty = document.createElement('div')
      empty.id = 'no-books'
      empty.textContent = '등록된 도서가 없습니다.'
      fragment.appendChild(empty)
    } else {
      books.forEach((book) => fragment.appendChild(buildBookCard(book)))
    }
    list.replaceChildren(fragment)
  }

  const setActiveCategory = (activeLink) => {
    document.querySelectorAll('.category-link').forEach((link) => {
      const isActive = link === activeLink
      link.classList.toggle('active', isActive)
      link.classList.toggle('btn-success', isActive)
      link.classList.toggle('btn-outline-success', !isActive)
      if (isActive) link.setAttribute('aria-current', 'true')
      else link.removeAttribute('aria-current')
    })
  }

  let latestFilter = 0 // 빠르게 여러 분류를 누를 때 마지막 요청 결과만 반영
  const filterBooks = async (link) => {
    const list = document.getElementById('books-list')
    if (!list) return
    const sequence = ++latestFilter
    setActiveCategory(link)
    list.setAttribute('aria-busy', 'true')
    try {
      const { data } = await http.get(list.dataset.url, {
        params: { category: link.dataset.categoryId },
      })
      if (sequence !== latestFilter) return
      renderBooks(list, data.books)
      setText('#books-count', data.count)
      setText('#books-category', data.category.name)
      // 새로고침해도 선택한 분류가 유지되도록 주소만 바꾼다(페이지 이동 없음).
      history.replaceState(null, '', link.href)
    } catch (error) {
      if (sequence === latestFilter) handleError(error, '도서 목록을 불러오지 못했습니다.')
    } finally {
      if (sequence === latestFilter) list.removeAttribute('aria-busy')
    }
  }

  // ------------------------------------------------- 이벤트 위임(단일 진입점) ----
  // 동적으로 추가된 댓글의 삭제 버튼도 document 에 위임했기 때문에 바로 동작한다.
  document.addEventListener('click', (event) => {
    const categoryLink = event.target.closest('.category-link')
    if (categoryLink) {
      event.preventDefault()
      filterBooks(categoryLink)
      return
    }

    const actionButton = event.target.closest('[data-action]')
    if (!actionButton) return
    switch (actionButton.dataset.action) {
      case 'follow':
        toggleFollow(actionButton)
        break
      case 'like':
        toggleLike(actionButton)
        break
      case 'comment-delete':
        deleteComment(actionButton)
        break
    }
  })

  document.addEventListener('submit', (event) => {
    const form = event.target
    if (form.id !== 'comment-form') return
    event.preventDefault()
    createComment(form)
  })
})()
