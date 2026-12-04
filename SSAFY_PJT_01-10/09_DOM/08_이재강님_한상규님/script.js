// 제공된 작가, 분류, 도서 데이터
const categories = categoryRawData
const authors = authorRawData
const books = bookRawData

const pageSize = 12
const fallbackCover = 'stack-of-books.png'
const favorites = new Set()

const tabs = {
  home: {
    button: document.querySelector('#home-nav'),
    panel: document.querySelector('#home-container'),
  },
  create: {
    button: document.querySelector('#create-nav'),
    panel: document.querySelector('#create-container'),
  },
  favorites: {
    button: document.querySelector('#favorites-nav'),
    panel: document.querySelector('#favorites-container'),
  },
}

const bookList = document.querySelector('#book-list-row')
const favoriteList = document.querySelector('#favorites-list-row')
const searchForm = document.querySelector('#search-form')
const searchInput = document.querySelector('#search-input')
const searchStatus = document.querySelector('#search-status')
const createForm = document.querySelector('#create-form')
const createErrors = document.querySelector('#create-book-errors')
const pagingNav = document.querySelector('#paging-nav')
const pageList = pagingNav.querySelector('.pagination')
const modal = document.querySelector('#book-details-modal')

let page = 1
let search = null

function nameById(items, id) {
  return items.find((item) => item.id === id)?.name ?? ''
}

function setCover(image, book) {
  image.alt = `${book.title} 표지`
  image.onerror = () => {
    image.onerror = null
    image.src = fallbackCover
  }
  image.src = book.cover || fallbackCover
}

function makeElement(tag, className, content) {
  const element = document.createElement(tag)
  element.className = className
  if (content !== undefined) {
    element.textContent = content
  }
  return element
}

function updateFavoriteButton(button, book) {
  const selected = favorites.has(book)
  button.textContent = selected ? '★ 즐겨찾기 해제' : '☆ 즐겨찾기'
  button.classList.toggle('btn-warning', selected)
  button.classList.toggle('btn-outline-secondary', !selected)
  button.setAttribute('aria-pressed', String(selected))
}

function createBookCard(book) {
  const column = makeElement('div', 'col-12 col-sm-6 col-md-4 col-lg-3')
  const card = makeElement('article', 'card h-100 shadow-sm')
  const cover = makeElement('img', 'card-img-top book-cover')
  cover.loading = 'lazy'
  setCover(cover, book)

  const body = makeElement('div', 'card-body d-flex flex-column')
  const title = makeElement('h3', 'card-title h5', book.title)
  const author = nameById(authors, book.authorId)
  const category = nameById(categories, book.categoryId)
  const metadata = makeElement('p', 'small text-body-secondary', [author, category].filter(Boolean).join(' · '))
  const description = makeElement('p', 'card-text book-description', book.description)
  const controls = makeElement('div', 'd-flex flex-wrap gap-2 mt-auto')
  const details = makeElement('button', 'btn btn-sm btn-outline-primary', '상세보기')
  details.type = 'button'
  details.dataset.bsToggle = 'modal'
  details.dataset.bsTarget = '#book-details-modal'
  details.addEventListener('click', () => fillDetails(book))

  const favorite = makeElement('button', 'btn btn-sm')
  favorite.type = 'button'
  updateFavoriteButton(favorite, book)
  favorite.addEventListener('click', () => {
    if (favorites.has(book)) {
      favorites.delete(book)
    } else {
      favorites.add(book)
    }

    updateFavoriteButton(favorite, book)
    if (favoriteList.contains(favorite)) {
      if (favorites.size === 0) {
        showTab('home')
      } else {
        renderFavorites()
      }
    }
  })

  controls.append(details, favorite)
  body.append(title, metadata, description, controls)
  card.append(cover, body)
  column.append(card)
  return column
}

function renderBooks(container, items, emptyMessage) {
  container.replaceChildren()
  if (items.length === 0) {
    container.append(makeElement('p', 'text-body-secondary mb-0', emptyMessage))
    return
  }
  for (const book of items) {
    container.append(createBookCard(book))
  }
}

function renderFavorites() {
  renderBooks(favoriteList, books.filter((book) => favorites.has(book)), '즐겨찾기에 추가한 도서가 없습니다.')
}

