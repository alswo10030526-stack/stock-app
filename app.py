from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
import html as html_lib
import json
import re
import time
import urllib.parse
import urllib.request

import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf

from experts_engine import EXPERT_GROUPS, GROUP_DESCRIPTIONS, evaluate_all_experts
from free_data_providers import (
    fetch_naver_kr_full_fallback,
    fetch_naver_world_fallback,
    fetch_sec_edgar_financials,
    fetch_sec_ticker_cik_map,
)
from market_insights import (
    CURATED_MARKET_SHARES,
    build_3y_forecast,
    compute_peer_market_share,
    fetch_fx_rates_to_usd,
    get_default_peers,
)

st.set_page_config(
    page_title="글로벌 투자 대가 & 애널리스트 종목 분석기 v5",
    page_icon="📊",
    layout="wide",
)

# 모바일·태블릿·PC 공용 반응형 가독성 CSS
st.html(
    """
    <style>
    /* 한글 단어 단위 줄바꿈으로 어색한 글자 끊김 방지 */
    html, body, [class*="st-"] {
        word-break: keep-all;
        overflow-wrap: break-word;
    }

    /* 탭 바: 모바일에서도 깨지지 않고 부드럽게 가로 스크롤 */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.35rem;
        overflow-x: auto;
        flex-wrap: nowrap;
        -webkit-overflow-scrolling: touch;
        scrollbar-width: none;
    }
    .stTabs [data-baseweb="tab-list"]::-webkit-scrollbar {
        display: none;
    }
    .stTabs [data-baseweb="tab"] {
        white-space: nowrap;
        padding-left: 0.75rem;
        padding-right: 0.75rem;
        font-weight: 600;
    }

    /* 모바일 (스마트폰 <= 768px) 가독성 최적화 */
    @media (max-width: 768px) {
        .block-container {
            padding-top: 0.9rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-bottom: 2.5rem !important;
        }
        h1 {
            font-size: 1.45rem !important;
            line-height: 1.3 !important;
            margin-bottom: 0.25rem !important;
        }
        h2 {
            font-size: 1.2rem !important;
            line-height: 1.35 !important;
        }
        h3 {
            font-size: 1.05rem !important;
            line-height: 1.35 !important;
        }
        h4 {
            font-size: 0.98rem !important;
            line-height: 1.35 !important;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.22rem !important;
            line-height: 1.25 !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.8rem !important;
        }
        [data-testid="stMetricDelta"] {
            font-size: 0.78rem !important;
        }
        .stButton > button {
            min-height: 2.65rem;
            font-size: 0.92rem !important;
        }
        .stTabs [data-baseweb="tab"] {
            font-size: 0.88rem !important;
            padding-left: 0.55rem !important;
            padding-right: 0.55rem !important;
        }
    }
    </style>
    """
)


# ─────────────────────────────────────────────────────────────────────────────
# 1. 한국 시총 TOP 50+ & 글로벌 주요 종목 한글 검색 매핑 (즉시 변환 + 공식 한글명 표시)
# ─────────────────────────────────────────────────────────────────────────────
# (정규화 키 -> (티커, 공식 표시명))
KR_STOCK_CATALOG: list[tuple[str, str, list[str]]] = [
    # 코스피 시가총액 상위 50+ (우선주 포함)
    ("005930.KS", "삼성전자", ["삼성전자", "삼전"]),
    ("000660.KS", "SK하이닉스", ["SK하이닉스", "하이닉스", "에스케이하이닉스"]),
    ("005935.KS", "삼성전자우", ["삼성전자우", "삼전우"]),
    ("402340.KS", "SK스퀘어", ["SK스퀘어", "에스케이스퀘어"]),
    ("373220.KS", "LG에너지솔루션", ["LG에너지솔루션", "LG엔솔", "엘지엔솔", "엘지에너지솔루션"]),
    ("005380.KS", "현대차", ["현대차", "현대자동차"]),
    ("207940.KS", "삼성바이오로직스", ["삼성바이오로직스", "삼성바이오", "삼바"]),
    ("009150.KS", "삼성전기", ["삼성전기"]),
    ("105560.KS", "KB금융", ["KB금융", "국민은행", "케이비금융"]),
    ("068270.KS", "셀트리온", ["셀트리온"]),
    ("032830.KS", "삼성생명", ["삼성생명"]),
    ("028260.KS", "삼성물산", ["삼성물산"]),
    ("055550.KS", "신한지주", ["신한지주", "신한금융", "신한은행"]),
    ("000270.KS", "기아", ["기아", "기아차", "기아자동차"]),
    ("086790.KS", "하나금융지주", ["하나금융지주", "하나금융", "하나은행"]),
    ("006400.KS", "삼성SDI", ["삼성SDI", "삼성에스디아이"]),
    ("012450.KS", "한화에어로스페이스", ["한화에어로스페이스", "한화에어로"]),
    ("012330.KS", "현대모비스", ["현대모비스", "모비스"]),
    ("034020.KS", "두산에너빌리티", ["두산에너빌리티", "두산에너"]),
    ("329180.KS", "HD현대중공업", ["HD현대중공업", "현대중공업"]),
    ("035420.KS", "NAVER", ["NAVER", "네이버"]),
    ("034730.KS", "SK", ["SK", "SK그룹", "SK지주"]),
    ("066570.KS", "LG전자", ["LG전자", "엘지전자"]),
    ("316140.KS", "우리금융지주", ["우리금융지주", "우리금융", "우리은행"]),
    ("000810.KS", "삼성화재", ["삼성화재"]),
    ("011200.KS", "HMM", ["HMM", "에이치엠엠"]),
    ("138040.KS", "메리츠금융지주", ["메리츠금융지주", "메리츠금융", "메리츠"]),
    ("005490.KS", "POSCO홀딩스", ["POSCO홀딩스", "포스코홀딩스", "포스코"]),
    ("033780.KS", "KT&G", ["KT&G", "케이티앤지"]),
    ("015760.KS", "한국전력", ["한국전력", "한전"]),
    ("010120.KS", "LS ELECTRIC", ["LS ELECTRIC", "LS일렉트릭", "엘에스일렉트릭"]),
    ("018260.KS", "삼성에스디에스", ["삼성에스디에스", "삼성SDS"]),
    ("096770.KS", "SK이노베이션", ["SK이노베이션", "SK이노"]),
    ("051910.KS", "LG화학", ["LG화학", "엘지화학"]),
    ("180640.KS", "한진칼", ["한진칼"]),
    ("009540.KS", "HD한국조선해양", ["HD한국조선해양", "한국조선해양"]),
    ("298040.KS", "효성중공업", ["효성중공업"]),
    ("086280.KS", "현대글로비스", ["현대글로비스", "글로비스"]),
    ("024110.KS", "기업은행", ["기업은행", "IBK기업은행"]),
    ("010130.KS", "고려아연", ["고려아연"]),
    ("017670.KS", "SK텔레콤", ["SK텔레콤", "SKT", "에스케이텔레콤"]),
    ("042700.KS", "한미반도체", ["한미반도체"]),
    ("003670.KS", "포스코퓨처엠", ["포스코퓨처엠", "포스코케미칼"]),
    ("267260.KS", "HD현대일렉트릭", ["HD현대일렉트릭", "현대일렉트릭"]),
    ("035720.KS", "카카오", ["카카오"]),
    ("003550.KS", "LG", ["LG", "엘지"]),
    ("010140.KS", "삼성중공업", ["삼성중공업"]),
    ("042660.KS", "한화오션", ["한화오션", "대우조선해양"]),
    ("028050.KS", "삼성E&A", ["삼성E&A", "삼성엔지니어링"]),
    ("003490.KS", "대한항공", ["대한항공"]),
    ("010950.KS", "S-Oil", ["S-Oil", "에쓰오일", "에스오일"]),
    ("006800.KS", "미래에셋증권", ["미래에셋증권", "미래에셋"]),
    ("030200.KS", "KT", ["KT", "케이티"]),
    ("323410.KS", "카카오뱅크", ["카카오뱅크", "카뱅"]),
    ("005830.KS", "DB손해보험", ["DB손해보험"]),
    ("047810.KS", "한국항공우주", ["한국항공우주", "KAI"]),
    ("090430.KS", "아모레퍼시픽", ["아모레퍼시픽"]),
    ("003230.KS", "삼양식품", ["삼양식품"]),
    ("000150.KS", "두산", ["두산"]),
    ("259960.KS", "크래프톤", ["크래프톤"]),
    ("272210.KS", "한화시스템", ["한화시스템"]),
    ("005940.KS", "NH투자증권", ["NH투자증권"]),
    ("000720.KS", "현대건설", ["현대건설"]),
    ("267250.KS", "HD현대", ["HD현대"]),
    ("064350.KS", "현대로템", ["현대로템"]),
    ("352820.KS", "하이브", ["하이브"]),
    ("079550.KS", "LIG넥스원", ["LIG넥스원"]),
    ("000100.KS", "유한양행", ["유한양행"]),
    ("005385.KS", "현대차우", ["현대차우"]),
    ("005387.KS", "현대차2우B", ["현대차2우B"]),
    # 코스닥 주요 대형주
    ("196170.KQ", "알테오젠", ["알테오젠"]),
    ("247540.KQ", "에코프로비엠", ["에코프로비엠"]),
    ("086520.KQ", "에코프로", ["에코프로"]),
    ("028300.KQ", "HLB", ["HLB", "에이치엘비"]),
    ("141080.KQ", "리가켐바이오", ["리가켐바이오"]),
    ("277810.KQ", "레인보우로보틱스", ["레인보우로보틱스"]),
    ("145020.KQ", "휴젤", ["휴젤"]),
    ("214150.KQ", "클래시스", ["클래시스"]),
]

GLOBAL_STOCK_ALIASES: list[tuple[str, str, list[str]]] = [
    ("NVDA", "엔비디아 (NVIDIA)", ["엔비디아", "NVIDIA"]),
    ("MSFT", "마이크로소프트 (Microsoft)", ["마이크로소프트", "마소", "MS"]),
    ("AAPL", "애플 (Apple)", ["애플", "APPLE"]),
    ("GOOGL", "구글 / 알파벳 (Alphabet)", ["구글", "알파벳", "GOOGLE"]),
    ("AMZN", "아마존 (Amazon)", ["아마존", "AMAZON"]),
    ("META", "메타 (Meta)", ["메타", "페이스북"]),
    ("TSLA", "테슬라 (Tesla)", ["테슬라", "TESLA"]),
    ("AVGO", "브로드컴 (Broadcom)", ["브로드컴", "BROADCOM"]),
    ("TSM", "TSMC (대만반도체)", ["TSMC", "대만반도체"]),
    ("PLTR", "팔란티어 (Palantir)", ["팔란티어"]),
    ("BKNG", "부킹홀딩스 (Booking)", ["부킹홀딩스", "부킹"]),
    ("MU", "마이크론 (Micron)", ["마이크론"]),
    ("AMD", "AMD", ["에이엠디"]),
    ("ASML", "ASML", ["에이에스엠엘"]),
    ("LLY", "일라이 릴리 (Eli Lilly)", ["일라이릴리", "릴리"]),
    ("VRT", "버티브 (Vertiv)", ["버티브"]),
    ("ANET", "아리스타 네트웍스 (Arista)", ["아리스타", "아리스타네트웍스"]),
    ("COST", "코스트코 (Costco)", ["코스트코"]),
    ("NFLX", "넷플릭스 (Netflix)", ["넷플릭스"]),
    ("ADBE", "어도비 (Adobe)", ["어도비"]),
    ("CPRT", "코파트 (Copart)", ["코파트"]),
    ("ZTS", "조에티스 (Zoetis)", ["조에티스"]),
    ("AZO", "오토존 (AutoZone)", ["오토존"]),
    ("SPGI", "S&P 글로벌 (S&P Global)", ["S&P글로벌"]),
    ("7203.T", "도요타자동차 (Toyota)", ["도요타", "토요타", "TOYOTA"]),
    ("MO", "알트리아 그룹 (Altria)", ["알트리아", "알트리아그룹", "ALTRIA"]),
    ("PM", "필립모리스 (Philip Morris)", ["필립모리스", "PHILIPMORRIS"]),
    ("BTI", "브리티시아메리칸토바코 (BAT)", ["브리티시아메리칸토바코", "BAT"]),
    ("O", "리얼티 인컴 (Realty Income)", ["리얼티인컴", "REALTYINCOME"]),
    ("KO", "코카콜라 (Coca-Cola)", ["코카콜라", "COCACOLA"]),
    ("PEP", "펩시코 (PepsiCo)", ["펩시코", "펩시", "PEPSI"]),
    ("V", "비자 (Visa)", ["비자", "VISA"]),
    ("MA", "마스터카드 (Mastercard)", ["마스터카드", "MASTERCARD"]),
    ("JNJ", "존슨앤존슨 (Johnson & Johnson)", ["존슨앤존슨", "존슨앤드존슨"]),
    ("PG", "프록터앤갬블 (P&G)", ["프록터앤갬블", "P&G"]),
    ("MCD", "맥도날드 (McDonald's)", ["맥도날드"]),
    ("SBUX", "스타벅스 (Starbucks)", ["스타벅스"]),
    ("WMT", "월마트 (Walmart)", ["월마트", "WALMART"]),
    ("BRK-B", "버크셔 해서웨이 (Berkshire B)", ["버크셔해서웨이", "버크셔", "BRK.B", "BRKB"]),
    ("JPM", "JP모건 체이스 (JPMorgan)", ["JP모건", "제이피모건"]),
    ("INTC", "인텔 (Intel)", ["인텔", "INTEL"]),
    ("QCOM", "퀄컴 (Qualcomm)", ["퀄컴", "QUALCOMM"]),
    ("ORCL", "오라클 (Oracle)", ["오라클", "ORACLE"]),
    ("CRM", "세일즈포스 (Salesforce)", ["세일즈포스"]),
    ("XOM", "엑슨모빌 (Exxon Mobil)", ["엑슨모빌"]),
    ("CVX", "셰브론 (Chevron)", ["셰브론"]),
    ("UNH", "유나이티드헬스 (UnitedHealth)", ["유나이티드헬스"]),
    ("NKE", "나이키 (Nike)", ["나이키", "NIKE"]),
    ("DIS", "월트디즈니 (Disney)", ["디즈니", "월트디즈니", "DISNEY"]),
    ("CPNG", "쿠팡 (Coupang)", ["쿠팡", "COUPANG"]),
    ("UBER", "우버 (Uber)", ["우버", "UBER"]),
    ("ARM", "암 홀딩스 (ARM)", ["암홀딩스"]),
    ("NVO", "노보노디스크 (Novo Nordisk)", ["노보노디스크"]),
    ("SCHD", "슈왑 미국배당 ETF (SCHD)", ["슈드"]),
]

NAME_TO_TICKER: dict[str, tuple[str, str]] = {}
TICKER_TO_KR_NAME: dict[str, str] = {}
CODE6_TO_TICKER: dict[str, tuple[str, str]] = {}

for _tkr, _disp, _aliases in KR_STOCK_CATALOG:
    TICKER_TO_KR_NAME[_tkr] = _disp
    CODE6_TO_TICKER[_tkr.split(".")[0]] = (_tkr, _disp)
    for _al in _aliases:
        NAME_TO_TICKER[_al.replace(" ", "").upper()] = (_tkr, _disp)

for _tkr, _disp, _aliases in GLOBAL_STOCK_ALIASES:
    TICKER_TO_KR_NAME[_tkr] = _disp
    for _al in _aliases:
        NAME_TO_TICKER[_al.replace(" ", "").upper()] = (_tkr, _disp)


class _TransientFetchError(Exception):
    """일시적 외부 API 조회 실패 시 캐시 오염을 방지하기 위한 내부 예외"""


def _naver_ac_item_to_ticker(item: dict) -> tuple[str | None, str | None]:
    code = str(item.get("code") or "").strip()
    reuters = str(item.get("reutersCode") or "").strip()
    name = str(item.get("name") or "").strip()
    nation = str(item.get("nationCode") or "").strip().upper()
    type_code = str(item.get("typeCode") or "").strip().upper()
    type_name = str(item.get("typeName") or "").strip()

    if nation == "KOR" or re.fullmatch(r"\d{6}", code):
        if re.fullmatch(r"\d{6}", code):
            suffix = ".KQ" if ("KOSDAQ" in type_code or "코스닥" in type_name) else ".KS"
            return f"{code}{suffix}", name

    if nation == "USA":
        if code:
            clean_us = re.sub(r"[\s.]+", "-", code.upper())
            return clean_us, name

    if reuters and re.search(r"\.(T|HK|L|PA|DE|TW|TO|AX|SW|SS|SZ)$", reuters.upper()):
        return reuters.upper(), name

    if code:
        return code.upper(), name
    return None, None


@st.cache_data(ttl=86400, show_spinner=False)
def _search_naver_stock_code_cached(query: str) -> tuple[str, str]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://m.stock.naver.com/",
    }
    # 1순위: 네이버 국내 + 해외 통합 자동완성 (한글로 미국·글로벌 주식도 즉시 검색)
    try:
        qs_global = urllib.parse.urlencode({"q": query, "target": "stock,worldstock"})
        url_global = f"https://ac.stock.naver.com/ac?{qs_global}"
        req = urllib.request.Request(url_global, headers=headers)
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = data.get("items") or []
        for item in items:
            tkr, nm = _naver_ac_item_to_ticker(item)
            if tkr:
                return tkr, (nm or tkr)
    except Exception:
        pass

    # 2순위 폴백: 기존 국내 자동완성 API
    qs = urllib.parse.urlencode({"query": query, "target": "stock"})
    url = f"https://m.stock.naver.com/front-api/search/autoComplete?{qs}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=4.5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    items = (data.get("result") or {}).get("items") or []
    for item in items:
        code = str(item.get("code") or "").strip()
        name = str(item.get("name") or "").strip()
        type_name = str(item.get("typeName") or "").strip()
        if re.fullmatch(r"\d{6}", code):
            suffix = ".KQ" if "코스닥" in type_name else ".KS"
            return f"{code}{suffix}", name
    raise _TransientFetchError("no match")


def search_naver_stock_code(query: str) -> tuple[str | None, str | None]:
    """국내·해외 한글 종목명 입력 시 네이버 통합 자동완성 API로 자동 검색 (실패 결과는 캐시하지 않음)"""
    try:
        return _search_naver_stock_code_cached(query)
    except Exception:
        return None, None


