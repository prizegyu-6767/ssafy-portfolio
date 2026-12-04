"""카페 앱과 색인 스크립트에서 공유하는 API/파일 경로 설정."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / 'cafes_100.json'
load_dotenv(ROOT / '.env')
GMS_BASE_URL = 'https://gms.ssafy.io/gmsapi/api.openai.com/v1/'
CHAT_MODEL = os.getenv('CHAT_MODEL', 'gpt-4o-mini')
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'text-embedding-3-small')
_db_path = Path(os.getenv('CHROMA_PATH', 'chroma_db'))
DB_PATH = _db_path if _db_path.is_absolute() else ROOT / _db_path

def get_api_config():
    gms = os.getenv('GMS_KEY', '').strip()
    direct = os.getenv('OPENAI_API_KEY', '').strip()
    if gms:
        return {'api_key': gms, 'base_url': os.getenv('GMS_BASE_URL', GMS_BASE_URL)}
    if direct:
        return {'api_key': direct, 'base_url': 'https://api.openai.com/v1/'}
    raise ValueError('프로젝트 .env에 GMS_KEY 또는 OPENAI_API_KEY를 설정하세요.')

def get_embedding_function():
    from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
    config = get_api_config()
    # Chroma가 저장하는 설정에는 키 값 대신 환경변수 이름만 남깁니다.
    os.environ['CAFE_EMBEDDING_API_KEY'] = config['api_key']
    # Chroma 1.5.9는 OPENAI_API_KEY가 빈 값이어도 그 이름을 우선합니다.
    # 선택한 제공자의 키를 명시하고, 저장 설정에는 전용 환경변수 이름만 남깁니다.
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='Direct api_key configuration.*', category=DeprecationWarning)
        embedding = OpenAIEmbeddingFunction(api_key=config['api_key'],
            api_key_env_var='CAFE_EMBEDDING_API_KEY', api_base=config['base_url'],
            model_name=EMBEDDING_MODEL)
    embedding.api_key_env_var = 'CAFE_EMBEDDING_API_KEY'
    return embedding

def get_openai_client():
    from openai import OpenAI
    return OpenAI(**get_api_config(), timeout=45, max_retries=1)

def get_chroma_client():
    import chromadb
    return chromadb.PersistentClient(path=str(DB_PATH))

# 수집·색인·검색 공통 설정. 실행 프로세스 재시작 후 반영됩니다.
def _env_int(name, default, minimum=1):
    value = int(os.getenv(name, str(default)))
    if value < minimum:
        raise ValueError(f'{name} 값은 {minimum} 이상이어야 합니다.')
    return value

CHUNK_SIZE = _env_int('CHUNK_SIZE', 1000)
CHUNK_OVERLAP = _env_int('CHUNK_OVERLAP', 200, 0)
if CHUNK_OVERLAP >= CHUNK_SIZE:
    raise ValueError('CHUNK_OVERLAP은 CHUNK_SIZE보다 작아야 합니다.')
TOP_K = _env_int('TOP_K', 3)
SEARCH_LIMIT = 3
WIKI_CONTACT = os.getenv('WIKI_CONTACT', '').strip()
WIKI_INTERVAL = max(0.1, float(os.getenv('WIKI_INTERVAL', '0.5')))
CACHE_TTL_SECONDS = _env_int('CACHE_TTL_SECONDS', 604800)
_cache_path = Path(os.getenv('CAFE_CACHE_PATH', 'cafe_cache.sqlite3'))
CACHE_PATH = _cache_path if _cache_path.is_absolute() else ROOT / _cache_path
TPO_MAX_DOCS = 4
TPO_DOC_CHARS = 10000