function showTab(name) {
  for (const [tabName, { button, panel }] of Object.entries(tabs)) {
    const active = tabName === name
    panel.classList.toggle('d-none', !active)
    button.classList.toggle('active', active)
    if (active) {
      button.setAttribute('aria-current', 'page')
    } else {
      button.removeAttribute('aria-current')
    }
  }

  if (name === 'home') {
    renderHome()
  }
  if (name === 'favorites') {
    renderFavorites()
  }
}

function searchableValue(book, field) {
  if (field === 'author') {
    return nameById(authors, book.authorId)
  }
  if (field === 'category') {
    return nameById(categories, book.categoryId)
  }
  return book.title
}

function renderHome() {
  if (search) {
    const results = books.filter((book) =>
      searchableValue(book, search.field).toLowerCase().includes(search.term)
    )
    renderBooks(bookList, results, '검색 결과가 없습니다.')
    searchStatus.textContent = `검색 결과 ${results.length}권`
    renderPagination(0)
    return
  }

  searchStatus.textContent = `전체 ${books.length}권`
  const start = (page - 1) * pageSize
  renderBooks(bookList, books.slice(start, start + pageSize), '등록된 도서가 없습니다.')
  renderPagination(Math.ceil(books.length / pageSize))
}

function renderPagination(pageCount) {
  pageList.replaceChildren()
  pagingNav.classList.toggle('d-none', pageCount <= 1)
  if (pageCount <= 1) {
    return
  }

  addPageButton('이전', page - 1, page === 1)
  for (let number = 1; number <= pageCount; number += 1) {
    addPageButton(String(number), number, false, page === number)
  }
  addPageButton('다음', page + 1, page === pageCount)
}

function addPageButton(label, number, disabled, active = false) {
  const item = makeElement('li', 'page-item')
  item.classList.toggle('active', active)
  const button = makeElement('button', 'page-link', label)
  button.type = 'button'
  button.disabled = disabled
  if (active) {
    button.setAttribute('aria-current', 'page')
  }
  button.addEventListener('click', () => {
    page = number
    renderHome()
    pageList.querySelector('[aria-current="page"]').focus()
  })
  item.append(button)
  pageList.append(item)
}

function fillDetails(book) {
  modal.querySelector('#book-details-title').textContent = book.title
  modal.querySelector('#book-details-author').textContent = nameById(authors, book.authorId)
  modal.querySelector('#book-details-description').textContent = book.description
  setCover(modal.querySelector('#book-details-cover'), book)
}

function findOrAddId(items, name) {
  const existing = items.find((item) => item.name === name)
  if (existing) {
    return existing.id
  }

  const id = Math.max(0, ...items.map((item) => item.id)) + 1
  items.push({ id, name })
  return id
}

for (const [name, { button }] of Object.entries(tabs)) {
  button.addEventListener('click', () => showTab(name))
}

searchForm.addEventListener('submit', (event) => {
  event.preventDefault()
  const term = searchInput.value.trim()
  if (!term) {
    alert('검색어를 입력하세요.')
    searchInput.focus()
    return
  }

  search = { field: searchForm.elements.field.value, term: term.toLowerCase() }
  page = 1
  renderHome()
})

searchForm.addEventListener('reset', () => {
  search = null
  page = 1
  renderHome()
})

createForm.addEventListener('submit', (event) => {
  event.preventDefault()
  const title = document.querySelector('#title-input').value.trim()
  const author = document.querySelector('#author-input').value.trim()
  const imageUrl = document.querySelector('#img-input').value.trim()
  const description = document.querySelector('#desc-input').value.trim()
  const category = document.querySelector('#category-input').value.trim()

  const required = [
    [title, '제목을 입력하세요.'],
    [author, '작가를 입력하세요.'],
    [description, '소개를 입력하세요.'],
    [category, '분류를 입력하세요.'],
  ]
  createErrors.replaceChildren()
  for (const [value, message] of required) {
    if (!value) {
      createErrors.append(makeElement('li', '', message))
    }
  }
  if (createErrors.childElementCount > 0) {
    return
  }

  books.unshift({
    title,
    description,
    cover: imageUrl.startsWith('http') ? imageUrl : '',
    authorId: findOrAddId(authors, author),
    categoryId: findOrAddId(categories, category),
  })

  createForm.reset()
  searchForm.reset()
  showTab('home')
})

showTab('home')