@st.cache_data(ttl=86400, show_spinner=False)
def _search_yahoo_ticker_cached(query: str) -> tuple[str, str]:
    qs = urllib.parse.urlencode({"q": query, "quotesCount": 6, "newsCount": 0})
    url = f"https://query1.finance.yahoo.com/v1/finance/search?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        },
    )
    with urllib.request.urlopen(req, timeout=4.5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    quotes = data.get("quotes") or []
    for q_item in quotes:
        sym = str(q_item.get("symbol") or "").strip().upper()
        qtype = str(q_item.get("quoteType") or "").strip().upper()
        if sym and qtype in ("EQUITY", "ETF"):
            nm = str(q_item.get("shortname") or q_item.get("longname") or sym).strip()
            return sym, nm
    raise _TransientFetchError("no yahoo match")


def search_yahoo_ticker(query: str) -> tuple[str | None, str | None]:
    """영문 기업명(예: Altria, Philip Morris) 입력 시 Yahoo 검색 API로 티커 자동 변환"""
    try:
        return _search_yahoo_ticker_cached(query)
    except Exception:
        return None, None


def resolve_user_query(raw_query: str) -> tuple[str, str | None]:
    """사용자가 입력한 종목명('SK하이닉스', '알트리아', 'Altria') 또는 티커('MO', 'NVDA', 'BRK.B')를 (정규 티커, 표시명)으로 변환"""
    q = (raw_query or "").strip()
    if not q:
        return "", None

    norm = q.replace(" ", "").upper()

    # 미국 클래스 주식 점 표기 보정 (예: BRK.B -> BRK-B, BF.B -> BF-B)
    if re.fullmatch(r"[A-Z]{2,4}\.[A-C]", norm):
        norm = norm.replace(".", "-")

    # 1) 내장 사전(한국 시총 50위+ 및 글로벌 주요 한글명) 최우선 매칭
    if norm in NAME_TO_TICKER:
        return NAME_TO_TICKER[norm]

    # 2) 이미 정규 티커가 들어온 경우 (예: 000660.KS, NVDA, MO)
    if norm in TICKER_TO_KR_NAME:
        return norm, TICKER_TO_KR_NAME[norm]

    # 3) 6자리 한국 종목코드만 입력한 경우 (예: 000660)
    if re.fullmatch(r"\d{6}", norm):
        if norm in CODE6_TO_TICKER:
            return CODE6_TO_TICKER[norm]
        tkr, nm = search_naver_stock_code(norm)
        if tkr:
            return tkr, nm
        return f"{norm}.KS", None

    # 4) 한글이 포함되어 있으면 네이버 국내+해외 통합 자동완성으로 검색
    if any("가" <= ch <= "힣" for ch in q):
        tkr, nm = search_naver_stock_code(q)
        if tkr:
            return tkr, nm

    # 5) 공백이 포함된 영문 기업명(예: "Philip Morris", "Coca Cola")은 Yahoo 검색으로 티커 변환
    if " " in q and not any("가" <= ch <= "힣" for ch in q):
        ytkr, ynm = search_yahoo_ticker(q)
        if ytkr:
            return ytkr, TICKER_TO_KR_NAME.get(ytkr) or ynm

    # 6) 그 외 일반 글로벌 티커 그대로 반환
    return norm, None


def extract_kr_code6(ticker: str) -> str | None:
    m = re.fullmatch(r"(\d{6})\.(KS|KQ)", (ticker or "").upper())
    return m.group(1) if m else None


# ─────────────────────────────────────────────────────────────────────────────
# 2. 단위 포맷터, 무료 번역기 & 공통 유틸리티 (API 키 불필요)
# ─────────────────────────────────────────────────────────────────────────────
def get_unit_scale(max_abs_val: float, currency: str) -> tuple[float, str]:
    ccy = (currency or "").upper()
    if ccy == "KRW":
        if max_abs_val >= 1e12:
            return 1e12, "조원"
        if max_abs_val >= 1e8:
            return 1e8, "억원"
        return 1.0, "원"
    if ccy == "JPY":
        if max_abs_val >= 1e12:
            return 1e12, "조엔"
        if max_abs_val >= 1e8:
            return 1e8, "억엔"
        return 1.0, "엔"

    sym_map = {"USD": "$", "EUR": "€", "GBP": "£", "CNY": "¥", "HKD": "HK$", "TWD": "NT$"}
    sym = sym_map.get(ccy, f"{ccy} " if ccy else "")
    if max_abs_val >= 1e9:
        return 1e9, f"{sym}B(십억)"
    if max_abs_val >= 1e6:
        return 1e6, f"{sym}M(백만)"
    return 1.0, ccy


def format_big_money(val, currency: str) -> str:
    if val is None or pd.isna(val):
        return "-"
    scale, unit = get_unit_scale(abs(float(val)), currency)
    scaled = float(val) / scale
    if scale >= 1e9:
        return f"{scaled:,.2f} {unit}"
    if scale >= 1e6:
        return f"{scaled:,.1f} {unit}"
    return f"{scaled:,.0f} {unit}"


def format_price_val(val, currency: str) -> str:
    if val is None or pd.isna(val):
        return "-"
    ccy = (currency or "").upper()
    v = float(val)
    if ccy in ("KRW", "JPY"):
        return f"{v:,.0f} {ccy}"
    return f"{v:,.2f} {ccy}"


def format_pct(val, signed: bool = False) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{val:+.1f}%" if signed else f"{val:.1f}%"


def safe_yoy(curr, prev) -> tuple[float | None, str]:
    if curr is None or prev is None or pd.isna(curr) or pd.isna(prev):
        return None, "-"
    curr, prev = float(curr), float(prev)
    if prev == 0:
        return None, "-"
    if prev < 0 and curr > 0:
        return None, "흑자전환"
    if prev > 0 and curr < 0:
        return None, "적자전환"
    if prev < 0 and curr < 0:
        return None, "적자지속"
    pct = (curr - prev) / abs(prev) * 100.0
    return pct, f"{pct:+.1f}%"


def _parse_num_str(s) -> float | None:
    if s is None:
        return None
    txt = str(s).replace(",", "").replace("원", "").replace("%", "").strip()
    if not txt or txt in ("-", "N/A", "nan", "None"):
        return None
    try:
        return float(txt)
    except Exception:
        return None


@st.cache_data(ttl=86400, show_spinner=False)
def translate_to_korean(text: str) -> tuple[str, bool]:
    if not text or not isinstance(text, str):
        return "", False
    cleaned = text.strip()
    if not cleaned:
        return "", False

    ko_chars = sum(1 for ch in cleaned if "가" <= ch <= "힣")
    if ko_chars / max(len(cleaned), 1) > 0.2:
        return cleaned, False

    try:
        chunks = []
        buf = ""
        for sent in cleaned.replace("\n", " ").split(". "):
            piece = sent if sent.endswith(".") else sent + "."
            if len(buf) + len(piece) > 1300 and buf:
                chunks.append(buf)
                buf = piece
            else:
                buf = f"{buf} {piece}".strip()
        if buf:
            chunks.append(buf)

        translated_parts = []
        for chunk in chunks[:3]:
            qs = urllib.parse.urlencode({
                "client": "gtx",
                "sl": "auto",
                "tl": "ko",
                "dt": "t",
                "q": chunk,
            })
            url = f"https://translate.googleapis.com/translate_a/single?{qs}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                part = "".join(seg[0] for seg in data[0] if seg and seg[0])
                translated_parts.append(part)
        result = " ".join(translated_parts).strip()
        return (result, True) if result else (cleaned, False)
    except Exception:
        return cleaned, False


DEFAULT_PEERS = {
    "NVDA": "AMD, AVGO, TSM, INTC",
    "AMD": "NVDA, INTC, AVGO, QCOM",
    "AVGO": "NVDA, MRVL, QCOM, TSM",
    "TSM": "NVDA, 005930.KS, INTC, ASML",
    "000660.KS": "삼성전자, MU, TSM",
    "005930.KS": "SK하이닉스, TSM, MU",
    "005380.KS": "기아, 현대모비스, 7203.T, TSLA",
    "000270.KS": "현대차, 현대모비스, 7203.T",
    "MSFT": "GOOGL, AAPL, AMZN, ORCL",
    "AAPL": "MSFT, GOOGL, AMZN, 삼성전자",
    "GOOGL": "MSFT, META, AMZN, AAPL",
    "META": "GOOGL, AMZN, NFLX",
    "AMZN": "MSFT, GOOGL, WMT",
    "TSLA": "7203.T, 현대차, 기아",
    "BKNG": "ABNB, EXPE, TRIP",
    "7203.T": "현대차, 기아, TSLA",
}


# ─────────────────────────────────────────────────────────────────────────────
# 3. 국내 증권사별 목표주가 · 네이버 최신 컨센서스 무료 수집 (API 키 없음)
# ─────────────────────────────────────────────────────────────────────────────
def _http_get_text(url: str, encoding: str = "utf-8", timeout: float = 4.5) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Referer": "https://finance.naver.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return raw.decode(encoding, errors="ignore")


def _parse_naver_research_list_html(html_text: str) -> list[dict]:
    """네이버 금융 종목분석 리포트 목록(company_list.naver) HTML에서 (nid, 제목, 증권사, 작성일) 파싱"""
    results = []
    # 각 행(<tr>) 단위로 분리
    for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", html_text):
        m_nid = re.search(r"company_read\.naver\?[^\"']*nid=(\d+)", tr)
        if not m_nid:
            continue
        nid = m_nid.group(1)
        tds = re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr)
        if len(tds) < 5:
            continue
        title = html_lib.unescape(re.sub(r"<[^>]+>", "", tds[1])).strip()
        broker = html_lib.unescape(re.sub(r"<[^>]+>", "", tds[2])).strip()
        date_raw = html_lib.unescape(re.sub(r"<[^>]+>", "", tds[4])).strip()
        # '26.11.20' -> '2026-11-20'
        m_dt = re.match(r"^(\d{2})\.(\d{2})\.(\d{2})$", date_raw)
        date_fmt = f"20{m_dt.group(1)}-{m_dt.group(2)}-{m_dt.group(3)}" if m_dt else date_raw
        if broker:
            results.append({
                "nid": nid,
                "broker": broker,
                "title": title,
                "date": date_fmt,
                "link": f"https://finance.naver.com/research/company_read.naver?nid={nid}",
            })
    return results


def _parse_naver_research_detail_html(html_text: str) -> tuple[float | None, str]:
    """네이버 금융 리포트 상세(company_read.naver) HTML에서 목표가·투자의견 정밀 추출"""
    target_price = None
    opinion = "-"

    # 1순위: 네이버 리포트 공식 목표가 태그 <em class="money">...</em>
    m_money = re.search(r'<em[^>]*class=["\']?money["\']?[^>]*>([\s\S]{0,100}?)</em>', html_text, re.IGNORECASE)
    if m_money:
        inner_txt = html_lib.unescape(re.sub(r"<[^>]+>", "", m_money.group(1))).strip()
        val = _parse_num_str(inner_txt)
        if val and val >= 500:
            target_price = val
    else:
        # 2순위 폴백: 태그를 모두 제거한 평문에서 '목표가' 바로 뒤의 콤마 포함 금액만 추출 (연도/URL 오인식 차단)
        plain = html_lib.unescape(re.sub(r"<[^>]+>", " ", html_text))
        m_tp = re.search(r"목표가\s*[:|]?\s*([0-9]{1,3}(?:,[0-9]{3})+)", plain)
        if m_tp:
            val = _parse_num_str(m_tp.group(1))
            if val and val >= 500:
                target_price = val

    # 투자의견 추출: 공식 <em class="coment"> 우선, 없으면 평문 폴백
    m_coment = re.search(r'<em[^>]*class=["\']?coment["\']?[^>]*>([\s\S]{0,60}?)</em>', html_text, re.IGNORECASE)
    if m_coment:
        cleaned_op = html_lib.unescape(re.sub(r"<[^>]+>", "", m_coment.group(1))).strip()
        if cleaned_op:
            opinion = cleaned_op
    else:
        m_op = re.search(r"투자의견[\s\S]{0,80}?<(?:em|strong|span)[^>]*>([\s\S]{1,30}?)</(?:em|strong|span)>", html_text)
        if m_op:
            cleaned_op = html_lib.unescape(re.sub(r"<[^>]+>", "", m_op.group(1))).strip()
            if cleaned_op:
                opinion = cleaned_op

    return target_price, opinion


def _fetch_single_naver_report_detail(item: dict) -> dict:
    out = dict(item)
    out["target_price"] = None
    out["opinion"] = "-"
    try:
        detail_html = _http_get_text(item["link"], encoding="cp949", timeout=4.0)
        tp, op = _parse_naver_research_detail_html(detail_html)
        out["target_price"] = tp
        out["opinion"] = op
    except Exception:
        pass
    return out


def _parse_naver_annual_finance(json_data: dict) -> pd.DataFrame:
    """m.stock.naver.com/api/stock/{code}/finance/annual 응답에서 최신 실적 및 컨센서스(예상) 표 추출"""
    fin_info = json_data.get("financeInfo") or {}
    titles = fin_info.get("trTitleList") or []
    rows = fin_info.get("rowList") or []
    if not titles or not rows:
        return pd.DataFrame()

    want_metrics = ["매출액", "영업이익", "당기순이익", "영업이익률", "ROE", "부채비율", "PER", "PBR"]
    row_map = {str(r.get("title") or "").strip(): (r.get("columns") or {}) for r in rows}

    table_rows = []
    for t in titles:
        key = t.get("key")
        label = str(t.get("title") or key)
        is_cns = str(t.get("isConsensus") or "N").upper() == "Y"
        rec = {"결산기간": f"{label} (예상)" if is_cns else label}
        for wm in want_metrics:
            col_obj = (row_map.get(wm) or {}).get(key) or {}
            val_str = str(col_obj.get("value") or "-").strip()
            rec[wm] = val_str if val_str else "-"
        table_rows.append(rec)
    return pd.DataFrame(table_rows)


@st.cache_data(ttl=600, show_spinner=False)
def fetch_naver_kr_bundle(code6: str) -> dict:
    """국내 종목용 무료 네이버 금융 데이터 일괄 수집 (실시간가·컨센서스·최대 20개 증권사별 목표가·최신연간실적)"""
    bundle = {
        "kr_name": None,
        "realtime_price": None,
        "consensus_mean_target": None,
        "consensus_opinion": None,
        "consensus_date": None,
        "broker_targets_df": pd.DataFrame(),
        "naver_finance_df": pd.DataFrame(),
    }

    # 1) 통합 API (실시간가, 종목명, 컨센서스, 최근 리포트 목록)
    integration_researches = []
    try:
        txt = _http_get_text(f"https://m.stock.naver.com/api/stock/{code6}/integration", encoding="utf-8", timeout=4.5)
        data = json.loads(txt)
        bundle["kr_name"] = data.get("stockName") or None

        ci = data.get("consensusInfo") or {}
        bundle["consensus_mean_target"] = _parse_num_str(ci.get("priceTargetMean"))
        bundle["consensus_opinion"] = _parse_num_str(ci.get("recommMean"))
        bundle["consensus_date"] = ci.get("createDate") or None

        # dealTrendInfos 또는 totalInfos에서 최신 종가/현재가 확인
        deals = data.get("dealTrendInfos") or []
        if deals and isinstance(deals, list):
            bundle["realtime_price"] = _parse_num_str(deals[0].get("closePrice"))

        integration_researches = data.get("researches") or []
    except Exception:
        pass

    # 2) 실시간 폴링 시세 (장중 최신가 우선 반영)
    try:
        rt_txt = _http_get_text(f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code6}", encoding="utf-8", timeout=3.5)
        rt_data = json.loads(rt_txt)
        datas = rt_data.get("datas") or []
        if datas:
            p = _parse_num_str(datas[0].get("closePrice"))
            if p and p > 0:
                bundle["realtime_price"] = p
            if not bundle["kr_name"] and datas[0].get("stockName"):
                bundle["kr_name"] = datas[0].get("stockName")
    except Exception:
        pass

    # 3) 네이버 연간 실적 + 향후 컨센서스(예상 매출·영업이익)
    try:
        fin_txt = _http_get_text(f"https://m.stock.naver.com/api/stock/{code6}/finance/annual", encoding="utf-8", timeout=4.5)
        bundle["naver_finance_df"] = _parse_naver_annual_finance(json.loads(fin_txt))
    except Exception:
        pass

    # 4) 국내 증권사별 개별 목표주가 (최대 20개 고유 증권사, 최근 리포트 1~3페이지 스캔 + 병렬 상세조회)
    candidates: list[dict] = []
    seen_brokers: set[str] = set()

    for page in (1, 2, 3):
        if len(candidates) >= 20:
            break
        try:
            list_url = f"https://finance.naver.com/research/company_list.naver?searchType=itemCode&itemCode={code6}&page={page}"
            list_html = _http_get_text(list_url, encoding="cp949", timeout=4.5)
            page_items = _parse_naver_research_list_html(list_html)
            if not page_items:
                break
            for it in page_items:
                b_key = it["broker"].replace(" ", "")
                if b_key not in seen_brokers:
                    seen_brokers.add(b_key)
                    candidates.append(it)
                if len(candidates) >= 20:
                    break
        except Exception:
            break

    # 목록 HTML이 비어 있으면 integration의 researches를 폴백으로 활용
    if not candidates and integration_researches:
        for r in integration_researches:
            nid = str(r.get("id") or r.get("nid") or "").strip()
            broker = str(r.get("bnm") or "").strip()
            title = str(r.get("tit") or "").strip()
            wdt = str(r.get("wdt") or "").strip()
            if len(wdt) == 8 and wdt.isdigit():
                wdt = f"{wdt[:4]}-{wdt[4:6]}-{wdt[6:8]}"
            b_key = broker.replace(" ", "")
            if nid and broker and b_key not in seen_brokers:
                seen_brokers.add(b_key)
                candidates.append({
                    "nid": nid,
                    "broker": broker,
                    "title": title,
                    "date": wdt,
                    "link": f"https://finance.naver.com/research/company_read.naver?nid={nid}",
                })

    if candidates:
        detailed_rows = []
        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = [ex.submit(_fetch_single_naver_report_detail, item) for item in candidates]
            for fut in as_completed(futures):
                try:
                    detailed_rows.append(fut.result())
                except Exception:
                    pass

        # 날짜 최신순 정렬
        detailed_rows.sort(key=lambda x: str(x.get("date") or ""), reverse=True)
        df_rows = []
        for r in detailed_rows:
            df_rows.append({
                "날짜": r.get("date") or "-",
                "증권사": r.get("broker") or "-",
                "목표주가_숫자": r.get("target_price"),
                "투자의견": r.get("opinion") or "-",
                "리포트 제목": r.get("title") or "-",
                "링크": r.get("link") or "",
            })
        bundle["broker_targets_df"] = pd.DataFrame(df_rows)

    return bundle


