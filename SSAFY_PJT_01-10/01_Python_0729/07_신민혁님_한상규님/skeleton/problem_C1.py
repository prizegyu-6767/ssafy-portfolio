from datetime import datetime  # 날짜와 시간을 처리하기 위한 라이브러리
import json  # JSON 파일을 처리하기 위한 라이브러리
from pathlib import Path  # 파일 경로를 처리하기 위한 라이브러리

# 월별 책 정보 모아보고 평균 가격 계산하기
# 아래에 전체 코드 작성
file_path = Path('./data/books_2000.json')

if file_path.exists():
    with file_path.open('r', encoding='utf-8') as file:
        data = json.load(file)

    book_of_month = {month: [] for month in range(1, 13)}
    for item in data:
        month = int(item['pubDate'][5:7])
        book_of_month[month].append(item['priceSales'])

    print('월별 평균 가격 및 도서 수')
    for month, prices in book_of_month.items():
        count = len(prices)
        print(f'{month}월: 평균 가격 {(sum(prices)/count):.2f} (총 {count}권)')
else:
    print(f'파일이 존재하지 않습니다: {file_path}')



# 완료