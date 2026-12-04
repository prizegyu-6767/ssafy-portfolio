import re
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

MAIN_URL = 'https://www.tossinvest.com/'
COMMENT_SELECTOR = "span[style*='--fold-after-lines']"


def get_driver(headless=False):
    options = webdriver.ChromeOptions()
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    options.add_argument('--disable-notifications')
    options.add_argument('--lang=ko-KR')
    if headless:
        options.add_argument('--headless=new')
        options.add_argument('--window-size=1920,1080')

    # 명세서의 webdriver-manager를 사용하되, 실패하면 Selenium Manager로 재시도
    try:
        service = Service(ChromeDriverManager().install())
        return webdriver.Chrome(service=service, options=options)
    except Exception:
        return webdriver.Chrome(options=options)


def open_main(driver):
    driver.get(MAIN_URL)
    WebDriverWait(driver, 15).until(
        EC.presence_of_element_located((By.TAG_NAME, 'body'))
    )


def close_popups(driver):
    time.sleep(0.8)
    for button in driver.find_elements(By.XPATH, "//button[@aria-label='닫기']"):
        try:
            if button.is_displayed():
                driver.execute_script('arguments[0].click();', button)
        except Exception:
            pass


def search_company(driver, company_name):
    close_popups(driver)
    driver.execute_script('document.activeElement.blur(); document.body.focus();')
    ActionChains(driver).send_keys('/').perform()

    search_input = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located(
            (By.XPATH, "//input[@placeholder='검색어를 입력해주세요']")
        )
    )
    search_input.clear()
    search_input.send_keys(company_name)
    time.sleep(1.0)

    # 수업 코드와 동일하게 Enter를 누르면 검색 결과 최상단 종목을 선택한다.
    search_input.send_keys(Keys.ENTER)
    WebDriverWait(driver, 15).until(EC.url_contains('/stocks/'))


def get_stock_code(driver):
    WebDriverWait(driver, 15).until(EC.url_contains('/stocks/'))
    match = re.search(r'/stocks/([^/]+)', driver.current_url)
    if not match:
        raise TimeoutException('종목 코드를 URL에서 찾지 못했습니다.')
    return match.group(1)


def get_actual_company_name(driver, fallback):
    """종목 상세 페이지의 메타/타이틀에서 실제 매칭 종목명을 얻는다."""
    candidates = []

    try:
        meta = driver.find_element(By.CSS_SELECTOR, "meta[property='og:title']")
        candidates.append(meta.get_attribute('content') or '')
    except Exception:
        pass

    candidates.append(driver.title or '')

    # 예: '삼성전자 주가 ... | 토스증권', '삼성전자 | 토스증권'
    for text in candidates:
        text = text.strip()
        if not text:
            continue
        first = re.split(r'\s*[|｜]\s*', text)[0].strip()
        first = re.sub(r'\s+(주가|종목).*$', '', first).strip()
        if first and '토스증권' not in first:
            return first[:100]

    return fallback


def open_community(driver, stock_code):
    driver.get(f'https://www.tossinvest.com/stocks/{stock_code}/community')
    WebDriverWait(driver, 15).until(
        EC.presence_of_element_located((By.TAG_NAME, 'body'))
    )


def _find_scroll_container(driver):
    try:
        return driver.find_element(
            By.CSS_SELECTOR,
            "div[data-id^='base-ui-'][data-id$='-viewport']",
        )
    except Exception:
        return None


def _read_visible_comments(driver, comments):
    for span in driver.find_elements(By.CSS_SELECTOR, COMMENT_SELECTOR):
        text = span.text.strip()
        if text and text not in comments:
            comments.append(text)


def collect_comments(driver, limit=20, max_scroll=35):
    try:
        WebDriverWait(driver, 12).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, COMMENT_SELECTOR))
        )
    except TimeoutException:
        return []

    comments = []
    scroll_container = _find_scroll_container(driver)
    previous_count = -1
    stagnant = 0

    for _ in range(max_scroll):
        _read_visible_comments(driver, comments)
        print(f'[수집] {len(comments)}/{limit}개')
        if len(comments) >= limit:
            break

        if len(comments) == previous_count:
            stagnant += 1
            if stagnant >= 5:
                break
        else:
            stagnant = 0
        previous_count = len(comments)

        if scroll_container is not None:
            try:
                scroll_container.click()
                scroll_container.send_keys(Keys.END)
            except Exception:
                scroll_container = None
        else:
            driver.execute_script('window.scrollTo(0, document.body.scrollHeight);')
        time.sleep(1.2)

    return comments[:limit]


def fetch_company_comments(company_name, limit=20, headless=False):
    """회사 검색 -> 최상단 종목 선택 -> 커뮤니티 댓글 수집 결과를 반환한다."""
    driver = get_driver(headless=headless)
    try:
        open_main(driver)
        search_company(driver, company_name)
        stock_code = get_stock_code(driver)
        actual_name = get_actual_company_name(driver, company_name)
        print(f'[선택] {actual_name} ({stock_code})')

        open_community(driver, stock_code)
        comments = collect_comments(driver, limit=limit)
        return {
            'actual_company_name': actual_name,
            'stock_code': stock_code,
            'comments': comments,
        }
    except TimeoutException:
        return {
            'actual_company_name': '',
            'stock_code': '',
            'comments': [],
        }
    finally:
        driver.quit()