# ─────────────────────────────────────────────────────────────────────────────
# 4. Yahoo Finance 글로벌 데이터 수집 (10분 자동 최신화)
# ─────────────────────────────────────────────────────────────────────────────
def _make_yf_ticker(ticker: str, fresh_cffi: bool = False):
    if fresh_cffi:
        try:
            from curl_cffi import requests as cffi_requests
            session = cffi_requests.Session(impersonate="chrome")
            return yf.Ticker(ticker, session=session)
        except Exception:
            pass
    return yf.Ticker(ticker)


def _merge_fast_info(stock, info: dict) -> dict:
    """stock.info가 일시 차단/누락된 경우 fast_info에서 핵심 시세·시총·통화 보완"""
    merged = dict(info or {})
    try:
        fi = stock.fast_info
        if fi is not None:
            def _fi_get(key):
                try:
                    return fi.get(key) if hasattr(fi, "get") else getattr(fi, key, None)
                except Exception:
                    return None

            last_p = _fi_get("last_price") or _fi_get("lastPrice")
            if last_p and not merged.get("currentPrice"):
                merged["currentPrice"] = float(last_p)
            mcap = _fi_get("market_cap") or _fi_get("marketCap")
            if mcap and not merged.get("marketCap"):
                merged["marketCap"] = float(mcap)
            ccy = _fi_get("currency")
            if ccy and not merged.get("currency"):
                merged["currency"] = str(ccy)
            y_high = _fi_get("year_high") or _fi_get("yearHigh")
            if y_high and not merged.get("fiftyTwoWeekHigh"):
                merged["fiftyTwoWeekHigh"] = float(y_high)
            y_low = _fi_get("year_low") or _fi_get("yearLow")
            if y_low and not merged.get("fiftyTwoWeekLow"):
                merged["fiftyTwoWeekLow"] = float(y_low)
    except Exception:
        pass
    return merged


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_stock_bundle_cached(ticker: str) -> dict:
    info: dict = {}
    info_error = ""
    stock = _make_yf_ticker(ticker, fresh_cffi=False)

    for attempt in range(2):
        if attempt > 0:
            time.sleep(0.8)
            stock = _make_yf_ticker(ticker, fresh_cffi=True)
        try:
            cand = stock.info or {}
            if isinstance(cand, dict) and ("shortName" in cand or "longName" in cand or cand.get("currentPrice") or cand.get("regularMarketPrice")):
                info = cand
                info_error = ""
                break
        except Exception as exc:
            info_error = str(exc)

    info = _merge_fast_info(stock, info)

    def safe_df(attr_name: str) -> pd.DataFrame:
        try:
            df = getattr(stock, attr_name)
            return df if isinstance(df, pd.DataFrame) else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    def safe_any(attr_name: str, default):
        try:
            val = getattr(stock, attr_name)
            return val if val is not None else default
        except Exception:
            return default

    hist_1y = pd.DataFrame()
    for attempt in range(2):
        try:
            tk_obj = stock if attempt == 0 else _make_yf_ticker(ticker, fresh_cffi=True)
            h = tk_obj.history(period="1y")
            if isinstance(h, pd.DataFrame) and not h.empty:
                if isinstance(h.columns, pd.MultiIndex):
                    h.columns = h.columns.get_level_values(0)
                hist_1y = h
                break
        except Exception as exc:
            if not info_error:
                info_error = str(exc)

    fin_df = safe_df("financials")
    has_usable_yahoo = bool(
        info.get("shortName")
        or info.get("longName")
        or info.get("currentPrice")
        or info.get("regularMarketPrice")
        or not hist_1y.empty
        or not fin_df.empty
    )
    if not has_usable_yahoo:
        raise _TransientFetchError(info_error or "Yahoo Finance에서 데이터를 받지 못했습니다.")

    divs = safe_any("dividends", pd.Series(dtype=float))
    if not isinstance(divs, pd.Series):
        divs = pd.Series(dtype=float)

    rec_summary = safe_df("recommendations_summary")
    if rec_summary.empty:
        rec_summary = safe_df("recommendations")

    upgrades_downgrades = safe_df("upgrades_downgrades")
    earnings_hist = safe_df("earnings_history")
    earnings_dates = safe_df("earnings_dates")
    revenue_estimate = safe_df("revenue_estimate")
    earnings_estimate = safe_df("earnings_estimate")
    calendar_data = safe_any("calendar", {})
    news_list = safe_any("news", [])
    if not isinstance(news_list, list):
        news_list = []

    kst_now = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M KST")
    return {
        "fetched_at": kst_now,
        "error": info_error,
        "info": info,
        "financials": fin_df,
        "balance_sheet": safe_df("balance_sheet"),
        "cashflow": safe_df("cashflow"),
        "q_financials": safe_df("quarterly_financials"),
        "q_balance_sheet": safe_df("quarterly_balance_sheet"),
        "q_cashflow": safe_df("quarterly_cashflow"),
        "hist_1y": hist_1y,
        "dividends": divs,
        "rec_summary": rec_summary,
        "upgrades_downgrades": upgrades_downgrades,
        "earnings_history": earnings_hist,
        "earnings_dates": earnings_dates,
        "revenue_estimate": revenue_estimate,
        "earnings_estimate": earnings_estimate,
        "calendar": calendar_data,
        "news": news_list,
    }


def fetch_stock_bundle(ticker: str) -> dict:
    """Yahoo Finance 데이터 조회 (실패 결과는 캐시하지 않음)"""
    try:
        return _fetch_stock_bundle_cached(ticker)
    except Exception as exc:
        kst_now = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M KST")
        return {
            "fetched_at": kst_now,
            "error": str(exc),
            "info": {},
            "financials": pd.DataFrame(),
            "balance_sheet": pd.DataFrame(),
            "cashflow": pd.DataFrame(),
            "q_financials": pd.DataFrame(),
            "q_balance_sheet": pd.DataFrame(),
            "q_cashflow": pd.DataFrame(),
            "hist_1y": pd.DataFrame(),
            "dividends": pd.Series(dtype=float),
            "rec_summary": pd.DataFrame(),
            "upgrades_downgrades": pd.DataFrame(),
            "earnings_history": pd.DataFrame(),
            "earnings_dates": pd.DataFrame(),
            "revenue_estimate": pd.DataFrame(),
            "earnings_estimate": pd.DataFrame(),
            "calendar": {},
            "news": [],
        }


fetch_stock_bundle.clear = _fetch_stock_bundle_cached.clear


@st.cache_data(ttl=86400, show_spinner=False)
def get_cached_sec_cik_map() -> dict[str, str]:
    try:
        return fetch_sec_ticker_cik_map()
    except Exception:
        return {}


@st.cache_data(ttl=600, show_spinner=False)
def get_cached_naver_world_fallback(ticker: str) -> dict:
    return fetch_naver_world_fallback(ticker)


@st.cache_data(ttl=600, show_spinner=False)
def get_cached_naver_kr_full_fallback(code6: str) -> dict:
    return fetch_naver_kr_full_fallback(code6)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_sec_edgar_financials(ticker: str) -> dict:
    cik_map = get_cached_sec_cik_map()
    return fetch_sec_edgar_financials(ticker, cik_map)


def enrich_bundle_with_free_apis(ticker: str, bundle: dict, kr_code6: str | None) -> tuple[dict, list[str]]:
    """Yahoo Finance 데이터가 누락·제한된 경우 네이버 금융(국내/해외) + 미국 SEC EDGAR 공식 무료 API로 자동 보완"""
    merged = dict(bundle)
    info = dict(bundle.get("info") or {})
    sources: list[str] = []

    yahoo_had_info = bool(info.get("shortName") or info.get("longName"))
    yahoo_had_fin = not bundle["financials"].empty
    if yahoo_had_info or yahoo_had_fin or not bundle["hist_1y"].empty:
        sources.append("Yahoo Finance")

    def _fill_info(src_info: dict):
        for k, v in (src_info or {}).items():
            if v is None or v == "":
                continue
            # 공식 한국어 기업 개요(koreanSummary)는 항상 우선 보존
            if k == "koreanSummary":
                info["koreanSummary"] = v
                if not info.get("longBusinessSummary"):
                    info["longBusinessSummary"] = v
            elif k not in info or info.get(k) in (None, "", 0):
                info[k] = v

    if kr_code6:
        kr_fb = get_cached_naver_kr_full_fallback(kr_code6)
        if kr_fb.get("ok"):
            sources.append("네이버 금융")
            _fill_info(kr_fb.get("info") or {})
            if merged["financials"].empty and not kr_fb["financials"].empty:
                merged["financials"] = kr_fb["financials"]
            if merged["balance_sheet"].empty and not kr_fb["balance_sheet"].empty:
                merged["balance_sheet"] = kr_fb["balance_sheet"]
            if merged["hist_1y"].empty and not kr_fb["hist_1y"].empty:
                merged["hist_1y"] = kr_fb["hist_1y"]
    else:
        # 해외 종목: 네이버 해외주식(한글 기업개요·시세·시총·컨센서스·1년차트·연간실적)
        world_fb = get_cached_naver_world_fallback(ticker)
        if world_fb.get("ok"):
            sources.append("네이버 해외주식")
            _fill_info(world_fb.get("info") or {})
            if merged["hist_1y"].empty and not world_fb["hist_1y"].empty:
                merged["hist_1y"] = world_fb["hist_1y"]

        # 미국 종목 재무제표 누락 시 SEC EDGAR 공식 10-K XBRL 공시로 완전 복원
        need_sec = (
            merged["financials"].empty
            or merged["balance_sheet"].empty
            or merged["cashflow"].empty
        )
        if need_sec and not re.search(r"\.(KS|KQ|T|HK|L|PA|DE|TW|SS|SZ)$", ticker.upper()):
            sec_fb = get_cached_sec_edgar_financials(ticker)
            if sec_fb.get("ok"):
                sources.append("미국 SEC EDGAR 공시")
                if merged["financials"].empty and not sec_fb["financials"].empty:
                    merged["financials"] = sec_fb["financials"]
                if merged["balance_sheet"].empty and not sec_fb["balance_sheet"].empty:
                    merged["balance_sheet"] = sec_fb["balance_sheet"]
                if merged["cashflow"].empty and not sec_fb["cashflow"].empty:
                    merged["cashflow"] = sec_fb["cashflow"]

        # SEC에도 없는 비미국 해외주(일본·홍콩 등)는 네이버 해외 연간실적 반영
        if merged["financials"].empty and world_fb.get("ok") and not world_fb["financials"].empty:
            merged["financials"] = world_fb["financials"]

    if kr_code6 and not info.get("currency"):
        info["currency"] = "KRW"
        info["financialCurrency"] = "KRW"

    merged["info"] = info
    return merged, sources


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_fx_rates_to_usd() -> dict[str, float]:
    return fetch_fx_rates_to_usd()


@st.cache_data(ttl=600, show_spinner=False)
def get_cached_peer_market_share(
    target_ticker: str,
    target_name: str,
    target_rev: float | None,
    target_fin_ccy: str,
    target_opm: float | None,
    target_gm: float | None,
    target_mcap: float | None,
    target_trade_ccy: str,
    peer_queries_tuple: tuple[str, ...],
) -> dict:
    fx_map = get_cached_fx_rates_to_usd()
    return compute_peer_market_share(
        target_ticker=target_ticker,
        target_name=target_name,
        target_rev=target_rev,
        target_fin_ccy=target_fin_ccy,
        target_opm=target_opm,
        target_gm=target_gm,
        target_mcap=target_mcap,
        target_trade_ccy=target_trade_ccy,
        peer_queries=list(peer_queries_tuple),
        resolve_fn=resolve_user_query,
        fx_map=fx_map,
    )


@st.cache_data(ttl=600, show_spinner=False)
def fetch_peer_snapshot(raw_queries: list[str]) -> pd.DataFrame:
    rows = []
    seen = set()
    for q in raw_queries:
        tk, kr_nm = resolve_user_query(q)
        if not tk or tk in seen:
            continue
        seen.add(tk)
        try:
            info = yf.Ticker(tk).info or {}
            if not info or ("shortName" not in info and "longName" not in info):
                continue
            mcap = info.get("marketCap")
            ccy = (info.get("currency") or "").upper()
            gm = info.get("grossMargins")
            opm = info.get("operatingMargins")
            roe = info.get("returnOnEquity")
            rev_g = info.get("revenueGrowth")
            pe = info.get("trailingPE")
            pbr = info.get("priceToBook")
            disp_name = kr_nm or info.get("shortName") or info.get("longName") or tk
            rows.append({
                "티커": tk,
                "기업명": disp_name,
                "통화": ccy,
                "시가총액_원본": float(mcap) if mcap is not None else None,
                "시가총액": format_big_money(mcap, ccy),
                "매출총이익률": f"{gm*100:.1f}%" if gm is not None else "-",
                "영업이익률": f"{opm*100:.1f}%" if opm is not None else "-",
                "ROE": f"{roe*100:.1f}%" if roe is not None else "-",
                "매출성장(YoY)": f"{rev_g*100:+.1f}%" if rev_g is not None else "-",
                "PER": f"{pe:.1f}배" if (pe is not None and pe > 0) else "-",
                "PBR": f"{pbr:.2f}배" if (pbr is not None and pbr > 0) else "-",
            })
        except Exception:
            continue
    return pd.DataFrame(rows)


def extract_dated_series(df: pd.DataFrame, candidates: list[str]) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)

    index_map = {str(idx).strip().lower(): idx for idx in df.index}
    matched_idx = None
    for name in candidates:
        key = name.strip().lower()
        if key in index_map:
            matched_idx = index_map[key]
            break

    if matched_idx is None:
        return pd.Series(dtype=float)

    raw = df.loc[matched_idx]
    if isinstance(raw, pd.DataFrame):
        raw = raw.iloc[0]

    records = {}
    cols_sorted = sorted(raw.index, key=lambda c: str(c)[:10])
    for col in cols_sorted:
        val = pd.to_numeric(raw[col], errors="coerce")
        if pd.notna(val):
            date_str = str(col)[:10]
            records[date_str] = float(val)

    return pd.Series(records, dtype=float)


