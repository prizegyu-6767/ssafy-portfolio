/* ==========================================================================
   ThRead — 인기 쓰레드 페이지 전환
   Bootstrap이 메뉴, Carousel, Modal을 처리합니다.
   이 파일은 예시 게시글 6개를 페이지당 3개씩 나누어 표시합니다.
   ========================================================================== */

const pageButtons = document.querySelectorAll("[data-thread-target]");
const threadCards = document.querySelectorAll("[data-thread-page]");

// 페이지 번호를 누르면 해당 페이지의 카드만 표시합니다.
pageButtons.forEach((button) => {
  button.addEventListener("click", () => {
    const selectedPage = button.dataset.threadTarget;

    threadCards.forEach((card) => {
      card.hidden = card.dataset.threadPage !== selectedPage;
    });

    // 현재 페이지의 배경색과 스크린 리더 안내를 갱신합니다.
    pageButtons.forEach((pageButton) => {
      const isActive = pageButton === button;
      const pageItem = pageButton.closest(".page-item");

      pageItem.classList.toggle("active", isActive);

      if (isActive) {
        pageButton.setAttribute("aria-current", "page");
      } else {
        pageButton.removeAttribute("aria-current");
      }
    });
  });
});
