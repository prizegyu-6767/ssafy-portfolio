"""Tool 실패 코드 (설계서 §2.6). 새 코드는 함부로 추가하지 않는다."""
from enum import Enum


class ToolError(str, Enum):
    NO_RESULT = "NO_RESULT"
    NO_RATE = "NO_RATE"
    NO_LIMIT_INFO = "NO_LIMIT_INFO"
    NO_TERM_OPTION = "NO_TERM_OPTION"
    FREE_RSRV = "FREE_RSRV"
    AMBIGUOUS_REGION = "AMBIGUOUS_REGION"
    API_KEY_MISSING = "API_KEY_MISSING"
    UPSTREAM_TIMEOUT = "UPSTREAM_TIMEOUT"
    RATE_LIMITED = "RATE_LIMITED"
    INVALID_INPUT = "INVALID_INPUT"


# 사용자에게 보여줄 한 줄 메시지
MESSAGES = {
    ToolError.NO_RESULT: "조건에 맞는 결과를 찾지 못했습니다.",
    ToolError.NO_RATE: "금리가 공시되지 않아 계산에서 제외했습니다.",
    ToolError.NO_LIMIT_INFO: "한도가 공시되지 않았습니다. 창구 확인이 필요합니다.",
    ToolError.NO_TERM_OPTION: "요청하신 기간에 해당하는 금리 옵션이 없습니다.",
    ToolError.FREE_RSRV: "자유적립식 상품이라 정액 기준으로 계산하지 않았습니다.",
    ToolError.AMBIGUOUS_REGION: "어느 지역을 말씀하시는지 알려주세요.",
    ToolError.API_KEY_MISSING: "서비스 설정이 완료되지 않았습니다. 관리자에게 문의해 주세요.",
    ToolError.UPSTREAM_TIMEOUT: "외부 서버 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.",
    ToolError.RATE_LIMITED: "조회 한도에 도달했습니다. 잠시 후 다시 시도해 주세요.",
    ToolError.INVALID_INPUT: "입력 값을 확인해 주세요.",
}

# 다시 시도해도 결과가 같으므로 재계획하지 않고 바로 안내하는 코드 (F3009, NF3004)
NO_REPLAN = {ToolError.API_KEY_MISSING, ToolError.UPSTREAM_TIMEOUT, ToolError.RATE_LIMITED}
# 사용자에게 되물어야 하는 코드
ASK_USER = {ToolError.AMBIGUOUS_REGION, ToolError.INVALID_INPUT}