def extract_fcf_series(cf_df: pd.DataFrame) -> pd.Series:
    fcf_s = extract_dated_series(cf_df, ["Free Cash Flow"])
    ocf_s = extract_dated_series(cf_df, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    capex_s = extract_dated_series(cf_df, ["Capital Expenditure", "Capital Expenditures", "Purchase Of PPE"])

    if not ocf_s.empty and not capex_s.empty:
        merged = {}
        all_dates = sorted(set(fcf_s.index) | (set(ocf_s.index) & set(capex_s.index)))
        for dt in all_dates:
            if dt in fcf_s.index:
                merged[dt] = float(fcf_s[dt])
            elif dt in ocf_s.index and dt in capex_s.index:
                merged[dt] = float(ocf_s[dt]) - abs(float(capex_s[dt]))
        return pd.Series(merged, dtype=float)
    return fcf_s


def calc_ttm_from_quarterly(q_series: pd.Series) -> tuple[float | None, list[str]]:
    s = q_series.dropna()
    if len(s) < 4:
        return None, []
    last4 = s.iloc[-4:]
    dates = list(last4.index)
    try:
        d_start = pd.to_datetime(dates[0])
        d_end = pd.to_datetime(dates[-1])
        span_days = (d_end - d_start).days
        if span_days < 200 or span_days > 410:
            return None, []
    except Exception:
        pass
    return float(last4.sum()), dates


def calc_cagr_dated(series: pd.Series):
    s = series.dropna()
    if len(s) < 2:
        return None
    first_val = float(s.iloc[0])
    last_val = float(s.iloc[-1])
    if first_val <= 0 or last_val <= 0:
        return None
    try:
        years = (pd.to_datetime(s.index[-1]) - pd.to_datetime(s.index[0])).days / 365.25
    except Exception:
        years = len(s) - 1
    if years < 0.8:
        return None
    return ((last_val / first_val) ** (1.0 / years) - 1.0) * 100.0


def calc_roic_single(op, eq, debt, cash, pretax, tax, inv_cap=None):
    if op is None or pd.isna(op):
        return None

    tax_rate = 0.21
    if pretax is not None and pd.notna(pretax) and float(pretax) > 0 and tax is not None and pd.notna(tax):
        tax_rate = min(max(float(tax) / float(pretax), 0.0), 0.35)
    nopat = float(op) * (1.0 - tax_rate)

    ic = None
    if inv_cap is not None and pd.notna(inv_cap) and float(inv_cap) > 0:
        ic = float(inv_cap)
    elif eq is not None and pd.notna(eq):
        d_val = float(debt) if (debt is not None and pd.notna(debt)) else 0.0
        c_val = float(cash) if (cash is not None and pd.notna(cash)) else 0.0
        total_cap = d_val + float(eq)
        net_ic = total_cap - c_val
        ic = net_ic if (total_cap > 0 and net_ic >= total_cap * 0.25) else total_cap

    if ic is None or ic <= 0:
        return None
    return (nopat / ic) * 100.0


# ─────────────────────────────────────────────────────────────────────────────
# 5. 정밀 재무 분석 엔진
# ─────────────────────────────────────────────────────────────────────────────
def analyze_financials(bundle: dict, naver_bundle: dict | None = None) -> tuple[dict, pd.DataFrame, dict]:
    info = bundle["info"]
    fin = bundle["financials"]
    bs = bundle["balance_sheet"]
    cf = bundle["cashflow"]
    q_fin = bundle["q_financials"]
    q_bs = bundle["q_balance_sheet"]
    q_cf = bundle["q_cashflow"]
    hist_1y = bundle["hist_1y"]
    divs = bundle["dividends"]

    rev_s = extract_dated_series(fin, ["Total Revenue", "Operating Revenue", "Revenue"])
    gross_s = extract_dated_series(fin, ["Gross Profit"])
    op_s = extract_dated_series(fin, ["Operating Income", "EBIT", "Total Operating Income As Reported"])
    pretax_s = extract_dated_series(fin, ["Pretax Income"])
    tax_s = extract_dated_series(fin, ["Tax Provision"])
    ni_s = extract_dated_series(fin, ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"])
    ebitda_s = extract_dated_series(fin, ["EBITDA", "Normalized EBITDA"])
    int_exp_s = extract_dated_series(fin, ["Interest Expense", "Interest Expense Non Operating"])
    ocf_s = extract_dated_series(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    fcf_s = extract_fcf_series(cf)

    eq_s = extract_dated_series(bs, ["Stockholders Equity", "Total Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    assets_s = extract_dated_series(bs, ["Total Assets"])
    liab_s = extract_dated_series(bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    debt_s = extract_dated_series(bs, ["Total Debt", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"])
    cash_s = extract_dated_series(bs, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents", "Cash Financial"])
    ic_s = extract_dated_series(bs, ["Invested Capital"])
    curr_a_s = extract_dated_series(bs, ["Current Assets", "Total Current Assets"])
    curr_l_s = extract_dated_series(bs, ["Current Liabilities", "Total Current Liabilities"])

    q_rev_s = extract_dated_series(q_fin, ["Total Revenue", "Operating Revenue", "Revenue"])
    q_gross_s = extract_dated_series(q_fin, ["Gross Profit"])
    q_op_s = extract_dated_series(q_fin, ["Operating Income", "EBIT", "Total Operating Income As Reported"])
    q_pretax_s = extract_dated_series(q_fin, ["Pretax Income"])
    q_tax_s = extract_dated_series(q_fin, ["Tax Provision"])
    q_ni_s = extract_dated_series(q_fin, ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"])
    q_ebitda_s = extract_dated_series(q_fin, ["EBITDA", "Normalized EBITDA"])
    q_int_exp_s = extract_dated_series(q_fin, ["Interest Expense", "Interest Expense Non Operating"])
    q_ocf_s = extract_dated_series(q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    q_fcf_s = extract_fcf_series(q_cf)

    q_eq_s = extract_dated_series(q_bs, ["Stockholders Equity", "Total Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    q_assets_s = extract_dated_series(q_bs, ["Total Assets"])
    q_liab_s = extract_dated_series(q_bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    q_debt_s = extract_dated_series(q_bs, ["Total Debt", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"])
    q_cash_s = extract_dated_series(q_bs, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents", "Cash Financial"])
    q_ic_s = extract_dated_series(q_bs, ["Invested Capital"])
    q_curr_a_s = extract_dated_series(q_bs, ["Current Assets", "Total Current Assets"])
    q_curr_l_s = extract_dated_series(q_bs, ["Current Liabilities", "Total Current Liabilities"])

    ttm_rev, ttm_dates = calc_ttm_from_quarterly(q_rev_s)
    ttm_gross, _ = calc_ttm_from_quarterly(q_gross_s)
    ttm_op, _ = calc_ttm_from_quarterly(q_op_s)
    ttm_pretax, _ = calc_ttm_from_quarterly(q_pretax_s)
    ttm_tax, _ = calc_ttm_from_quarterly(q_tax_s)
    ttm_ni, _ = calc_ttm_from_quarterly(q_ni_s)
    ttm_ebitda, _ = calc_ttm_from_quarterly(q_ebitda_s)
    ttm_int_exp, _ = calc_ttm_from_quarterly(q_int_exp_s)
    ttm_ocf, _ = calc_ttm_from_quarterly(q_ocf_s)
    ttm_fcf, _ = calc_ttm_from_quarterly(q_fcf_s)

    def latest_val(q_s: pd.Series, a_s: pd.Series):
        if not q_s.empty:
            return float(q_s.iloc[-1]), str(q_s.index[-1])
        if not a_s.empty:
            return float(a_s.iloc[-1]), str(a_s.index[-1])
        return None, None

    latest_eq, bs_date = latest_val(q_eq_s, eq_s)
    latest_assets, _ = latest_val(q_assets_s, assets_s)
    latest_liab, _ = latest_val(q_liab_s, liab_s)
    latest_debt, _ = latest_val(q_debt_s, debt_s)
    latest_cash, _ = latest_val(q_cash_s, cash_s)
    latest_ic, _ = latest_val(q_ic_s, ic_s)
    latest_curr_a, _ = latest_val(q_curr_a_s, curr_a_s)
    latest_curr_l, _ = latest_val(q_curr_l_s, curr_l_s)

    annual_dates = sorted(set(rev_s.index) | set(op_s.index) | set(ni_s.index) | set(fcf_s.index))
    annual_dates = annual_dates[-4:]

    rows = []
    roe_list, roic_list, opm_list, gm_list, nm_list, roa_list, cc_list, fcfm_list = [], [], [], [], [], [], [], []

    for dt in annual_dates:
        rev = rev_s.get(dt)
        gross = gross_s.get(dt)
        op = op_s.get(dt)
        ni = ni_s.get(dt)
        fcf = fcf_s.get(dt)
        eq = eq_s.get(dt)
        assets = assets_s.get(dt)
        debt = debt_s.get(dt)
        cash = cash_s.get(dt)
        pretax = pretax_s.get(dt)
        tax = tax_s.get(dt)
        ic_val = ic_s.get(dt)

        opm = (op / rev * 100.0) if (pd.notna(op) and pd.notna(rev) and rev > 0) else None
        gm = (gross / rev * 100.0) if (pd.notna(gross) and pd.notna(rev) and rev > 0) else None
        nm = (ni / rev * 100.0) if (pd.notna(ni) and pd.notna(rev) and rev > 0) else None
        fcfm = (fcf / rev * 100.0) if (pd.notna(fcf) and pd.notna(rev) and rev > 0) else None
        roe = (ni / eq * 100.0) if (pd.notna(ni) and pd.notna(eq) and eq > 0) else None
        roa = (ni / assets * 100.0) if (pd.notna(ni) and pd.notna(assets) and assets > 0) else None
        roic = calc_roic_single(op, eq, debt, cash, pretax, tax, ic_val)
        cc = (fcf / ni * 100.0) if (pd.notna(fcf) and pd.notna(ni) and ni > 0) else None

        if opm is not None: opm_list.append(opm)
        if gm is not None: gm_list.append(gm)
        if nm is not None: nm_list.append(nm)
        if fcfm is not None: fcfm_list.append(fcfm)
        if roe is not None: roe_list.append(roe)
        if roa is not None: roa_list.append(roa)
        if roic is not None: roic_list.append(roic)
        if cc is not None: cc_list.append(cc)

        rows.append({
            "기간": f"{dt[:7]}",
            "원본날짜": dt,
            "구분": "연간",
            "매출액": float(rev) if pd.notna(rev) else None,
            "영업이익": float(op) if pd.notna(op) else None,
            "순이익": float(ni) if pd.notna(ni) else None,
            "FCF": float(fcf) if pd.notna(fcf) else None,
            "매출총이익률(%)": round(gm, 1) if gm is not None else None,
            "영업이익률(%)": round(opm, 1) if opm is not None else None,
            "순이익률(%)": round(nm, 1) if nm is not None else None,
            "ROE(%)": round(roe, 1) if roe is not None else None,
            "ROIC(%)": round(roic, 1) if roic is not None else None,
        })

    has_newer_ttm = False
    latest_annual_date = annual_dates[-1] if annual_dates else ""
    if ttm_rev is not None and ttm_dates and (not latest_annual_date or ttm_dates[-1] > latest_annual_date):
        has_newer_ttm = True
        ttm_opm = (ttm_op / ttm_rev * 100.0) if (ttm_op is not None and ttm_rev > 0) else None
        ttm_gm = (ttm_gross / ttm_rev * 100.0) if (ttm_gross is not None and ttm_rev > 0) else None
        ttm_nm = (ttm_ni / ttm_rev * 100.0) if (ttm_ni is not None and ttm_rev > 0) else None
        ttm_fcfm = (ttm_fcf / ttm_rev * 100.0) if (ttm_fcf is not None and ttm_rev > 0) else None
        ttm_roe = (ttm_ni / latest_eq * 100.0) if (ttm_ni is not None and latest_eq and latest_eq > 0) else None
        ttm_roa = (ttm_ni / latest_assets * 100.0) if (ttm_ni is not None and latest_assets and latest_assets > 0) else None
        ttm_roic = calc_roic_single(ttm_op, latest_eq, latest_debt, latest_cash, ttm_pretax, ttm_tax, latest_ic)
        rows.append({
            "기간": f"TTM({ttm_dates[-1][:7]})",
            "원본날짜": ttm_dates[-1],
            "구분": "TTM",
            "매출액": ttm_rev,
            "영업이익": ttm_op,
            "순이익": ttm_ni,
            "FCF": ttm_fcf,
            "매출총이익률(%)": round(ttm_gm, 1) if ttm_gm is not None else None,
            "영업이익률(%)": round(ttm_opm, 1) if ttm_opm is not None else None,
            "순이익률(%)": round(ttm_nm, 1) if ttm_nm is not None else None,
            "ROE(%)": round(ttm_roe, 1) if ttm_roe is not None else None,
            "ROIC(%)": round(ttm_roic, 1) if ttm_roic is not None else None,
        })
    else:
        ttm_rev = float(rev_s.iloc[-1]) if not rev_s.empty else None
        ttm_gross = float(gross_s.iloc[-1]) if not gross_s.empty else None
        ttm_op = float(op_s.iloc[-1]) if not op_s.empty else None
        ttm_ni = float(ni_s.iloc[-1]) if not ni_s.empty else None
        ttm_fcf = float(fcf_s.iloc[-1]) if not fcf_s.empty else None
        ttm_ebitda = float(ebitda_s.iloc[-1]) if not ebitda_s.empty else None
        ttm_int_exp = float(int_exp_s.iloc[-1]) if not int_exp_s.empty else None
        ttm_ocf = float(ocf_s.iloc[-1]) if not ocf_s.empty else None
        ttm_opm = opm_list[-1] if opm_list else None
        ttm_gm = gm_list[-1] if gm_list else None
        ttm_nm = nm_list[-1] if nm_list else None
        ttm_fcfm = fcfm_list[-1] if fcfm_list else None
        ttm_roe = roe_list[-1] if roe_list else None
        ttm_roa = roa_list[-1] if roa_list else None
        ttm_roic = roic_list[-1] if roic_list else None

    trend_df = pd.DataFrame(rows)

    if not trend_df.empty:
        rev_yoy_vals, rev_yoy_strs = [], []
        op_yoy_vals, op_yoy_strs = [], []
        for idx in range(len(trend_df)):
            if idx == 0:
                rev_yoy_vals.append(None); rev_yoy_strs.append("-")
                op_yoy_vals.append(None); op_yoy_strs.append("-")
            else:
                rv, rs = safe_yoy(trend_df.loc[idx, "매출액"], trend_df.loc[idx - 1, "매출액"])
                ov, os_ = safe_yoy(trend_df.loc[idx, "영업이익"], trend_df.loc[idx - 1, "영업이익"])
                rev_yoy_vals.append(round(rv, 1) if rv is not None else None)
                rev_yoy_strs.append(rs)
                op_yoy_vals.append(round(ov, 1) if ov is not None else None)
                op_yoy_strs.append(os_)
        trend_df["매출YoY(%)"] = rev_yoy_vals
        trend_df["매출YoY표기"] = rev_yoy_strs
        trend_df["영업이익YoY(%)"] = op_yoy_vals
        trend_df["영업이익YoY표기"] = op_yoy_strs

    # 현재가: 한국 종목은 네이버 실시간 시세 우선, 없으면 Yahoo
    price = None
    if naver_bundle and naver_bundle.get("realtime_price"):
        price = float(naver_bundle["realtime_price"])
    if price is None:
        price = info.get("currentPrice") or info.get("regularMarketPrice")
    if price is None and not hist_1y.empty and "Close" in hist_1y.columns:
        price = float(hist_1y["Close"].iloc[-1])

    mcap = info.get("marketCap")
    trade_ccy = (info.get("currency") or "").upper()
    fin_ccy = (info.get("financialCurrency") or trade_ccy).upper()
    same_ccy = (trade_ccy == fin_ccy) and bool(trade_ccy)

    high_52w = float(hist_1y["High"].max()) if (not hist_1y.empty and "High" in hist_1y.columns) else info.get("fiftyTwoWeekHigh")
    low_52w = float(hist_1y["Low"].min()) if (not hist_1y.empty and "Low" in hist_1y.columns) else info.get("fiftyTwoWeekLow")
    if price and high_52w and price > high_52w:
        high_52w = price
    if price and low_52w and price < low_52w:
        low_52w = price
    drawdown_52w = ((high_52w - price) / high_52w * 100.0) if (high_52w and price and high_52w > 0) else None
    if drawdown_52w is not None and drawdown_52w < 0:
        drawdown_52w = 0.0

    # 배당수익률: 최근 365일 실제 배당 합계 / 현재가
    div_yield_pct = None
    div_source = "없음"
    if not divs.empty and price and price > 0:
        try:
            cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.Timedelta(days=365)
            div_12m = float(divs[divs.index >= cutoff].sum())
            if div_12m >= 0:
                div_yield_pct = (div_12m / price) * 100.0
                div_source = f"최근 12개월 실제 배당 합계 ({div_12m:,.2f} {trade_ccy})"
        except Exception:
            pass
    if div_yield_pct is None and info.get("dividendRate") is not None and price and price > 0:
        div_yield_pct = (float(info["dividendRate"]) / price) * 100.0
        div_source = "연간 배당금(dividendRate)"
    elif div_yield_pct is None and info.get("trailingAnnualDividendYield") is not None:
        div_yield_pct = float(info["trailingAnnualDividendYield"]) * 100.0
        div_source = "trailingAnnualDividendYield"

    dte_debt = (latest_debt / latest_eq * 100.0) if (latest_debt is not None and latest_eq and latest_eq > 0) else info.get("debtToEquity")
    dte_liab = (latest_liab / latest_eq * 100.0) if (latest_liab is not None and latest_eq and latest_eq > 0) else info.get("naverDebtRatio")
    curr_r = (latest_curr_a / latest_curr_l) if (latest_curr_a is not None and latest_curr_l and latest_curr_l > 0) else info.get("currentRatio")

    pe_calc = (mcap / ttm_ni) if (same_ccy and mcap and ttm_ni and ttm_ni > 0) else None
    pe = pe_calc if pe_calc is not None else info.get("trailingPE")
    f_pe = info.get("forwardPE")

    pbr_calc = (mcap / latest_eq) if (same_ccy and mcap and latest_eq and latest_eq > 0) else None
    pbr = pbr_calc if pbr_calc is not None else info.get("priceToBook")

    ev = info.get("enterpriseValue")
    if ev is None and same_ccy and mcap is not None and latest_debt is not None and latest_cash is not None:
        ev = mcap + latest_debt - latest_cash
    ev_ebitda_calc = (ev / ttm_ebitda) if (same_ccy and ev and ttm_ebitda and ttm_ebitda > 0) else None
    ev_ebitda = ev_ebitda_calc if ev_ebitda_calc is not None else info.get("enterpriseToEbitda")

    fcf_yield = (ttm_fcf / mcap * 100.0) if (same_ccy and ttm_fcf is not None and mcap and mcap > 0) else None
    net_cash_ratio = (
        ((latest_cash - latest_debt) / mcap * 100.0)
        if (same_ccy and latest_cash is not None and latest_debt is not None and mcap and mcap > 0)
        else None
    )

    ttm_cash_conv = (ttm_fcf / ttm_ni * 100.0) if (ttm_fcf is not None and ttm_ni and ttm_ni > 0) else None
    avg_cash_conv = (sum(cc_list) / len(cc_list)) if cc_list else ttm_cash_conv

    avg_roe = (sum(roe_list) / len(roe_list)) if roe_list else ttm_roe
    avg_roic = (sum(roic_list) / len(roic_list)) if roic_list else ttm_roic
    avg_opm = (sum(opm_list) / len(opm_list)) if opm_list else ttm_opm
    avg_gm = (sum(gm_list) / len(gm_list)) if gm_list else ttm_gm
    avg_fcfm = (sum(fcfm_list) / len(fcfm_list)) if fcfm_list else ttm_fcfm

    rev_cagr = calc_cagr_dated(rev_s.tail(4))
    rev_yoy_latest = None
    if len(rev_s) >= 2:
        rev_yoy_latest, _ = safe_yoy(rev_s.iloc[-1], rev_s.iloc[-2])
    if has_newer_ttm and len(rev_s) >= 1:
        yoy_ttm, _ = safe_yoy(ttm_rev, rev_s.iloc[-1])
        if yoy_ttm is not None:
            rev_yoy_latest = yoy_ttm
    if rev_cagr is None:
        rev_cagr = rev_yoy_latest

    ni_cagr = calc_cagr_dated(ni_s.tail(4))
    ni_yoy_latest = None
    if len(ni_s) >= 2:
        ni_yoy_latest, ni_yoy_label = safe_yoy(ni_s.iloc[-1], ni_s.iloc[-2])
    else:
        ni_yoy_label = "-"
    if has_newer_ttm and len(ni_s) >= 1:
        yoy_ni_ttm, label_ni_ttm = safe_yoy(ttm_ni, ni_s.iloc[-1])
        if yoy_ni_ttm is not None or label_ni_ttm in ("흑자전환", "적자전환"):
            ni_yoy_latest = yoy_ni_ttm
            ni_yoy_label = label_ni_ttm

    earn_growth = ni_cagr if ni_cagr is not None else ni_yoy_latest
    if earn_growth is None and info.get("earningsGrowth") is not None:
        earn_growth = float(info["earningsGrowth"]) * 100.0

    ni_recent = ni_s.tail(4).dropna()
    fcf_recent = fcf_s.tail(4).dropna()

    peg = info.get("pegRatio")
    if (peg is None or peg <= 0) and pe and pe > 0 and earn_growth and earn_growth > 1.0:
        peg = pe / earn_growth

    # 리스크 방지 전용 핵심 재무 지표 (이자보상배율 · 순차입금/EBITDA · OCF/총부채 · Beta)
    int_exp_val = ttm_int_exp
    if int_exp_val is None and not int_exp_s.empty:
        int_exp_val = float(int_exp_s.iloc[-1])
    interest_cov = None
    interest_cov_note = "영업이익 / 이자비용"
    if ttm_op is not None and pd.notna(ttm_op):
        if int_exp_val is not None and pd.notna(int_exp_val) and abs(float(int_exp_val)) > 0:
            interest_cov = float(ttm_op) / abs(float(int_exp_val))
            interest_cov_note = f"영업이익 {format_big_money(ttm_op, fin_ccy)} / 이자비용 {format_big_money(abs(float(int_exp_val)), fin_ccy)}"
        elif latest_debt is not None and float(latest_debt) <= 0 and float(ttm_op) > 0:
            interest_cov = 99.0
            interest_cov_note = "무차입(유이자부채 0) + 영업흑자"

    ebitda_val = ttm_ebitda
    if ebitda_val is None and not ebitda_s.empty:
        ebitda_val = float(ebitda_s.iloc[-1])
    net_debt_ebitda = None
    if (
        latest_debt is not None
        and latest_cash is not None
        and ebitda_val is not None
        and pd.notna(ebitda_val)
        and float(ebitda_val) > 0
    ):
        net_debt_ebitda = (float(latest_debt) - float(latest_cash)) / float(ebitda_val)

    ocf_val = ttm_ocf
    if ocf_val is None and not ocf_s.empty:
        ocf_val = float(ocf_s.iloc[-1])
    ocf_to_liab = (
        (float(ocf_val) / float(latest_liab) * 100.0)
        if (ocf_val is not None and pd.notna(ocf_val) and latest_liab is not None and float(latest_liab) > 0)
        else None
    )

    beta_val = None
    try:
        raw_beta = info.get("beta")
        if raw_beta is not None and pd.notna(raw_beta):
            bf = float(raw_beta)
            if -5.0 < bf < 10.0:
                beta_val = bf
    except Exception:
        beta_val = None

    metrics = {
        "price": price,
        "mcap": mcap,
        "currency": trade_ccy,
        "fin_currency": fin_ccy,
        "same_ccy": same_ccy,
        "years_count": len(annual_dates),
        "annual_range": f"{annual_dates[0][:7]} ~ {annual_dates[-1][:7]}" if annual_dates else "없음",
        "has_newer_ttm": has_newer_ttm,
        "ttm_range": f"{ttm_dates[0][:7]} ~ {ttm_dates[-1][:7]}" if ttm_dates else "연간 기준과 동일",
        "bs_date": bs_date or "-",
        "ttm_rev": ttm_rev,
        "ttm_op": ttm_op,
        "ttm_ni": ttm_ni,
        "ttm_fcf": ttm_fcf,
        "ttm_roe": ttm_roe,
        "avg_roe": avg_roe,
        "ttm_roic": ttm_roic,
        "avg_roic": avg_roic,
        "ttm_opm": ttm_opm,
        "avg_opm": avg_opm,
        "ttm_gm": ttm_gm,
        "avg_gm": avg_gm,
        "ttm_nm": ttm_nm,
        "ttm_fcfm": ttm_fcfm,
        "avg_fcfm": avg_fcfm,
        "ttm_roa": ttm_roa,
        "ttm_cash_conv": ttm_cash_conv,
        "avg_cash_conv": avg_cash_conv,
        "rev_cagr": rev_cagr,
        "rev_yoy": rev_yoy_latest,
        "ni_cagr": ni_cagr,
        "ni_yoy": ni_yoy_latest,
        "ni_yoy_label": ni_yoy_label,
        "earn_growth": earn_growth,
        "dte_debt": dte_debt,
        "dte_liab": dte_liab,
        "curr_r": curr_r,
        "ni_pos_cnt": int((ni_recent > 0).sum()),
        "ni_tot_cnt": len(ni_recent),
        "fcf_pos_cnt": int((fcf_recent > 0).sum()),
        "fcf_tot_cnt": len(fcf_recent),
        "pe": pe,
        "f_pe": f_pe,
        "pbr": pbr,
        "ev_ebitda": ev_ebitda,
        "fcf_yield": fcf_yield,
        "net_cash_ratio": net_cash_ratio,
        "div_yield_pct": div_yield_pct,
        "div_source": div_source,
        "drawdown_52w": drawdown_52w,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "peg": peg,
        "interest_cov": interest_cov,
        "interest_cov_note": interest_cov_note,
        "net_debt_ebitda": net_debt_ebitda,
        "ocf_to_liab": ocf_to_liab,
        "beta": beta_val,
    }

    raw_audit = {
        "시가총액": format_big_money(mcap, trade_ccy),
        "최신 매출액(TTM)": format_big_money(ttm_rev, fin_ccy),
        "최신 영업이익(TTM)": format_big_money(ttm_op, fin_ccy),
        "최신 순이익(TTM)": format_big_money(ttm_ni, fin_ccy),
        "최신 잉여현금흐름(TTM FCF)": format_big_money(ttm_fcf, fin_ccy),
        "자본총계(Equity)": format_big_money(latest_eq, fin_ccy),
        "총부채(Liabilities)": format_big_money(latest_liab, fin_ccy),
        "유이자차입금(Total Debt)": format_big_money(latest_debt, fin_ccy),
        "현금 및 단기투자자산": format_big_money(latest_cash, fin_ccy),
        "차입금비율(미국식 Debt/Equity)": format_pct(dte_debt),
        "총부채비율(한국식 Liabilities/Equity)": format_pct(dte_liab),
        "이자보상배율(영업이익/이자비용)": f"{interest_cov:.1f}배" if interest_cov is not None else "-",
        "순차입금/EBITDA": f"{net_debt_ebitda:.2f}배" if net_debt_ebitda is not None else "-",
        "영업현금흐름/총부채": format_pct(ocf_to_liab),
        "시장 민감도(Beta)": f"{beta_val:.2f}" if beta_val is not None else "-",
        "배당수익률 산출 기준": div_source,
    }
    return metrics, trend_df, raw_audit


# ─────────────────────────────────────────────────────────────────────────────
# 6. 증권사별 목표주가 통합 빌더 (국내 네이버 20개사 + 미국/글로벌 월가 30개사)
# ─────────────────────────────────────────────────────────────────────────────
def extract_global_broker_targets(ud_df: pd.DataFrame, price: float | None, currency: str) -> pd.DataFrame:
    """yfinance upgrades_downgrades에서 증권사별 최신 목표주가(최대 30개 고유 기관) 추출"""
    if ud_df is None or ud_df.empty:
        return pd.DataFrame()

    df = ud_df.copy().reset_index()
    date_col = df.columns[0]
    try:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
        df = df.sort_values(by=date_col, ascending=False)
    except Exception:
        pass

    # 대소문자 무관하게 목표가 컬럼 탐지
    col_map = {str(c).lower(): c for c in df.columns}
    cur_tp_col = col_map.get("currentpricetarget")
    pri_tp_col = col_map.get("priorpricetarget")
    pt_act_col = col_map.get("pricetargetaction")

    if cur_tp_col is None:
        return pd.DataFrame()

    pt_act_map = {
        "raises": "⬆️ 상향",
        "lowers": "⬇️ 하향",
        "maintains": "➡️ 유지",
        "reiterates": "🔁 재확인",
        "announces": "🆕 신규",
        "initiates": "🆕 신규",
    }

    seen_firms = set()
    rows = []
    for _, row in df.iterrows():
        firm = str(row.get("Firm") or "").strip()
        if not firm or firm in seen_firms:
            continue
        cur_tp = pd.to_numeric(row.get(cur_tp_col), errors="coerce")
        if pd.isna(cur_tp) or float(cur_tp) <= 0:
            continue

        seen_firms.add(firm)
        cur_val = float(cur_tp)
        pri_val = pd.to_numeric(row.get(pri_tp_col), errors="coerce") if pri_tp_col else None
        pri_val = float(pri_val) if (pri_val is not None and pd.notna(pri_val) and float(pri_val) > 0) else None

        dt_val = row.get(date_col)
        dt_str = dt_val.strftime("%Y-%m-%d") if pd.notna(dt_val) and hasattr(dt_val, "strftime") else str(dt_val)[:10]

        act_raw = str(row.get(pt_act_col) or "").strip().lower() if pt_act_col else ""
        if act_raw in pt_act_map:
            act_label = pt_act_map[act_raw]
        elif pri_val is not None:
            act_label = "⬆️ 상향" if cur_val > pri_val else ("⬇️ 하향" if cur_val < pri_val else "➡️ 유지")
        else:
            act_label = "-"

        upside = ((cur_val - price) / price * 100.0) if (price and price > 0) else None
        rows.append({
            "날짜": dt_str,
            "증권사": firm,
            "목표주가_숫자": cur_val,
            "목표주가": format_price_val(cur_val, currency),
            "이전 목표가": format_price_val(pri_val, currency) if pri_val else "-",
            "조정": act_label,
            "투자의견": str(row.get("ToGrade") or "-").strip() or "-",
            "상승여력": f"{upside:+.1f}%" if upside is not None else "-",
        })
        if len(rows) >= 30:
            break

    return pd.DataFrame(rows)


def build_kr_broker_targets_table(kr_raw_df: pd.DataFrame, price: float | None, currency: str) -> pd.DataFrame:
    """국내 네이버 증권사별 리포트 DataFrame을 상승여력 포함 표시용 테이블로 가공"""
    if kr_raw_df is None or kr_raw_df.empty:
        return pd.DataFrame()
    rows = []
    for _, r in kr_raw_df.iterrows():
        tp = r.get("목표주가_숫자")
        tp_valid = (tp is not None and pd.notna(tp) and float(tp) > 0)
        tp_val = float(tp) if tp_valid else None
        upside = ((tp_val - price) / price * 100.0) if (tp_val and price and price > 0) else None
        rows.append({
            "날짜": r.get("날짜", "-"),
            "증권사": r.get("증권사", "-"),
            "목표주가_숫자": tp_val,
            "목표주가": format_price_val(tp_val, currency) if tp_val else "미제시",
            "투자의견": r.get("투자의견", "-"),
            "상승여력": f"{upside:+.1f}%" if upside is not None else "-",
            "리포트 제목": r.get("리포트 제목", "-"),
            "링크": r.get("링크", ""),
        })
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────────────────────────────────────
# 7. 독점력(경제적 해자) · 애널리스트/실적/뉴스 파서
# ─────────────────────────────────────────────────────────────────────────────
def evaluate_monopoly_power(m: dict) -> dict:
    gm = m["ttm_gm"] if m["ttm_gm"] is not None else m["avg_gm"]
    opm = m["ttm_opm"] if m["ttm_opm"] is not None else m["avg_opm"]
    roic = m["ttm_roic"] if m["ttm_roic"] is not None else m["avg_roic"]
    fcfm = m["ttm_fcfm"] if m["ttm_fcfm"] is not None else m["avg_fcfm"]

    def score_linear(val, low, high, max_pts):
        if val is None or pd.isna(val):
            return None
        clipped = min(max((float(val) - low) / (high - low), 0.0), 1.0)
        return round(clipped * max_pts, 1)

    items = []
    pairs = [
        ("가격결정력 (매출총이익률)", gm, 20.0, 65.0, 30, "원가 대비 높은 판매가를 유지할수록 대체 불가능한 독점력이 강합니다."),
        ("수익 독점력 (영업이익률)", opm, 8.0, 35.0, 25, "경쟁이 치열한 시장은 마진이 깎이지만, 독과점 기업은 높은 영업이익률을 지킵니다."),
        ("자본 진입장벽 (ROIC)", roic, 8.0, 28.0, 25, "신규 경쟁자가 진입해도 쉽게 따라올 수 없는 자본효율(초과수익)을 뜻합니다."),
        ("현금 지배력 (FCF 마진)", fcfm, 5.0, 28.0, 20, "매출 중 실제 현금으로 남는 비율이 높을수록 가격·공급망 협상력이 강합니다."),
    ]
    earned, avail = 0.0, 0
    for title, val, lo, hi, w, desc in pairs:
        sc = score_linear(val, lo, hi, w)
        if sc is not None:
            earned += sc
            avail += w
            pct_fill = round(sc / w * 100)
        else:
            pct_fill = 0
        items.append({
            "항목": title,
            "수치": format_pct(val),
            "점수": f"{sc:g} / {w}" if sc is not None else f"- / {w}",
            "달성도": pct_fill,
            "해석": desc,
        })

    total = round((earned / avail) * 100) if avail >= 40 else 0
    if total >= 80:
        grade, summary = "👑 초강력 독과점 / Wide Moat", "압도적인 가격결정력과 높은 진입장벽을 보유한 최상위 해자 구조입니다."
    elif total >= 60:
        grade, summary = "🛡️ 우위 해자 / Strong Moat", "업계 상위권의 수익성과 경쟁 우위를 갖춘 우량 과점 사업자입니다."
    elif total >= 40:
        grade, summary = "⚖️ 제한적 해자 / Narrow Moat", "일정 수준의 경쟁력은 있으나 경기·경쟁 강도에 따라 마진이 흔들릴 수 있습니다."
    else:
        grade, summary = "⚔️ 치열한 경쟁 / No Moat", "가격결정력이 약하거나 대규모 설비·원가 경쟁에 노출된 구조입니다."

    return {"score": total, "coverage": avail, "grade": grade, "summary": summary, "items": items}


def build_company_tags(info: dict, m: dict, moat: dict) -> list[str]:
    tags = []
    mcap = m.get("mcap")
    ccy = m.get("currency")
    if mcap:
        if (ccy == "USD" and mcap >= 200e9) or (ccy == "KRW" and mcap >= 50e12):
            tags.append("🏢 초대형주(Mega Cap)")
        elif (ccy == "USD" and mcap >= 10e9) or (ccy == "KRW" and mcap >= 5e12):
            tags.append("🏛️ 대형주(Large Cap)")
        else:
            tags.append("🌱 중소형주")
    if moat["score"] >= 75:
        tags.append("👑 초고마진 해자")
    if m.get("rev_yoy") is not None and m["rev_yoy"] >= 20:
        tags.append("🚀 고성장주")
    if m.get("net_cash_ratio") is not None and m["net_cash_ratio"] >= 10:
        tags.append("💰 순현금 우량")
    if m.get("div_yield_pct") is not None and m["div_yield_pct"] >= 3.0:
        tags.append("💵 고배당주")
    beta = info.get("beta")
    if beta is not None:
        if beta >= 1.4:
            tags.append(f"⚡ 고변동성(Beta {beta:.2f})")
        elif beta <= 0.8:
            tags.append(f"🧊 저변동성(Beta {beta:.2f})")
    return tags


def parse_analyst_recommendations(rec_df: pd.DataFrame) -> pd.DataFrame:
    if rec_df is None or rec_df.empty:
        return pd.DataFrame()
    cols_lower = {c.lower(): c for c in rec_df.columns}
    needed = ["strongbuy", "buy", "hold", "sell", "strongsell"]
    if not any(k in cols_lower for k in needed):
        return pd.DataFrame()

    period_labels = {"0m": "이번 달", "-1m": "1개월 전", "-2m": "2개월 전", "-3m": "3개월 전"}
    rows = []
    for idx, row in rec_df.head(4).iterrows():
        p_raw = str(row[cols_lower["period"]]) if "period" in cols_lower else str(idx)
        rows.append({
            "시점": period_labels.get(p_raw, p_raw),
            "강력매수": int(row.get(cols_lower.get("strongbuy", ""), 0) or 0),
            "매수": int(row.get(cols_lower.get("buy", ""), 0) or 0),
            "보유(중립)": int(row.get(cols_lower.get("hold", ""), 0) or 0),
            "매도": int(row.get(cols_lower.get("sell", ""), 0) or 0),
            "강력매도": int(row.get(cols_lower.get("strongsell", ""), 0) or 0),
        })
    return pd.DataFrame(rows)


def parse_upgrades_downgrades(ud_df: pd.DataFrame, currency: str) -> pd.DataFrame:
    if ud_df is None or ud_df.empty:
        return pd.DataFrame()

    df = ud_df.copy().reset_index()
    date_col = df.columns[0]
    try:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
        df = df.sort_values(by=date_col, ascending=False)
    except Exception:
        pass

    col_map = {str(c).lower(): c for c in df.columns}
    cur_tp_col = col_map.get("currentpricetarget")
    pri_tp_col = col_map.get("priorpricetarget")

    action_map = {
        "up": "⬆️ 상향",
        "down": "⬇️ 하향",
        "main": "➡️ 유지",
        "reit": "🔁 재확인",
        "init": "🆕 신규개시",
    }

    rows = []
    for _, row in df.head(15).iterrows():
        dt_val = row.get(date_col)
        dt_str = dt_val.strftime("%Y-%m-%d") if pd.notna(dt_val) and hasattr(dt_val, "strftime") else str(dt_val)[:10]
        act_raw = str(row.get("Action", "") or "").lower().strip()
        from_g = str(row.get("FromGrade", "") or "").strip()
        to_g = str(row.get("ToGrade", "") or "").strip()

        cur_tp = pd.to_numeric(row.get(cur_tp_col), errors="coerce") if cur_tp_col else None
        pri_tp = pd.to_numeric(row.get(pri_tp_col), errors="coerce") if pri_tp_col else None
        tp_str = "-"
        if cur_tp is not None and pd.notna(cur_tp) and float(cur_tp) > 0:
            if pri_tp is not None and pd.notna(pri_tp) and float(pri_tp) > 0:
                tp_str = f"{format_price_val(pri_tp, currency)} → {format_price_val(cur_tp, currency)}"
            else:
                tp_str = format_price_val(cur_tp, currency)

        rows.append({
            "날짜": dt_str,
            "기관(증권사)": str(row.get("Firm", "-") or "-"),
            "조치": action_map.get(act_raw, act_raw or "-"),
            "투자의견": f"{from_g} → {to_g}" if (from_g and to_g and from_g != to_g) else (to_g or "-"),
            "목표주가 변화": tp_str,
        })
    return pd.DataFrame(rows)


def parse_earnings_surprise(eh_df: pd.DataFrame, ed_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    if eh_df is not None and not eh_df.empty:
        df = eh_df.copy().reset_index()
        date_col = df.columns[0]
        for _, row in df.tail(6).iterrows():
            est = pd.to_numeric(row.get("epsEstimate"), errors="coerce")
            act = pd.to_numeric(row.get("epsActual"), errors="coerce")
            surp = pd.to_numeric(row.get("surprisePercent"), errors="coerce")
            if pd.isna(est) and pd.isna(act):
                continue
            surp_pct = (float(surp) * 100.0) if (pd.notna(surp) and abs(float(surp)) < 5.0) else (float(surp) if pd.notna(surp) else None)
            dt_str = str(row.get(date_col))[:10]
            rows.append({
                "분기": dt_str,
                "예상 EPS": round(float(est), 2) if pd.notna(est) else None,
                "실제 EPS": round(float(act), 2) if pd.notna(act) else None,
                "서프라이즈(%)": round(surp_pct, 1) if surp_pct is not None else None,
            })
    elif ed_df is not None and not ed_df.empty:
        df = ed_df.copy().reset_index()
        date_col = df.columns[0]
        for _, row in df.iterrows():
            est = pd.to_numeric(row.get("EPS Estimate"), errors="coerce")
            act = pd.to_numeric(row.get("Reported EPS"), errors="coerce")
            surp = pd.to_numeric(row.get("Surprise(%)"), errors="coerce")
            if pd.isna(act):
                continue
            dt_str = str(row.get(date_col))[:10]
            rows.append({
                "분기": dt_str,
                "예상 EPS": round(float(est), 2) if pd.notna(est) else None,
                "실제 EPS": round(float(act), 2) if pd.notna(act) else None,
                "서프라이즈(%)": round(float(surp), 1) if pd.notna(surp) else None,
            })
        rows = sorted(rows, key=lambda x: x["분기"])[-6:]
    return pd.DataFrame(rows)


def parse_news_items(news_list: list) -> list[dict]:
    parsed = []
    for item in (news_list or [])[:6]:
        if not isinstance(item, dict):
            continue
        if "content" in item and isinstance(item["content"], dict):
            c = item["content"]
            title = c.get("title") or ""
            pub = (c.get("provider") or {}).get("displayName") or ""
            link = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or ""
            dt_raw = c.get("pubDate") or ""
            dt_str = str(dt_raw)[:10] if dt_raw else ""
        else:
            title = item.get("title") or ""
            pub = item.get("publisher") or ""
            link = item.get("link") or ""
            ts = item.get("providerPublishTime")
            dt_str = pd.to_datetime(ts, unit="s").strftime("%Y-%m-%d") if ts else ""
        if title:
            parsed.append({"title": title, "publisher": pub, "link": link, "date": dt_str})
    return parsed


# ─────────────────────────────────────────────────────────────────────────────
# 8. 24인 전문가 채점 엔진 (experts_engine.py에서 불러옴)
#    - 전세계 TOP10 투자 대가 (10명)
#    - 전세계 연수익률 10%+ 애널리스트 TOP7 (7명)
#    - 전세계 하락장 수익률 10%+ 애널리스트 TOP5 (5명)
#    - 한국 스페셜: 오건영 단장 · 윤지호 (2명)
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# 9. 상세 근거 & 리스크 방지 팝업 모달 렌더러
# ─────────────────────────────────────────────────────────────────────────────
def render_expert_detail_body(res: dict, company_label: str):
    st.markdown(f"**대상 종목:** {company_label}")
    risk_val = f"{res['risk_score']}점 / 100점" if res.get("risk_score") is not None else "산출 불가"
    if hasattr(st, "grid"):
        with st.grid(4, min_column_width=135, gap="small"):
            st.metric("종합 점수", f"{res['score']}점 / 100점", border=True)
            st.metric("🛡️ 리스크 방어", risk_val, border=True)
            st.metric("데이터 반영률", f"{res['coverage']}%", border=True)
            st.metric("항목 분포", res["summary_badges"], border=True)
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("종합 점수", f"{res['score']}점 / 100점")
        c2.metric("🛡️ 리스크 방어", risk_val)
        c3.metric("데이터 반영률", f"{res['coverage']}%")
        c4.metric("항목 분포", res["summary_badges"])

    st.caption(f"{res['country']} · {res['role']} · 소속/대표: {res.get('affiliation', '-')} · 핵심 키워드: {res['style']}")

    with st.container(border=True):
        if res.get("track_record"):
            st.markdown(f"**📌 대표 실적·배경:** {res['track_record']}")
        if res.get("strategy"):
            st.markdown(f"**🎯 핵심 투자 방식:** {res['strategy']}")
        if res.get("risk_rule"):
            st.markdown(f"**🛡️ 리스크 방지 원칙:** {res['risk_rule']}")

    st.divider()

    for item in res["details"]:
        with st.container(border=True):
            top_l, top_r = st.columns([3.2, 1.1])
            kind_badge = item.get("구분", "📈 투자 기준")
            with top_l:
                st.markdown(f"`{kind_badge}` &nbsp; **{item['지표']}** &nbsp; `{item['등급']}`")
            with top_r:
                st.markdown(f"<div style='text-align:right; font-weight:700;'>점수: {item['점수']}</div>", unsafe_allow_html=True)

            m1, m2 = st.columns(2)
            m1.markdown(f"- **기업 수치:** `{item['기업 수치']}`")
            m2.markdown(f"- **전문가 기준:** `{item['기준']}`")

            if item.get("보조 정보"):
                st.caption(f"참고 데이터: {item['보조 정보']}")
            reason_prefix = "🛡️ **리스크 판정 근거:**" if item.get("is_risk") else "💡 **판정 근거:**"
            st.write(f"{reason_prefix} {item['판정 근거']}")


if hasattr(st, "dialog"):
    @st.dialog("🔍 전문가 상세 투자 근거 & 리스크 방지 분석", width="large")
    def open_expert_dialog(res: dict, company_label: str):
        st.subheader(f"{res['flag']} {res['name']} ({res['score']}점)")
        render_expert_detail_body(res, company_label)
else:
    open_expert_dialog = None


# ─────────────────────────────────────────────────────────────────────────────
# 10. 고가독성 Altair 차트 빌더
# ─────────────────────────────────────────────────────────────────────────────
def make_grouped_bar_chart(df: pd.DataFrame, cols: list[str], colors: list[str], currency: str, title: str):
    valid_cols = [c for c in cols if c in df.columns and df[c].notna().any()]
    if not valid_cols:
        return None

    max_val = max(abs(df[c].dropna()).max() for c in valid_cols)
    scale, unit = get_unit_scale(float(max_val), currency)
    periods = list(df["기간"])

    long_rows = []
    for _, row in df.iterrows():
        for c in valid_cols:
            v = row[c]
            if pd.notna(v):
                scaled = float(v) / scale
                long_rows.append({
                    "기간": row["기간"],
                    "항목": c,
                    "값": round(scaled, 2),
                    "라벨": f"{scaled:,.1f}" if abs(scaled) >= 10 else f"{scaled:,.2f}",
                })
    long_df = pd.DataFrame(long_rows)
    if long_df.empty:
        return None

    color_enc = alt.Color(
        "항목:N",
        sort=valid_cols,
        scale=alt.Scale(domain=valid_cols, range=colors[: len(valid_cols)]),
        legend=alt.Legend(orient="top", title=None),
    )
    tooltips = [
        alt.Tooltip("기간:N", title="기간"),
        alt.Tooltip("항목:N", title="항목"),
        alt.Tooltip("값:Q", title=f"금액({unit})", format=",.2f"),
    ]

    if hasattr(alt, "XOffset"):
        base = alt.Chart(long_df).encode(
            x=alt.X("기간:N", sort=periods, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=12)),
            xOffset=alt.XOffset("항목:N", sort=valid_cols),
            y=alt.Y("값:Q", title=f"단위: {unit}"),
            color=color_enc,
            tooltip=tooltips,
        )
        bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=28)
        pos_text = base.transform_filter("datum.값 >= 0").mark_text(dy=-8, fontSize=11, fontWeight="bold").encode(text="라벨:N")
        neg_text = base.transform_filter("datum.값 < 0").mark_text(dy=12, fontSize=11, fontWeight="bold").encode(text="라벨:N")
        zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#94A3B8", strokeDash=[4, 4]).encode(y="y:Q")
        return (bars + pos_text + neg_text + zero_rule).properties(title=f"{title} (단위: {unit})", height=320)

    base = alt.Chart(long_df).encode(
        x=alt.X("항목:N", sort=valid_cols, title=None, axis=alt.Axis(labels=False, ticks=False)),
        y=alt.Y("값:Q", title=f"단위: {unit}"),
        color=color_enc,
        tooltip=tooltips,
    )
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=24)
    pos_text = base.transform_filter("datum.값 >= 0").mark_text(dy=-8, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    neg_text = base.transform_filter("datum.값 < 0").mark_text(dy=12, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    return (bars + pos_text + neg_text).properties(width=70, height=290).facet(
        column=alt.Column("기간:N", sort=periods, title=None, header=alt.Header(labelOrient="bottom", labelFontSize=12))
    ).properties(title=f"{title} (단위: {unit})")


def make_line_ratio_chart(df: pd.DataFrame, cols: list[str], colors: list[str], title: str):
    valid_cols = [c for c in cols if c in df.columns and df[c].notna().any()]
    if not valid_cols:
        return None

    periods = list(df["기간"])
    long_rows = []
    for _, row in df.iterrows():
        for c in valid_cols:
            v = row[c]
            if pd.notna(v):
                long_rows.append({
                    "기간": row["기간"],
                    "지표": c.replace("(%)", ""),
                    "수치": round(float(v), 1),
                    "라벨": f"{float(v):.1f}%",
                })
    long_df = pd.DataFrame(long_rows)
    if long_df.empty:
        return None

    clean_names = [c.replace("(%)", "") for c in valid_cols]
    base = alt.Chart(long_df).encode(
        x=alt.X("기간:N", sort=periods, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=12)),
        y=alt.Y("수치:Q", title="비율 (%)"),
        color=alt.Color(
            "지표:N",
            sort=clean_names,
            scale=alt.Scale(domain=clean_names, range=colors[: len(clean_names)]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("기간:N", title="기간"),
            alt.Tooltip("지표:N", title="지표"),
            alt.Tooltip("수치:Q", title="수치(%)", format=".1f"),
        ],
    )

    lines = base.mark_line(strokeWidth=3)
    points = base.mark_point(size=75, filled=True)
    labels = base.mark_text(dy=-11, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#94A3B8", strokeDash=[4, 4]).encode(y="y:Q")
    return (lines + points + labels + zero_rule).properties(title=title, height=320)


def make_growth_bar_chart(df: pd.DataFrame, col: str, title: str):
    sub = df[df[col].notna()].copy()
    if sub.empty:
        return None
    periods = list(sub["기간"])
    sub["구분색"] = sub[col].apply(lambda x: "성장(+)" if x >= 0 else "역성장(-)")
    sub["라벨"] = sub[col].apply(lambda x: f"{x:+.1f}%")

    base = alt.Chart(sub).encode(
        x=alt.X("기간:N", sort=periods, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=12)),
        y=alt.Y(f"{col}:Q", title="전년 대비 (%)"),
        color=alt.Color(
            "구분색:N",
            scale=alt.Scale(domain=["성장(+)", "역성장(-)"], range=["#10B981", "#EF4444"]),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip("기간:N", title="기간"),
            alt.Tooltip(f"{col}:Q", title="YoY(%)", format="+.1f"),
        ],
    )
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=36)
    pos_text = base.transform_filter(f"datum['{col}'] >= 0").mark_text(dy=-8, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    neg_text = base.transform_filter(f"datum['{col}'] < 0").mark_text(dy=12, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#94A3B8", strokeDash=[4, 4]).encode(y="y:Q")
    return (bars + pos_text + neg_text + zero_rule).properties(title=title, height=280)


def make_price_ma_chart(hist_1y: pd.DataFrame, currency: str):
    if hist_1y is None or hist_1y.empty or "Close" not in hist_1y.columns:
        return None
    df = hist_1y[["Close"]].copy().dropna()
    if df.empty:
        return None
    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA60"] = df["Close"].rolling(60).mean()
    df = df.reset_index()
    date_col = df.columns[0]
    df["날짜"] = pd.to_datetime(df[date_col]).dt.tz_localize(None)

    melted = df.melt(id_vars=["날짜"], value_vars=["Close", "MA20", "MA60"], var_name="구분", value_name="가격").dropna()
    name_map = {"Close": "종가", "MA20": "20일선", "MA60": "60일선"}
    melted["구분"] = melted["구분"].map(name_map)

    return (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.2)
        .encode(
            x=alt.X("날짜:T", title=None),
            y=alt.Y("가격:Q", title=f"주가 ({currency})", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "구분:N",
                sort=["종가", "20일선", "60일선"],
                scale=alt.Scale(domain=["종가", "20일선", "60일선"], range=["#2563EB", "#F59E0B", "#10B981"]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("구분:N", title="선"),
                alt.Tooltip("가격:Q", title="가격", format=",.2f"),
            ],
        )
        .properties(title="최근 1년 주가 및 이동평균선 추이", height=290)
    )


def make_broker_targets_bar_chart(df: pd.DataFrame, price: float | None, currency: str):
    """증권사별 개별 목표주가 수평 막대 차트 + 현재가 수직 기준선"""
    if df is None or df.empty or "목표주가_숫자" not in df.columns:
        return None
    sub = df[df["목표주가_숫자"].notna()].copy()
    if sub.empty:
        return None

    sub = sub.sort_values(by="목표주가_숫자", ascending=False).head(20)
    sub["구분색"] = sub["목표주가_숫자"].apply(
        lambda x: "현재가 상회" if (price is None or float(x) >= price) else "현재가 하회"
    )
    sub["라벨"] = sub["목표주가_숫자"].apply(
        lambda x: f"{float(x):,.0f}" if currency in ("KRW", "JPY") else f"{float(x):,.1f}"
    )

    order = list(sub["증권사"])
    chart_h = max(240, min(620, len(sub) * 28 + 50))

    base = alt.Chart(sub).encode(
        y=alt.Y("증권사:N", sort=order, title=None, axis=alt.Axis(labelLimit=115, labelFontSize=11)),
        x=alt.X("목표주가_숫자:Q", title=f"목표주가 ({currency})"),
        color=alt.Color(
            "구분색:N",
            scale=alt.Scale(domain=["현재가 상회", "현재가 하회"], range=["#10B981", "#EF4444"]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("증권사:N", title="증권사"),
            alt.Tooltip("목표주가:N", title="목표주가"),
            alt.Tooltip("상승여력:N", title="상승여력"),
            alt.Tooltip("투자의견:N", title="투자의견"),
            alt.Tooltip("날짜:N", title="발표일"),
        ],
    )
    bars = base.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=18)
    text = base.mark_text(align="left", dx=5, fontSize=11, fontWeight="bold").encode(text="라벨:N")

    layers = bars + text
    if price and price > 0:
        price_rule = alt.Chart(pd.DataFrame({"p": [float(price)]})).mark_rule(
            color="#2563EB", strokeWidth=2.2, strokeDash=[5, 4]
        ).encode(x="p:Q")
        layers = layers + price_rule

    return layers.properties(
        title=f"증권사별 최신 목표주가 비교 (파란 점선 = 현재가 {format_price_val(price, currency)})",
        height=chart_h,
    )


def make_analyst_rating_chart(rec_df: pd.DataFrame):
    if rec_df is None or rec_df.empty:
        return None
    cats = ["강력매수", "매수", "보유(중립)", "매도", "강력매도"]
    colors = ["#059669", "#34D399", "#FBBF24", "#FB923C", "#EF4444"]
    periods = list(rec_df["시점"])
    melted = rec_df.melt(id_vars=["시점"], value_vars=cats, var_name="의견", value_name="애널리스트 수")
    return (
        alt.Chart(melted)
        .mark_bar(size=36)
        .encode(
            x=alt.X("시점:N", sort=periods, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("애널리스트 수:Q", title="기관 수"),
            color=alt.Color("의견:N", sort=cats, scale=alt.Scale(domain=cats, range=colors), legend=alt.Legend(orient="top", title=None)),
            tooltip=["시점:N", "의견:N", "애널리스트 수:Q"],
        )
        .properties(title="월별 애널리스트 투자의견 분포", height=250)
    )


def make_market_share_bar_chart(share_df: pd.DataFrame):
    if share_df is None or share_df.empty:
        return None
    sub = share_df.copy()
    sub["라벨"] = sub["점유율_숫자"].apply(lambda x: f"{float(x):.1f}%")
    order = list(sub["기업명"])
    chart_h = max(210, min(420, len(sub) * 34 + 60))

    base = alt.Chart(sub).encode(
        y=alt.Y("기업명:N", sort=order, title=None, axis=alt.Axis(labelLimit=120, labelFontSize=11)),
        x=alt.X("점유율_숫자:Q", title="글로벌 주요 경쟁군 내 매출 점유율 (%)", scale=alt.Scale(domain=[0, min(100, float(sub["점유율_숫자"].max()) * 1.18 + 5)])),
        color=alt.Color(
            "대상여부:N",
            scale=alt.Scale(domain=["대상 기업", "경쟁사"], range=["#2563EB", "#94A3B8"]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("기업명:N", title="기업"),
            alt.Tooltip("경쟁군 점유율:N", title="매출 점유율"),
            alt.Tooltip("대상 대비 격차:N", title="대상 기업 대비 격차"),
            alt.Tooltip("연매출(USD):N", title="연매출(USD 환산)"),
            alt.Tooltip("영업이익률:N", title="영업이익률"),
        ],
    )
    bars = base.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=22)
    labels = base.mark_text(align="left", dx=6, fontSize=12, fontWeight="bold").encode(text="라벨:N")
    return (bars + labels).properties(title="글로벌 주요 경쟁사 대비 연매출(USD) 점유율 비교", height=chart_h)


# ─────────────────────────────────────────────────────────────────────────────
# 11. 메인 화면(UI)
# ─────────────────────────────────────────────────────────────────────────────
st.title("글로벌 투자 대가 & 애널리스트 종목 분석기")
st.caption("24인 대가·애널리스트 채점 & 리스크 방어 · 글로벌 점유율 격차 · 향후 3년 매출/영업이익 전망")

if "search_input" not in st.session_state:
    st.session_state.search_input = "SK하이닉스"

# 검색창 & 필터
col_search, col_country, col_role, col_mode = st.columns([2.0, 0.9, 1.6, 1.3])
with col_search:
    raw_query = st.text_input(
        "종목명 또는 티커 검색 (예: SK하이닉스, 현대차, 기아, NVDA, MSFT)",
        key="search_input",
    )
with col_country:
    country_filter = st.selectbox("국가 필터", ["전체", "미국", "한국", "유럽", "일본"])
with col_role:
    role_filter = st.selectbox("그룹 필터 (총 24인)", ["전체", *EXPERT_GROUPS])
with col_mode:
    eval_mode = st.selectbox("채점 기준 시점", ["최신 실적(TTM) 기준", "3~4년 평균 기준"])

use_ttm = (eval_mode == "최신 실적(TTM) 기준")
ticker, resolved_kr_name = resolve_user_query(raw_query)

if ticker:
    kr_code6 = extract_kr_code6(ticker)

    with st.spinner(f"{resolved_kr_name or ticker} 최신 주가 · 재무제표 · 기업 개요 · 목표주가를 불러오는 중..."):
        bundle = fetch_stock_bundle(ticker)
        naver_bundle = fetch_naver_kr_bundle(kr_code6) if kr_code6 else None
        bundle, data_sources = enrich_bundle_with_free_apis(ticker, bundle, kr_code6)
        info = dict(bundle["info"] or {})

        # 직접 입력 티커가 실패한 경우 영문 기업명 등 Yahoo 자동 검색으로 1회 자동 보정
        if (
            not info.get("shortName")
            and not info.get("longName")
            and bundle["hist_1y"].empty
            and not kr_code6
            and raw_query.strip()
        ):
            alt_tkr, alt_nm = search_yahoo_ticker(raw_query.strip())
            if alt_tkr and alt_tkr.upper() != ticker.upper():
                ticker = alt_tkr.upper()
                resolved_kr_name = TICKER_TO_KR_NAME.get(ticker) or resolved_kr_name or alt_nm
                kr_code6 = extract_kr_code6(ticker)
                bundle = fetch_stock_bundle(ticker)
                naver_bundle = fetch_naver_kr_bundle(kr_code6) if kr_code6 else None
                bundle, data_sources = enrich_bundle_with_free_apis(ticker, bundle, kr_code6)
                info = dict(bundle["info"] or {})

        if not resolved_kr_name and info.get("krName"):
            resolved_kr_name = info["krName"]
        bundle_for_analysis = dict(bundle, info=info)

    has_full_profile = bool(info.get("shortName") or info.get("longName") or info.get("koreanSummary"))
    has_any_core = bool(
        has_full_profile
        or info.get("currentPrice")
        or info.get("regularMarketPrice")
        or not bundle["hist_1y"].empty
        or not bundle["financials"].empty
    )
    has_naver_any = bool(
        naver_bundle and (
            naver_bundle.get("realtime_price")
            or naver_bundle.get("kr_name")
            or not naver_bundle["naver_finance_df"].empty
            or not naver_bundle["broker_targets_df"].empty
        )
    )

    if not has_any_core and not has_naver_any:
        err_msg = str(bundle.get("error") or "")
        st.error(
            f"'{raw_query}' 종목을 찾을 수 없거나 일시적으로 데이터를 불러오지 못했습니다. "
            "한글 종목명(예: SK하이닉스, 알트리아, 엔비디아) 또는 영문 티커(예: MO, NVDA, MSFT, 7203.T)로 다시 시도해 주세요."
        )
        if err_msg:
            st.caption(f"참고 오류 내용: {err_msg[:200]}")
        if st.button("🔄 다시 시도", key=f"retry_{ticker}"):
            fetch_stock_bundle.clear()
            fetch_naver_kr_bundle.clear()
            get_cached_naver_world_fallback.clear()
            get_cached_naver_kr_full_fallback.clear()
            get_cached_sec_edgar_financials.clear()
            st.rerun()
    else:
        metrics, trend_df, raw_audit = analyze_financials(bundle_for_analysis, naver_bundle=naver_bundle)
        all_results = evaluate_all_experts(metrics, use_ttm=use_ttm)
        moat = evaluate_monopoly_power(metrics)

        filtered = [
            r for r in all_results
            if (country_filter == "전체" or r["country"] == country_filter)
            and (role_filter == "전체" or r["role"] == role_filter)
        ]

        # 공식 표시명: 한국 종목은 반드시 한글명 우선 (예: SK하이닉스 (000660.KS))
        naver_name = naver_bundle.get("kr_name") if naver_bundle else None
        eng_name = info.get("longName") or info.get("shortName") or ticker
        display_name = resolved_kr_name or naver_name or eng_name
        company_label = f"{display_name} ({ticker})"

        sector = info.get("sector") or "업종 정보 없음"
        industry = info.get("industry") or ""
        price = metrics["price"]
        ccy = metrics["currency"]
        avg_score = sum(r["score"] for r in filtered) / len(filtered) if filtered else 0

        # 증권사별 개별 목표주가 데이터 준비
        kr_brokers_df = (
            build_kr_broker_targets_table(naver_bundle["broker_targets_df"], price, ccy)
            if (naver_bundle and not naver_bundle["broker_targets_df"].empty)
            else pd.DataFrame()
        )
        global_brokers_df = extract_global_broker_targets(bundle["upgrades_downgrades"], price, ccy)
        active_brokers_df = kr_brokers_df if (kr_code6 and not kr_brokers_df.empty) else global_brokers_df

        # 평균 목표가: 한국 종목은 네이버 컨센서스(또는 수집 증권사 평균) 우선, 글로벌은 Yahoo 컨센서스 우선
        target_mean = None
        target_source = ""
        if kr_code6 and naver_bundle and naver_bundle.get("consensus_mean_target"):
            target_mean = float(naver_bundle["consensus_mean_target"])
            target_source = "국내 증권사 평균 목표가"
        elif info.get("targetMeanPrice"):
            target_mean = float(info["targetMeanPrice"])
            target_source = "월가 평균 목표주가"
        elif not active_brokers_df.empty and active_brokers_df["목표주가_숫자"].notna().any():
            target_mean = float(active_brokers_df["목표주가_숫자"].dropna().mean())
            target_source = "증권사 평균 목표주가"

        # 상단 종목 헤더 + 즉시 최신화 버튼
        hdr_l, hdr_r = st.columns([4.5, 1.0])
        with hdr_l:
            st.subheader(f"{company_label}  |  {sector}" + (f" · {industry}" if industry else ""))
        with hdr_r:
            if st.button("🔄 지금 최신화", width="stretch", help="캐시를 비우고 최신 주가·실적·증권사 목표주가를 지금 즉시 다시 불러옵니다."):
                fetch_stock_bundle.clear()
                fetch_naver_kr_bundle.clear()
                get_cached_naver_world_fallback.clear()
                get_cached_naver_kr_full_fallback.clear()
                get_cached_sec_edgar_financials.clear()
                fetch_peer_snapshot.clear()
                get_cached_peer_market_share.clear()
                st.rerun()

        fetched_at = bundle.get("fetched_at", "-")
        src_txt = " · ".join(dict.fromkeys(data_sources)) if data_sources else "무료 금융 API"
        st.caption(
            f"🕒 최신화: {fetched_at}  |  🔗 연동 출처: {src_txt}  |  "
            f"📅 연간 결산: {metrics['annual_range']}  |  "
            f"최신 TTM: {metrics['ttm_range']}  |  "
            f"재무상태표: {metrics['bs_date']} ({metrics['fin_currency']})"
        )

        if not metrics["same_ccy"]:
            st.info(
                f"거래 통화({metrics['currency']})와 재무제표 통화({metrics['fin_currency']})가 다른 ADR 종목입니다. "
                "시총 대비 절대금액 비율 지표는 통화 왜곡 방지를 위해 자동 제외하고 비율 지표 위주로 환산했습니다."
            )

        # 핵심 요약 KPI 5개 (PC 5열 / 태블릿 3열 / 모바일 2열 자동 반응형 카드)
        show_roic = metrics["ttm_roic"] if use_ttm else metrics["avg_roic"]
        roic_delta = f"영업이익률 {format_pct(metrics['ttm_opm'] if use_ttm else metrics['avg_opm'])}"
        rev_delta = f"CAGR {format_pct(metrics['rev_cagr'])}"
        if target_mean and price:
            upside = (target_mean - price) / price * 100.0
            kpi5 = (target_source or "평균 목표주가", format_price_val(target_mean, ccy), f"{upside:+.1f}%", "normal")
        else:
            kpi5 = ("시가총액", format_big_money(metrics["mcap"], ccy), None, "off")

        if hasattr(st, "grid"):
            with st.grid(5, min_column_width=155, gap="small"):
                st.metric("현재가", format_price_val(price, ccy), border=True, height="stretch")
                st.metric(f"선택 그룹 평균 ({len(filtered)}명)", f"{avg_score:.1f}점 / 100", border=True, height="stretch")
                st.metric(f"ROIC ({'TTM' if use_ttm else '다년평균'})", format_pct(show_roic), roic_delta, delta_color="off", border=True, height="stretch")
                st.metric("매출 성장률 (YoY)", format_pct(metrics["rev_yoy"], signed=True), rev_delta, delta_color="off", border=True, height="stretch")
                st.metric(kpi5[0], kpi5[1], kpi5[2], delta_color=kpi5[3], border=True, height="stretch")
        else:
            h1, h2, h3, h4, h5 = st.columns(5)
            h1.metric("현재가", format_price_val(price, ccy))
            h2.metric(f"선택 그룹 평균 ({len(filtered)}명)", f"{avg_score:.1f}점 / 100")
            h3.metric(f"ROIC ({'TTM' if use_ttm else '다년평균'})", format_pct(show_roic), roic_delta, delta_color="off")
            h4.metric("매출 성장률 (YoY)", format_pct(metrics["rev_yoy"], signed=True), rev_delta, delta_color="off")
            h5.metric(kpi5[0], kpi5[1], kpi5[2], delta_color=kpi5[3])

        st.divider()

        tab_scores, tab_trend, tab_company = st.tabs([
            "🏆 24인 대가 점수",
            "📈 3년 전망 · 재무",
            "🏢 점유율 · 목표가",
        ])

        # ═════════════════════════════════════════════════════════════════════
        # [탭 1] 24인 대가·애널리스트 점수 카드 + 리스크 방지 상세 근거 팝업
        # ═════════════════════════════════════════════════════════════════════
        with tab_scores:
            if not filtered:
                st.warning("선택한 국가·그룹 필터에 해당하는 전문가가 없습니다.")
            else:
                ctrl_l, ctrl_r = st.columns([1.8, 3.2], vertical_alignment="center")
                with ctrl_l:
                    sort_mode = st.selectbox(
                        "정렬 방식",
                        ["그룹별 보기 (기본)", "종합 점수 높은 순", "🛡️ 리스크 방어 점수 높은 순"],
                        label_visibility="collapsed",
                    )
                with ctrl_r:
                    st.caption(
                        "💡 총 **24인**(TOP10 대가 · 연10%+ 애널리스트 7 · 하락장10%+ 5 · 오건영·윤지호)의 "
                        "투자 기준과 **🛡️ 리스크 방지** 분석을 카드에서 눌러 상세 확인하세요."
                    )

                def _render_single_card(res: dict, key_prefix: str) -> bool:
                    st.markdown(f"#### {res['flag']} {res['name']}")
                    st.caption(f"{res.get('affiliation', res['role'])} | {res['style']}")
                    risk_txt = f"🛡️ 리스크 방어 {res['risk_score']}점" if res.get("risk_score") is not None else "🛡️ 리스크 산출불가"
                    st.metric(
                        label=f"종합 점수 (반영률 {res['coverage']}%)",
                        value=f"{res['score']}점 / 100점",
                        delta=risk_txt,
                        delta_color="off",
                    )
                    st.progress(min(max(res["score"] / 100.0, 0.0), 1.0))
                    st.caption(res["summary_badges"])
                    return st.button(
                        "🔍 상세 근거 & 리스크 분석",
                        key=f"btn_{key_prefix}_{ticker}_{eval_mode}_{res['name']}",
                        width="stretch",
                    )

                def _render_cards_grid(items: list[dict], key_prefix: str) -> dict | None:
                    picked = None
                    if hasattr(st, "grid"):
                        grid = st.grid(3, min_column_width=270, gap="small")
                        for res in items:
                            with grid.cell():
                                with st.container(border=True, height="stretch"):
                                    if _render_single_card(res, key_prefix):
                                        picked = res
                    else:
                        for i in range(0, len(items), 3):
                            cols = st.columns(3)
                            for col, res in zip(cols, items[i : i + 3]):
                                with col:
                                    with st.container(border=True):
                                        if _render_single_card(res, key_prefix):
                                            picked = res
                    return picked

                clicked_expert = None
                if sort_mode == "그룹별 보기 (기본)":
                    for grp_idx, grp_name in enumerate(EXPERT_GROUPS):
                        grp_items = [r for r in filtered if r["role"] == grp_name]
                        if not grp_items:
                            continue
                        grp_avg = sum(r["score"] for r in grp_items) / len(grp_items)
                        grp_risks = [r["risk_score"] for r in grp_items if r.get("risk_score") is not None]
                        grp_risk_str = f" · 🛡️ 리스크 방어 평균 {sum(grp_risks)/len(grp_risks):.1f}점" if grp_risks else ""
                        st.markdown(f"### {grp_name} ({len(grp_items)}명 · 평균 {grp_avg:.1f}점{grp_risk_str})")
                        st.caption(GROUP_DESCRIPTIONS.get(grp_name, ""))
                        sel = _render_cards_grid(grp_items, f"g{grp_idx}")
                        if sel is not None:
                            clicked_expert = sel
                elif sort_mode == "종합 점수 높은 순":
                    display_list = sorted(filtered, key=lambda x: (x["score"], x.get("risk_score") or -1), reverse=True)
                    clicked_expert = _render_cards_grid(display_list, "score")
                else:
                    display_list = sorted(filtered, key=lambda x: (x.get("risk_score") if x.get("risk_score") is not None else -1, x["score"]), reverse=True)
                    clicked_expert = _render_cards_grid(display_list, "risk")

                if clicked_expert is not None:
                    if open_expert_dialog is not None:
                        open_expert_dialog(clicked_expert, company_label)
                    else:
                        st.divider()
                        st.subheader(f"🔍 {clicked_expert['flag']} {clicked_expert['name']} 상세 분석")
                        render_expert_detail_body(clicked_expert, company_label)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 2] 향후 3년 전망 · 재무 추세 차트 & 원본 데이터 검증
        # ═════════════════════════════════════════════════════════════════════
        with tab_trend:
            # ── 2-1. 향후 3년 매출액 · 영업이익 전망 & 추세 판정 ───────────────
            naver_fin_df = naver_bundle["naver_finance_df"] if naver_bundle else pd.DataFrame()
            forecast = build_3y_forecast(
                metrics=metrics,
                trend_df=trend_df,
                rev_est_df=bundle.get("revenue_estimate"),
                earn_est_df=bundle.get("earnings_estimate"),
                naver_finance_df=naver_fin_df,
            )

            st.markdown("### 🔮 향후 3년 매출액 · 영업이익 전망 & 추세 분석")
            if forecast.get("ok"):
                fc_df = forecast["df"]
                fc_ccy = forecast["fin_currency"]
                st.caption(f"산출 근거: {forecast['source_summary']} (통화: {fc_ccy})")

                ft_l, ft_r = st.columns(2)
                with ft_l:
                    with st.container(border=True):
                        st.markdown("#### 📊 향후 3년 매출액 추세")
                        st.markdown(f"### {forecast['rev_trend']['label']}")
                        st.caption(forecast["rev_trend"]["desc"])
                with ft_r:
                    with st.container(border=True):
                        st.markdown("#### 💰 향후 3년 영업이익 추세")
                        st.markdown(f"### {forecast['op_trend']['label']}")
                        st.caption(forecast["op_trend"]["desc"])

                c_fc = make_grouped_bar_chart(
                    fc_df,
                    ["매출액", "영업이익"],
                    ["#2563EB", "#10B981"],
                    fc_ccy,
                    "최근 실적 → 향후 3년 매출액 & 영업이익 전망 추이",
                )
                if c_fc is not None:
                    st.altair_chart(c_fc, width="stretch")

                fc_rows = []
                for _, r in fc_df.iterrows():
                    fc_rows.append({
                        "기간": r["기간"],
                        "구분": r["구분"],
                        "매출액": format_big_money(r["매출액"], fc_ccy),
                        "매출 증감(YoY)": r["매출YoY"],
                        "영업이익": format_big_money(r["영업이익"], fc_ccy),
                        "영업이익 증감(YoY)": r["영업이익YoY"],
                        "예상 영업이익률": format_pct(r["예상영업이익률(%)"]),
                    })
                st.dataframe(pd.DataFrame(fc_rows), width="stretch", hide_index=True)
            else:
                st.info("이 종목은 무료 금융 API에서 향후 실적 컨센서스 및 추세 전망을 산출할 데이터가 부족합니다.")

            st.divider()

            if trend_df.empty:
                st.warning("이 종목은 무료 Yahoo Finance API에서 재무제표 시계열 데이터를 제공하지 않습니다.")
            else:
                fin_ccy = metrics["fin_currency"]

                r1_l, r1_r = st.columns(2)
                with r1_l:
                    c_rev_op = make_grouped_bar_chart(
                        trend_df, ["매출액", "영업이익"], ["#2563EB", "#10B981"], fin_ccy, "매출액 vs 영업이익 추이"
                    )
                    if c_rev_op is not None:
                        st.altair_chart(c_rev_op, width="stretch")
                with r1_r:
                    c_ni_fcf = make_grouped_bar_chart(
                        trend_df, ["순이익", "FCF"], ["#6366F1", "#F59E0B"], fin_ccy, "순이익 vs 잉여현금흐름(FCF) 추이"
                    )
                    if c_ni_fcf is not None:
                        st.altair_chart(c_ni_fcf, width="stretch")

                r2_l, r2_r = st.columns(2)
                with r2_l:
                    c_margin = make_line_ratio_chart(
                        trend_df,
                        ["매출총이익률(%)", "영업이익률(%)", "순이익률(%)"],
                        ["#0EA5E9", "#10B981", "#8B5CF6"],
                        "수익성 마진 추이 (%)",
                    )
                    if c_margin is not None:
                        st.altair_chart(c_margin, width="stretch")
                with r2_r:
                    c_cap = make_line_ratio_chart(
                        trend_df,
                        ["ROE(%)", "ROIC(%)"],
                        ["#F97316", "#EC4899"],
                        "자본효율성 추이 — ROE vs ROIC (%)",
                    )
                    if c_cap is not None:
                        st.altair_chart(c_cap, width="stretch")

                c_yoy = make_growth_bar_chart(trend_df, "매출YoY(%)", "매출 성장률 (전년 대비 YoY, %)")
                if c_yoy is not None:
                    st.altair_chart(c_yoy, width="stretch")

                st.divider()

                st.markdown(f"#### 📋 연도별 + TTM 핵심 재무 요약표 (통화: {fin_ccy})")
                display_rows = []
                for _, row in trend_df.iterrows():
                    display_rows.append({
                        "기간": row["기간"],
                        "매출액": format_big_money(row["매출액"], fin_ccy),
                        "매출 성장(YoY)": row.get("매출YoY표기", "-"),
                        "영업이익": format_big_money(row["영업이익"], fin_ccy),
                        "영업이익 성장(YoY)": row.get("영업이익YoY표기", "-"),
                        "영업이익률": format_pct(row["영업이익률(%)"]),
                        "순이익": format_big_money(row["순이익"], fin_ccy),
                        "잉여현금흐름(FCF)": format_big_money(row["FCF"], fin_ccy),
                        "ROE": format_pct(row["ROE(%)"]),
                        "ROIC": format_pct(row["ROIC(%)"]),
                    })
                st.dataframe(pd.DataFrame(display_rows), width="stretch", hide_index=True)

            # 한국 종목인 경우 네이버 금융 공식 최신 연간 실적 & 향후 컨센서스 추가 표시
            if naver_bundle and not naver_bundle["naver_finance_df"].empty:
                st.markdown("#### 🇰🇷 네이버 금융 공식 연간 실적 & 증권사 컨센서스 예상치 (단위: 억원, %, 배)")
                st.dataframe(naver_bundle["naver_finance_df"], width="stretch", hide_index=True)

            with st.expander("🔎 원본 데이터 및 계산식 검증 (네이버금융·토스·Yahoo 대조용)"):
                st.markdown(
                    "- **미국식 부채비율(Debt/Equity)**은 `유이자 차입금 / 자본총계`이며, **한국 네이버금융식 부채비율**은 `총부채 / 자본총계`입니다.\n"
                    "- **ROIC**는 재무제표 원본의 `NOPAT(영업이익 × (1 - 실효세율)) / 투하자본(Invested Capital)`으로 직접 산출했습니다.\n"
                    "- **배당수익률**은 Yahoo 요약 필드의 100배 단위 오류를 피하기 위해 최근 12개월 실제 지급 배당금 합계로 계산했습니다."
                )
                audit_df = pd.DataFrame([{"검증 항목": k, "산출 수치": v} for k, v in raw_audit.items()])
                st.dataframe(audit_df, width="stretch", hide_index=True)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 3] 기업 정보 · 독점력(해자) · 증권사별 목표주가 · 추가 인사이트
        # ═════════════════════════════════════════════════════════════════════
        with tab_company:
            # ── 3-1. 기업명 · 기본 프로필 · 뭐하는 회사인지 ──────────────────
            st.markdown(f"### 🏢 {display_name} ({ticker})")
            tags = build_company_tags(info, metrics, moat)
            if tags:
                st.markdown(" &nbsp; ".join(f"`{t}`" for t in tags))

            prof_l, prof_r = st.columns([1.15, 1.85])
            with prof_l:
                with st.container(border=True):
                    st.markdown("#### 📌 기업 기본 정보")
                    country_str = info.get("country") or "-"
                    city_str = info.get("city") or ""
                    hq = f"{country_str} {city_str}".strip()
                    emp = info.get("fullTimeEmployees")
                    emp_str = f"{emp:,}명" if emp else "-"
                    website = info.get("website") or ""
                    exchange = info.get("exchange") or "-"

                    ceo_name = "-"
                    officers = info.get("companyOfficers") or []
                    if isinstance(officers, list) and officers:
                        for off in officers:
                            title_str = str(off.get("title", "")).lower()
                            if "ceo" in title_str or "chief executive" in title_str:
                                ceo_name = off.get("name", "-")
                                break
                        if ceo_name == "-":
                            ceo_name = officers[0].get("name", "-")

                    st.markdown(
                        f"- **기업명:** {display_name}\n"
                        f"- **영문 공식명:** {eng_name}\n"
                        f"- **섹터 / 산업:** {sector} / {industry or '-'}\n"
                        f"- **상장 거래소:** {exchange}\n"
                        f"- **본사 위치:** {hq}\n"
                        f"- **대표이사(CEO):** {ceo_name}\n"
                        f"- **임직원 수:** {emp_str}\n"
                        f"- **시가총액:** {format_big_money(metrics['mcap'], ccy)}"
                    )
                    if website:
                        st.link_button("🌐 공식 홈페이지 바로가기", website, width="stretch")

            with prof_r:
                with st.container(border=True):
                    st.markdown("#### 📖 뭐하는 회사인가요? (비즈니스 모델)")
                    kr_official_summary = info.get("koreanSummary") or ""
                    raw_summary = info.get("longBusinessSummary") or ""
                    if kr_official_summary:
                        st.write(kr_official_summary)
                        if raw_summary and raw_summary.strip() != kr_official_summary.strip():
                            with st.expander("Yahoo 영문 원문 보기"):
                                st.caption(raw_summary)
                    elif raw_summary:
                        ko_summary, is_translated = translate_to_korean(raw_summary)
                        st.write(ko_summary)
                        if is_translated:
                            with st.expander("영어 원문 보기"):
                                st.caption(raw_summary)
                    else:
                        st.info("이 종목의 상세 사업 설명이 무료 데이터에 등록되어 있지 않습니다.")

            st.divider()

            # ── 3-2. 독점력 · 전세계 시장점유율 & 경쟁사 점유율 격차 분석 ────
            st.markdown("### 👑 독점력 · 전세계 시장점유율 & 경쟁사 격차 분석")

            # (A) 주력 사업 글로벌 시장점유율 (주요 글로벌·국내 종목 품목별 참고 DB)
            curated_ms = CURATED_MARKET_SHARES.get(ticker.upper())
            if curated_ms:
                gap_curated = curated_ms["share_pct"] - curated_ms["rival_share_pct"]
                with st.container(border=True):
                    st.markdown(f"#### 🌍 주력 사업 글로벌 시장점유율 — `{curated_ms['segment']}`")
                    ms1, ms2, ms3 = st.columns(3)
                    ms1.metric(
                        "글로벌 시장점유율 (추정)",
                        f"{curated_ms['share_pct']:.1f}%",
                        curated_ms["rank"],
                        delta_color="off",
                    )
                    ms2.metric(
                        f"핵심 경쟁사 ({curated_ms['rival_name']})",
                        f"{curated_ms['rival_share_pct']:.1f}%",
                    )
                    ms3.metric(
                        "경쟁사 대비 점유율 차이",
                        f"{gap_curated:+.1f}%p",
                        "우위(선도)" if gap_curated > 0 else ("동률 경쟁" if gap_curated == 0 else "열위(추격)"),
                        delta_color="normal" if gap_curated != 0 else "off",
                    )
                    st.caption(f"※ {curated_ms['note']}")

            # (B) 글로벌 주요 상장 경쟁사 대비 실시간 매출 점유율(%) & 격차(%p)
            auto_peers = get_default_peers(ticker, industry=industry)
            target_rev_for_share = metrics.get("ttm_rev") or info.get("totalRevenue")
            share_res = {"ok": False}
            if auto_peers and target_rev_for_share:
                share_res = get_cached_peer_market_share(
                    target_ticker=ticker,
                    target_name=display_name,
                    target_rev=float(target_rev_for_share),
                    target_fin_ccy=metrics.get("fin_currency") or ccy or "USD",
                    target_opm=metrics.get("ttm_opm"),
                    target_gm=metrics.get("ttm_gm"),
                    target_mcap=metrics.get("mcap"),
                    target_trade_ccy=ccy or "USD",
                    peer_queries_tuple=tuple(auto_peers),
                )

            if share_res.get("ok"):
                with st.container(border=True):
                    st.markdown(f"#### ⚔️ 글로벌 핵심 상장 경쟁사 대비 실시간 매출 점유율 ({share_res['peer_count']}개사 USD 환산 기준)")
                    ps1, ps2, ps3 = st.columns(3)
                    ps1.metric("글로벌 경쟁군 매출 점유율", f"{share_res['target_share']:.1f}%")
                    ps2.metric("경쟁군 내 매출 순위", f"{share_res['target_rank']}위 / {share_res['peer_count']}개사")
                    gap_peer = share_res["gap_vs_top_rival"]
                    ps3.metric(
                        f"최대 경쟁사({share_res['top_rival_name']}) 대비 격차",
                        f"{gap_peer:+.1f}%p",
                        f"경쟁사 점유율 {share_res['top_rival_share']:.1f}%",
                        delta_color="normal" if gap_peer != 0 else "off",
                    )
                    c_share = make_market_share_bar_chart(share_res["df"])
                    if c_share is not None:
                        st.altair_chart(c_share, width="stretch")
                    show_share_cols = ["순위", "티커", "기업명", "경쟁군 점유율", "대상 대비 격차", "연매출(USD)", "영업이익률", "매출총이익률"]
                    st.dataframe(share_res["df"][show_share_cols], width="stretch", hide_index=True)

            # (C) 4대 정량 경제적 해자(Moat) 지수
            st.caption(
                "※ 위 시장점유율과 함께, 독점 기업일수록 높게 나타나는 **4대 정량 해자 지표(가격결정력·수익독점력·ROIC·현금지배력)**를 종합 산출합니다."
            )

            moat_l, moat_r = st.columns([1, 2])
            with moat_l:
                with st.container(border=True):
                    st.metric("추정 독점력(해자) 지수", f"{moat['score']}점 / 100점")
                    st.progress(min(max(moat["score"] / 100.0, 0.0), 1.0))
                    st.markdown(f"**{moat['grade']}**")
                    st.caption(moat["summary"])

            with moat_r:
                m_cols = st.columns(2)
                for idx, item in enumerate(moat["items"]):
                    with m_cols[idx % 2]:
                        with st.container(border=True):
                            st.markdown(f"**{item['항목']}** — `{item['수치']}`")
                            st.progress(min(max(item["달성도"] / 100.0, 0.0), 1.0))
                            st.caption(f"점수 {item['점수']} · {item['해석']}")

            with st.expander("🔧 원하는 경쟁사를 직접 입력해 점유율·체급 다시 비교하기"):
                default_peer_str = ", ".join(auto_peers) if auto_peers else DEFAULT_PEERS.get(ticker, "")
                peer_input = st.text_input(
                    "비교할 경쟁사 종목명 또는 티커를 쉼표(,)로 입력하세요",
                    value=default_peer_str,
                    placeholder="예: PM, BTI, IMBBY 또는 삼성전자, SK하이닉스, MU",
                    key=f"peers_{ticker}",
                )
                if st.button("직접 입력 경쟁사로 점유율 비교 실행", key=f"run_peers_{ticker}"):
                    custom_peers = [p.strip() for p in peer_input.split(",") if p.strip()]
                    with st.spinner("입력한 경쟁사들과 USD 환산 매출 점유율을 계산하는 중..."):
                        custom_share = get_cached_peer_market_share(
                            target_ticker=ticker,
                            target_name=display_name,
                            target_rev=float(target_rev_for_share) if target_rev_for_share else None,
                            target_fin_ccy=metrics.get("fin_currency") or ccy or "USD",
                            target_opm=metrics.get("ttm_opm"),
                            target_gm=metrics.get("ttm_gm"),
                            target_mcap=metrics.get("mcap"),
                            target_trade_ccy=ccy or "USD",
                            peer_queries_tuple=tuple(custom_peers),
                        )
                    if custom_share.get("ok"):
                        c_custom = make_market_share_bar_chart(custom_share["df"])
                        if c_custom is not None:
                            st.altair_chart(c_custom, width="stretch")
                        show_share_cols = ["순위", "티커", "기업명", "경쟁군 점유율", "대상 대비 격차", "연매출(USD)", "영업이익률", "매출총이익률"]
                        st.dataframe(custom_share["df"][show_share_cols], width="stretch", hide_index=True)
                    else:
                        peer_list = [ticker] + custom_peers
                        peer_df = fetch_peer_snapshot(peer_list)
                        if peer_df.empty:
                            st.warning("경쟁사 데이터를 불러오지 못했습니다. 종목명 또는 티커를 확인해 주세요.")
                        else:
                            show_cols = [c for c in peer_df.columns if c != "시가총액_원본"]
                            st.dataframe(peer_df[show_cols], width="stretch", hide_index=True)

            st.divider()

            # ── 3-3. 증권사별 개별 목표주가 (최대 20~30개 증권사) & 애널리스트 평가 ──
            st.markdown("### 🎯 증권사별 목표주가 & 최근 애널리스트 평가")

            # 목표주가 요약 지표 계산 (수집된 개별 증권사 목록 + 컨센서스 결합)
            valid_tps = (
                active_brokers_df["목표주가_숫자"].dropna()
                if (not active_brokers_df.empty and "목표주가_숫자" in active_brokers_df.columns)
                else pd.Series(dtype=float)
            )
            low_t = float(valid_tps.min()) if not valid_tps.empty else info.get("targetLowPrice")
            high_t = float(valid_tps.max()) if not valid_tps.empty else info.get("targetHighPrice")
            mean_t = target_mean if target_mean else (float(valid_tps.mean()) if not valid_tps.empty else None)

            rec_key = (info.get("recommendationKey") or "").upper()
            kr_cns_op = naver_bundle.get("consensus_opinion") if naver_bundle else None
            num_brokers_found = len(valid_tps)

            broker_cnt_str = f"{num_brokers_found}개사" if num_brokers_found else f"{info.get('numberOfAnalystOpinions') or 0}명"
            mean_delta = f"{(mean_t - price)/price*100:+.1f}%" if (mean_t and price) else None
            high_delta = f"{(high_t - price)/price*100:+.1f}%" if (high_t and price) else None
            if kr_code6 and kr_cns_op:
                op_metric = ("국내 컨센서스 평점", f"{kr_cns_op:.2f} / 5.0", "4.0 이상 = 매수 우위")
            else:
                rec_mean = info.get("recommendationMean")
                op_metric = ("컨센서스 의견", rec_key if rec_key else "없음", f"평점 {rec_mean:.2f}/5 (1=강력매수)" if rec_mean else None)

            if hasattr(st, "grid"):
                with st.grid(5, min_column_width=155, gap="small"):
                    st.metric(op_metric[0], op_metric[1], op_metric[2], delta_color="off", border=True, height="stretch")
                    st.metric("조회된 증권사 수", broker_cnt_str, border=True, height="stretch")
                    st.metric("최저 목표가", format_price_val(low_t, ccy), border=True, height="stretch")
                    st.metric("평균 목표가", format_price_val(mean_t, ccy), mean_delta, border=True, height="stretch")
                    st.metric("최고 목표가", format_price_val(high_t, ccy), high_delta, border=True, height="stretch")
            else:
                a1, a2, a3, a4, a5 = st.columns(5)
                a1.metric(op_metric[0], op_metric[1], op_metric[2], delta_color="off")
                a2.metric("조회된 증권사 수", broker_cnt_str)
                a3.metric("최저 목표가", format_price_val(low_t, ccy))
                a4.metric("평균 목표가", format_price_val(mean_t, ccy), mean_delta)
                a5.metric("최고 목표가", format_price_val(high_t, ccy), high_delta)

            if not active_brokers_df.empty:
                st.markdown(
                    f"#### 🏦 증권사별 최신 목표주가 ({'국내 증권사 네이버 리서치 실시간 연동' if (kr_code6 and not kr_brokers_df.empty) else '글로벌 월가 IB 최신 목표가'})"
                )
                c_brokers = make_broker_targets_bar_chart(active_brokers_df, price, ccy)
                if c_brokers is not None:
                    st.altair_chart(c_brokers, width="stretch")

                if kr_code6 and not kr_brokers_df.empty:
                    show_broker_cols = ["날짜", "증권사", "목표주가", "상승여력", "투자의견", "리포트 제목", "링크"]
                    st.dataframe(
                        kr_brokers_df[show_broker_cols],
                        width="stretch",
                        hide_index=True,
                        column_config={"링크": st.column_config.LinkColumn("원문", display_text="리포트 보기")},
                    )
                else:
                    show_broker_cols = ["날짜", "증권사", "목표주가", "이전 목표가", "조정", "상승여력", "투자의견"]
                    st.dataframe(global_brokers_df[show_broker_cols], width="stretch", hide_index=True)
            else:
                st.info("이 종목은 최근 개별 증권사 목표주가 리포트가 무료 데이터에 등록되어 있지 않습니다.")

            # 월별 투자의견 분포 & 글로벌 IB 의견 변경 이력
            rec_df = parse_analyst_recommendations(bundle["rec_summary"])
            ud_df = parse_upgrades_downgrades(bundle["upgrades_downgrades"], ccy)
            if not rec_df.empty or not ud_df.empty:
                an_l, an_r = st.columns([1, 1.3])
                with an_l:
                    c_rec = make_analyst_rating_chart(rec_df)
                    if c_rec is not None:
                        st.altair_chart(c_rec, width="stretch")
                with an_r:
                    if not ud_df.empty:
                        st.markdown("#### 📋 최근 글로벌 IB 투자의견·목표가 변경 이력")
                        st.dataframe(ud_df, width="stretch", hide_index=True)

            st.divider()

            # ── 3-4. 추가 투자 핵심 인사이트 (주가 추세 · 어닝 서프라이즈 · 리스크/수급 · 뉴스)
            st.markdown("### 🧭 추가 투자 핵심 인사이트")

            ins_l, ins_r = st.columns([1.4, 1])
            with ins_l:
                c_price = make_price_ma_chart(bundle["hist_1y"], ccy)
                if c_price is not None:
                    st.altair_chart(c_price, width="stretch")
                else:
                    st.info("최근 1년 주가 차트 데이터가 없습니다.")

            with ins_r:
                with st.container(border=True):
                    st.markdown("#### 🛡️ 리스크 · 수급 · 52주 위치")
                    low52, high52 = metrics["low_52w"], metrics["high_52w"]
                    if low52 and high52 and price and high52 > low52:
                        pos_52 = min(max((price - low52) / (high52 - low52), 0.0), 1.0)
                        st.markdown(f"**52주 가격 범위 내 위치:** `{pos_52*100:.0f}%`")
                        st.progress(pos_52)
                        st.caption(f"52주 최저 {format_price_val(low52, ccy)}  ◀── 현재 {format_price_val(price, ccy)} ──▶  52주 최고 {format_price_val(high52, ccy)}")

                    beta = info.get("beta")
                    inst_hold = info.get("heldPercentInstitutions")
                    ins_hold = info.get("heldPercentInsiders")
                    short_pct = info.get("shortPercentOfFloat")

                    next_earn = "-"
                    cal = bundle["calendar"]
                    if isinstance(cal, dict) and cal.get("Earnings Date"):
                        ed_val = cal["Earnings Date"]
                        next_earn = str(ed_val[0])[:10] if isinstance(ed_val, list) and ed_val else str(ed_val)[:10]

                    st.markdown(f"- **시장 민감도(Beta):** `{beta:.2f}`" if beta is not None else "- **시장 민감도(Beta):** `-`")
                    st.markdown(f"- **기관 투자자 지분율:** `{inst_hold*100:.1f}%`" if inst_hold is not None else "- **기관 투자자 지분율:** `-`")
                    st.markdown(f"- **내부자(대주주·임원) 지분율:** `{ins_hold*100:.1f}%`" if ins_hold is not None else "- **내부자(대주주·임원) 지분율:** `-`")
                    st.markdown(f"- **유동주식 대비 공매도 비율:** `{short_pct*100:.2f}%`" if short_pct is not None else "- **공매도 비율:** `-`")
                    st.markdown(f"- **다음 실적 발표 예정일:** `{next_earn}`")

            bot_l, bot_r = st.columns(2)
            with bot_l:
                st.markdown("#### 💥 최근 분기 실적 서프라이즈 (예상 vs 실제 EPS)")
                eh_df = parse_earnings_surprise(bundle["earnings_history"], bundle["earnings_dates"])
                if not eh_df.empty:
                    eh_show = eh_df.copy()
                    eh_show["판정"] = eh_show["서프라이즈(%)"].apply(
                        lambda x: "🟢 비트(상회)" if (pd.notna(x) and x > 0) else ("🔴 미스(하회)" if pd.notna(x) else "-")
                    )
                    eh_show["서프라이즈(%)"] = eh_show["서프라이즈(%)"].apply(lambda x: f"{x:+.1f}%" if pd.notna(x) else "-")
                    st.dataframe(eh_show, width="stretch", hide_index=True)
                else:
                    st.info("무료 API에서 이 종목의 분기 EPS 서프라이즈 이력을 제공하지 않습니다.")

            with bot_r:
                st.markdown("#### 📰 최근 주요 뉴스 (자동 한글 번역)")
                news_items = parse_news_items(bundle["news"])
                if news_items:
                    for n in news_items[:5]:
                        ko_title, _ = translate_to_korean(n["title"])
                        meta = " · ".join(x for x in [n["publisher"], n["date"]] if x)
                        if n["link"]:
                            st.markdown(f"- **[{ko_title}]({n['link']})**  \n  <span style='color:gray; font-size:0.85em;'>{meta}</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"- **{ko_title}** ({meta})")
                else:
                    st.info("최근 연동된 뉴스가 없습니다.")
