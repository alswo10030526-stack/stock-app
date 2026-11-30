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

st.set_page_config(
    page_title="글로벌 투자 대가 & 애널리스트 종목 분석기 v4",
    page_icon="📊",
    layout="wide",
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


@st.cache_data(ttl=86400, show_spinner=False)
def _search_naver_stock_code_cached(query: str) -> tuple[str, str]:
    qs = urllib.parse.urlencode({"query": query, "target": "stock"})
    url = f"https://m.stock.naver.com/front-api/search/autoComplete?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Referer": "https://m.stock.naver.com/",
        },
    )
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
    """사전에 없는 국내 종목명 입력 시 네이버 자동완성 무료 API로 자동 검색 (실패 결과는 캐시하지 않음)"""
    try:
        return _search_naver_stock_code_cached(query)
    except Exception:
        return None, None


def resolve_user_query(raw_query: str) -> tuple[str, str | None]:
    """사용자가 입력한 종목명('SK하이닉스', '현대차', '기아') 또는 티커를 (정규 티커, 한글 표시명)으로 변환"""
    q = (raw_query or "").strip()
    if not q:
        return "", None

    norm = q.replace(" ", "").upper()

    # 1) 내장 사전(한국 시총 50위+ 및 글로벌 주요 한글명) 최우선 매칭
    if norm in NAME_TO_TICKER:
        return NAME_TO_TICKER[norm]

    # 2) 이미 정규 티커가 들어온 경우 (예: 000660.KS, NVDA)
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

    # 4) 한글이 포함되어 있으면 네이버 무료 자동완성으로 보조 검색
    if any("가" <= ch <= "힣" for ch in q):
        tkr, nm = search_naver_stock_code(q)
        if tkr:
            return tkr, nm

    # 5) 그 외 일반 글로벌 티커 그대로 반환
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
            "calendar": {},
            "news": [],
        }


fetch_stock_bundle.clear = _fetch_stock_bundle_cached.clear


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
    dte_liab = (latest_liab / latest_eq * 100.0) if (latest_liab is not None and latest_eq and latest_eq > 0) else None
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
# 8. 구간별 차등 채점 헬퍼 & 13인 전문가 채점 엔진
# ─────────────────────────────────────────────────────────────────────────────
def tiered_check(
    details: list,
    metric: str,
    val,
    fmt: str,
    criterion: str,
    weight: int,
    strong: float,
    mid: float,
    low: float,
    higher_is_better: bool,
    msgs: tuple[str, str, str, str],
    sub_note: str = "",
    require_positive: bool = False,
) -> tuple[float, int]:
    if val is None or pd.isna(val) or (require_positive and float(val) <= 0):
        details.append({
            "지표": metric,
            "기업 수치": "산출 불가",
            "기준": criterion,
            "등급": "⚪ 제외",
            "점수": f"- / {weight}",
            "보조 정보": sub_note or "항목 누락·적자 또는 통화 불일치",
            "판정 근거": "신뢰할 수 있는 원본 수치가 없어 전체 배점에서 자동 제외했습니다.",
        })
        return 0.0, 0

    v = float(val)
    if higher_is_better:
        if v >= strong:
            ratio, badge, msg = 1.0, "🟢 우수", msgs[0]
        elif v >= mid:
            ratio, badge, msg = 0.6, "🟡 양호", msgs[1]
        elif v >= low:
            ratio, badge, msg = 0.25, "🟠 보통", msgs[2]
        else:
            ratio, badge, msg = 0.0, "🔴 미달", msgs[3]
    else:
        if v <= strong:
            ratio, badge, msg = 1.0, "🟢 우수", msgs[0]
        elif v <= mid:
            ratio, badge, msg = 0.6, "🟡 양호", msgs[1]
        elif v <= low:
            ratio, badge, msg = 0.25, "🟠 보통", msgs[2]
        else:
            ratio, badge, msg = 0.0, "🔴 미달", msgs[3]

    pts = round(weight * ratio, 1)
    details.append({
        "지표": metric,
        "기업 수치": fmt.format(v),
        "기준": criterion,
        "등급": badge,
        "점수": f"{pts:g} / {weight}",
        "보조 정보": sub_note,
        "판정 근거": msg,
    })
    return pts, weight


def streak_check(
    details: list,
    metric: str,
    pos_cnt: int,
    tot_cnt: int,
    weight: int,
    ok_msg: str,
    mid_msg: str,
    fail_msg: str,
) -> tuple[float, int]:
    if tot_cnt == 0:
        details.append({
            "지표": metric,
            "기업 수치": "데이터 없음",
            "기준": "전 기간 흑자",
            "등급": "⚪ 제외",
            "점수": f"- / {weight}",
            "보조 정보": "연간 재무제표 부족",
            "판정 근거": "연간 재무제표 이력이 부족해 평가에서 제외했습니다.",
        })
        return 0.0, 0

    ratio_pos = pos_cnt / tot_cnt
    if pos_cnt == tot_cnt:
        ratio, badge, msg = 1.0, "🟢 우수", ok_msg
    elif ratio_pos >= 0.75:
        ratio, badge, msg = 0.6, "🟡 양호", mid_msg
    elif ratio_pos >= 0.5:
        ratio, badge, msg = 0.25, "🟠 보통", mid_msg
    else:
        ratio, badge, msg = 0.0, "🔴 미달", fail_msg

    pts = round(weight * ratio, 1)
    details.append({
        "지표": metric,
        "기업 수치": f"{pos_cnt} / {tot_cnt}년 흑자",
        "기준": f"{tot_cnt}년 연속 흑자",
        "등급": badge,
        "점수": f"{pts:g} / {weight}",
        "보조 정보": f"최근 {tot_cnt}개 연간 결산 기준",
        "판정 근거": msg,
    })
    return pts, weight


def build_expert_result(country: str, flag: str, role: str, name: str, style: str, checks: list[tuple[float, int]], details: list) -> dict:
    raw_score = sum(c[0] for c in checks)
    eval_max = sum(c[1] for c in checks)
    final_score = round((raw_score / eval_max) * 100) if eval_max >= 50 else round(raw_score)

    cnt_good = sum(1 for item in details if "🟢" in item["등급"])
    cnt_ok = sum(1 for item in details if "🟡" in item["등급"])
    cnt_mid = sum(1 for item in details if "🟠" in item["등급"])
    cnt_bad = sum(1 for item in details if "🔴" in item["등급"])

    return {
        "country": country,
        "flag": flag,
        "role": role,
        "name": name,
        "style": style,
        "score": final_score,
        "coverage": eval_max,
        "summary_badges": f"🟢 {cnt_good} · 🟡 {cnt_ok} · 🟠 {cnt_mid} · 🔴 {cnt_bad}",
        "details": details,
    }


def evaluate_all_experts(m: dict, use_ttm: bool = True) -> list[dict]:
    yrs = m["years_count"]
    mode_tag = "최신 TTM" if use_ttm else f"{yrs}년 평균"

    roe_v = m["ttm_roe"] if use_ttm else m["avg_roe"]
    roic_v = m["ttm_roic"] if use_ttm else m["avg_roic"]
    opm_v = m["ttm_opm"] if use_ttm else m["avg_opm"]
    gm_v = m["ttm_gm"] if use_ttm else m["avg_gm"]
    fcfm_v = m["ttm_fcfm"] if use_ttm else m["avg_fcfm"]
    cc_v = m["ttm_cash_conv"] if use_ttm else m["avg_cash_conv"]

    roe_note = f"TTM {format_pct(m['ttm_roe'])} / {yrs}년 평균 {format_pct(m['avg_roe'])}"
    roic_note = f"TTM {format_pct(m['ttm_roic'])} / {yrs}년 평균 {format_pct(m['avg_roic'])}"
    opm_note = f"TTM {format_pct(m['ttm_opm'])} / {yrs}년 평균 {format_pct(m['avg_opm'])}"
    gm_note = f"TTM {format_pct(m['ttm_gm'])} / {yrs}년 평균 {format_pct(m['avg_gm'])}"
    fcfm_note = f"TTM {format_pct(m['ttm_fcfm'])} / {yrs}년 평균 {format_pct(m['avg_fcfm'])}"
    cc_note = f"TTM {format_pct(m['ttm_cash_conv'])} / {yrs}년 평균 {format_pct(m['avg_cash_conv'])}"
    dte_note = f"차입금/자본(미국식) {format_pct(m['dte_debt'])} | 총부채/자본(한국식) {format_pct(m['dte_liab'])}"
    rev_note = f"최근 YoY {format_pct(m['rev_yoy'], True)} / {yrs}년 CAGR {format_pct(m['rev_cagr'])}"
    ni_note = f"최근 YoY {m['ni_yoy_label']} / {yrs}년 CAGR {format_pct(m['ni_cagr'])}"

    roe_to_pbr = (roe_v / m["pbr"]) if (roe_v is not None and m["pbr"] and m["pbr"] > 0) else None
    experts = []

    # ── 🇺🇸 미국 ──────────────────────────────────────────────────────────
    d, c = [], []
    c.append(tiered_check(d, f"ROE ({mode_tag})", roe_v, "{:.1f}%", "15% 이상", 30, 15, 12, 8, True, (
        "자기자본 대비 높은 이익을 창출하는 강력한 경제적 해자입니다.",
        "양호한 자본효율성이지만 최상위 해자 기업에는 소폭 못 미칩니다.",
        "보통 수준의 수익성으로 경쟁 우위가 뚜렷하지 않습니다.",
        "자본효율성이 버핏의 기준에 미달합니다.",
    ), sub_note=roe_note))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 25, 15, 10, 5, True, (
        "강력한 가격 결정력과 본업 수익성을 입증했습니다.",
        "무난한 마진율이나 업계 압도적 수준은 아닙니다.",
        "경쟁 강도가 높아 마진 방어력이 다소 약합니다.",
        "본업 수익성이 낮거나 적자 구조입니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m["dte_debt"], "{:.1f}%", "80% 이하", 20, 80, 130, 200, False, (
        "보수적인 재무 구조로 경기 침체에도 흔들리지 않습니다.",
        "관리 가능한 수준의 차입금을 사용하고 있습니다.",
        "부채 비중이 다소 높아 금리 상승기에 주의가 필요합니다.",
        "과도한 레버리지로 재무 안전성이 떨어집니다.",
    ), sub_note=dte_note))
    c.append(streak_check(d, "잉여현금흐름(FCF) 지속성", m["fcf_pos_cnt"], m["fcf_tot_cnt"], 25,
        "매년 설비투자 후에도 실제 현금이 꾸준히 쌓이는 우량 구조입니다.",
        "대부분 흑자이나 특정 연도에 투자 부담으로 현금이 줄었습니다.",
        "현금 유출이 잦아 자본 지출 부담이 큽니다."))
    experts.append(build_expert_result("미국", "🇺🇸", "투자 대가", "워런 버핏", "경제적 해자 · 지속 고수익", c, d))

    d, c = [], []
    rev_metric = m["rev_yoy"] if (use_ttm and m["rev_yoy"] is not None) else m["rev_cagr"]
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_metric, "{:.1f}%", "12% 이상", 30, 12, 7, 3, True, (
        "외형이 빠르게 확장되는 확실한 성장 국면입니다.",
        "꾸준한 한 자릿수 후반 성장을 이어가고 있습니다.",
        "성장세가 완만해 성숙기 기업에 가깝습니다.",
        "매출이 정체되거나 역성장하고 있습니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, "순이익 성장률", m["earn_growth"], "{:.1f}%", "15% 이상", 30, 15, 8, 2, True, (
        "주가 상승을 견인하는 뚜렷한 이익 성장이 확인됩니다.",
        "안정적으로 이익이 늘어나는 우량 성장 흐름입니다.",
        "이익 증가 속도가 다소 더딥니다.",
        "이익이 감소하거나 성장 동력이 약화되었습니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, "PEG 비율", m["peg"], "{:.2f}", "1.2 이하", 25, 1.2, 1.8, 2.5, False, (
        "성장 속도 대비 주가가 매우 합리적인 GARP 구간입니다.",
        "성장성을 감안하면 적정 수준의 밸류에이션입니다.",
        "성장 기대감이 주가에 꽤 선반영되어 있습니다.",
        "성장 속도 대비 주가 프리미엄이 과도합니다.",
    ), sub_note=f"PER {m['pe']:.1f}배 기준" if m["pe"] else "", require_positive=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m["dte_debt"], "{:.1f}%", "80% 이하", 15, 80, 130, 200, False, (
        "파산 위험이 낮은 탄탄한 재무 상태입니다.",
        "적정 수준의 차입금을 유지하고 있습니다.",
        "재무 레버리지가 다소 높은 편입니다.",
        "부채 부담이 커 성장 둔화 시 리스크가 큽니다.",
    ), sub_note=dte_note))
    experts.append(build_expert_result("미국", "🇺🇸", "투자 대가", "피터 린치", "성장 대비 저평가 (GARP)", c, d))

    d, c = [], []
    c.append(tiered_check(d, "PER (TTM)", m["pe"], "{:.1f}배", "15배 이하", 30, 15, 20, 28, False, (
        "이익 대비 전통적인 저평가 안전마진 구간입니다.",
        "합리적인 가격대이나 정통 딥밸류에는 조금 못 미칩니다.",
        "가치투자 기준으로는 다소 높은 배수입니다.",
        "미래 성장 프리미엄이 크게 반영되어 안전마진이 얇습니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, "PBR (최근 분기)", m["pbr"], "{:.2f}배", "1.5배 이하", 25, 1.5, 2.5, 4.0, False, (
        "순자산 대비 보수적 안전마진이 확실히 확보됐습니다.",
        "자산가치 대비 무난한 가격대입니다.",
        "장부가치 대비 프리미엄이 꽤 붙어 있습니다.",
        "순자산 대비 고평가 구간으로 그레이엄 기준과 거리가 멉니다.",
    ), sub_note=f"재무상태표 기준일 {m['bs_date']}", require_positive=True))
    c.append(tiered_check(d, "유동비율", m["curr_r"], "{:.2f}배", "2.0배 이상", 20, 2.0, 1.5, 1.1, True, (
        "단기 채무를 갚고도 남는 넉넉한 유동성을 보유했습니다.",
        "안정적인 단기 지급 여력을 갖추고 있습니다.",
        "단기 유동성 여유가 빠듯한 편입니다.",
        "유동부채가 유동자산에 육박해 단기 재무 압박 위험이 있습니다.",
    ), sub_note="유동자산 / 유동부채"))
    c.append(streak_check(d, "연속 순이익 흑자", m["ni_pos_cnt"], m["ni_tot_cnt"], 25,
        "최근 전 기간 적자 없이 꾸준한 수익 안정성을 증명했습니다.",
        "대체로 흑자이나 일시적 실적 흔들림이 있었습니다.",
        "적자 연도가 잦아 원금 보존 관점에서 위험합니다."))
    experts.append(build_expert_result("미국", "🇺🇸", "투자 대가", "벤저민 그레이엄", "안전마진 · 정통 가치투자", c, d))

    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "15% 이상", 50, 15, 10, 6, True, (
        "투입 자본 대비 압도적 이익을 뽑아내는 '좋은 기업'입니다.",
        "자본비용을 상회하는 양호한 투하자본수익률입니다.",
        "평범한 자본효율성으로 마법공식 상위권은 아닙니다.",
        "투하자본 대비 수익성이 낮아 매력이 떨어집니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, "EV / EBITDA", m["ev_ebitda"], "{:.1f}배", "10배 이하", 50, 10, 15, 22, False, (
        "기업 현금창출력 대비 '싼 가격'에 거래되고 있습니다.",
        "현금창출력 대비 적정 가격대입니다.",
        "다소 비싼 배수로 저평가 매력이 약합니다.",
        "기업가치 배수가 높아 마법공식 가격 기준에 미달합니다.",
    ), sub_note="기업가치(EV) / TTM EBITDA", require_positive=True))
    experts.append(build_expert_result("미국", "🇺🇸", "투자 대가", "조엘 그린블라트", "마법공식 (ROIC + EV/EBITDA)", c, d))

    d, c = [], []
    c.append(tiered_check(d, "FCF 수익률 (TTM FCF/시총)", m["fcf_yield"], "{:.2f}%", "4.0% 이상", 30, 4.0, 2.5, 1.0, True, (
        "시가총액 대비 실제 현금흐름이 내재가치를 탄탄히 지지합니다.",
        "성장성을 고려하면 수용 가능한 현금흐름 수익률입니다.",
        "현재 주가에 미래 현금흐름 기대치가 상당 부분 선반영됐습니다.",
        "현금흐름 대비 주가가 매우 높아 할인율 변화에 취약합니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "15% 이상", 30, 15, 10, 7, True, (
        "자본비용(WACC)을 크게 웃도는 초과수익으로 기업가치를 키웁니다.",
        "가치 창출이 가능한 건전한 자본수익률입니다.",
        "자본비용과 비슷한 수준으로 재투자 효율이 평범합니다.",
        "재투자할수록 가치가 희석될 수 있는 낮은 자본효율입니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, "매출 성장률 (CAGR)", m["rev_cagr"], "{:.1f}%", "10% 이상", 20, 10, 5, 2, True, (
        "지속적 재투자와 외형 확장이 내재가치 성장을 뒷받침합니다.",
        "안정적인 완만한 성장 구간입니다.",
        "저성장 구간으로 배당·자사주 환원이 중요합니다.",
        "외형 축소로 내재가치 하락 위험이 있습니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 20, 15, 10, 5, True, (
        "DCF 모델에서 안정적 현금흐름 추정이 가능한 고마진입니다.",
        "평균 이상의 본업 수익성을 유지합니다.",
        "마진이 얇아 원가 상승 시 내재가치 변동성이 큽니다.",
        "수익 구조 개선 없이는 적정가치 산정이 어렵습니다.",
    ), sub_note=opm_note))
    experts.append(build_expert_result("미국", "🇺🇸", "애널리스트·석학", "애스워스 다모다란", "내재가치(DCF) · ROIC", c, d))

    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "18% 이상", 35, 18, 12, 8, True, (
        "초과수익(ROIC-WACC 스프레드)이 매우 넓은 핵심 복리 기업입니다.",
        "확실한 자본배분 역량을 보여주는 우수한 ROIC입니다.",
        "자본비용을 소폭 상회하는 보통 수준입니다.",
        "경제적 부가가치 창출력이 약합니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "85% 이상", 30, 85, 65, 40, True, (
        "회계 이익 대부분이 실제 현금으로 들어오는 최상급 이익의 질입니다.",
        "양호한 현금 회수 구조를 갖추고 있습니다.",
        "운전자본이나 설비투자 부담으로 현금 유입이 다소 지연됩니다.",
        "장부상 이익 대비 실제 현금이 부족해 이익의 질 점검이 필요합니다.",
    ), sub_note=cc_note))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "45% 이상", 20, 45, 30, 20, True, (
        "경쟁우위 기간(CAP)을 길게 끌고 갈 수 있는 높은 원가 우위입니다.",
        "안정적인 제품 경쟁력을 보유하고 있습니다.",
        "제조·원가 비중이 높아 경기 변동 영향을 받습니다.",
        "저마진 구조로 해자 지속성이 취약합니다.",
    ), sub_note=gm_note))
    c.append(streak_check(d, "FCF 연속 흑자", m["fcf_pos_cnt"], m["fcf_tot_cnt"], 15,
        "경기 사이클과 무관하게 안정적인 현금창출력을 증명했습니다.",
        "대체로 양호하나 일부 연도에 현금흐름 변동이 있었습니다.",
        "현금흐름 안정성이 떨어집니다."))
    experts.append(build_expert_result("미국", "🇺🇸", "애널리스트·석학", "마이클 모부신", "자본배분 · 현금전환율", c, d))

    # ── 🇰🇷 한국 ──────────────────────────────────────────────────────────
    d, c = [], []
    c.append(tiered_check(d, "PBR", m["pbr"], "{:.2f}배", "1.0배 이하", 35, 1.0, 1.4, 2.0, False, (
        "청산가치 이하로 거래되는 전형적인 한국형 저PBR 가치주입니다.",
        "순자산 대비 부담이 적은 가격대입니다.",
        "자산가치 대비 어느 정도 프리미엄이 형성되어 있습니다.",
        "저PBR 자산가치 투자 관점에서는 비싼 영역입니다.",
    ), sub_note=f"기준일 {m['bs_date']}", require_positive=True))
    c.append(tiered_check(d, "PER (TTM)", m["pe"], "{:.1f}배", "10배 이하", 25, 10, 15, 22, False, (
        "수익가치 측면에서도 확실한 저평가 매력을 갖췄습니다.",
        "이익 대비 무난한 가격대입니다.",
        "보수적 가치투자 기준보다 주가가 높습니다.",
        "이익 대비 고평가 구간입니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m["net_cash_ratio"], "{:.1f}%", "15% 이상", 20, 15, 0, -15, True, (
        "차입금을 다 갚고도 시총 대비 넉넉한 순현금이 하방을 지킵니다.",
        "순현금 상태이거나 차입금 부담이 거의 없습니다.",
        "소폭의 순차입 상태이나 관리 가능한 수준입니다.",
        "순차입금 비중이 높아 자산 안전마진이 약합니다.",
    ), sub_note="현금·단기투자 - 유이자차입금"))
    c.append(tiered_check(d, "배당수익률 (최근 12개월)", m["div_yield_pct"], "{:.2f}%", "3.0% 이상", 20, 3.0, 1.8, 0.8, True, (
        "제값 받을 때까지 기다리는 동안 든든한 현금 배당을 제공합니다.",
        "무난한 수준의 배당을 지급하고 있습니다.",
        "배당 수익률이 낮아 장기 보유 시 인내 비용이 큽니다.",
        "배당이 거의 없거나 무배당 상태입니다.",
    ), sub_note=m["div_source"]))
    experts.append(build_expert_result("한국", "🇰🇷", "투자 대가", "이채원", "저PBR · 순현금 자산가치", c, d))

    d, c = [], []
    c.append(tiered_check(d, f"ROE / PBR 비율 ({mode_tag})", roe_to_pbr, "{:.1f}", "10.0 이상", 35, 10.0, 7.0, 4.5, True, (
        "자본수익성(ROE) 대비 PBR이 저평가된 핵심 리레이팅 구간입니다.",
        "수익성과 주가(PBR)의 균형이 비교적 양호합니다.",
        "수익성 대비 PBR에 프리미엄이 다소 붙어 있습니다.",
        "ROE 대비 PBR이 높아 밸류에이션 부담이 큽니다.",
    ), sub_note=f"ROE {format_pct(roe_v)} / PBR {m['pbr']:.2f}배" if m["pbr"] else ""))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "12% 이상", 25, 12, 8, 4, True, (
        "업황 변동 속에서도 이익 체력을 지켜내는 탄탄한 펀더멘털입니다.",
        "안정적인 이익률을 유지하고 있습니다.",
        "마진이 얇아 경기 하강 시 이익 변동성이 커질 수 있습니다.",
        "수익성 개선이 선행되어야 합니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "순이익 성장률", m["earn_growth"], "{:.1f}%", "12% 이상", 20, 12, 5, 0, True, (
        "주가 재평가를 이끌 강력한 이익 모멘텀이 살아 있습니다.",
        "완만한 이익 개선 흐름을 보이고 있습니다.",
        "이익 성장이 정체되어 촉매가 부족합니다.",
        "이익 역성장 구간으로 저평가 함정에 주의해야 합니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, "배당수익률 (주주환원)", m["div_yield_pct"], "{:.2f}%", "2.5% 이상", 20, 2.5, 1.5, 0.5, True, (
        "적극적인 주주환원이 수치로 확인되어 할인율 축소에 유리합니다.",
        "적정 수준의 배당 정책을 유지하고 있습니다.",
        "주주환원 매력이 다소 아쉽습니다.",
        "배당 매력이 거의 없습니다.",
    ), sub_note=m["div_source"]))
    experts.append(build_expert_result("한국", "🇰🇷", "애널리스트·석학", "윤지호", "ROE-PBR 괴리 · 주주환원", c, d))

    d, c = [], []
    c.append(tiered_check(d, f"가격결정력 · 매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "40% 이상", 25, 40, 28, 18, True, (
        "물가·원가 상승분을 소비자가에 전가할 수 있는 강력한 인플레이션 방어력(가격결정력)입니다.",
        "비용 상승을 일정 부분 흡수할 수 있는 양호한 마진 구조입니다.",
        "원가 비중이 다소 높아 인플레이션 국면에서 마진 압박을 받을 수 있습니다.",
        "가격결정력이 약해 고물가·원가 상승 환경에서 수익성이 쉽게 훼손됩니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, "고금리 내성 · 차입금비율 (Debt/Equity)", m["dte_debt"], "{:.1f}%", "60% 이하", 25, 60, 100, 160, False, (
        "차입금 부담이 적어 고금리 장기화·자금 경색 국면에서도 흔들리지 않는 재무 체력입니다.",
        "금리 변동 속에서도 관리 가능한 안정적 수준의 부채 구조입니다.",
        "부채 비중이 다소 높아 고금리 지속 시 이자 비용 부담이 커질 수 있습니다.",
        "과도한 레버리지 구조로 고금리·신용 위기 국면에서 취약성이 큽니다.",
    ), sub_note=dte_note))
    c.append(tiered_check(d, f"자생 현금창출력 · FCF 마진 ({mode_tag})", fcfm_v, "{:.1f}%", "12% 이상", 20, 12, 7, 3, True, (
        "현금 부족 시대에도 외부 차입 없이 자체적으로 풍부한 현금흐름을 창출하는 우량 체력입니다.",
        "설비투자 이후에도 꾸준히 현금이 남는 건전한 캐시플로우 구조입니다.",
        "현금흐름 여력이 얇아 대규모 투자나 경기 둔화 시 자금 여유가 빠듯할 수 있습니다.",
        "잉여현금흐름이 부족하거나 유출 상태로 외부 자금 조달 의존도가 높습니다.",
    ), sub_note=fcfm_note))
    c.append(tiered_check(d, "위기 방어 완충재 · 유동비율", m["curr_r"], "{:.2f}배", "1.5배 이상", 15, 1.5, 1.2, 1.0, True, (
        "매크로 충격과 유동성 경색이 와도 견디고 기회를 잡을 수 있는 넉넉한 단기 안전판입니다.",
        "단기 채무 대응에 무리가 없는 안정적인 유동성입니다.",
        "단기 유동성 여유가 빠듯해 경기 침체 시 자금 관리 점검이 필요합니다.",
        "유동부채가 유동자산에 육박하거나 상회해 유동성 위기에 취약합니다.",
    ), sub_note=f"유동자산 / 유동부채 | 순현금비율 {format_pct(m['net_cash_ratio'])}"))
    c.append(tiered_check(d, f"경기 둔화 방어 · 영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 15, 15, 10, 5, True, (
        "성장 둔화와 변동성 장세 속에서도 본업 이익 체력을 지키는 탄탄한 수익 구조입니다.",
        "무난한 본업 마진으로 긴 호흡의 보유에 적합한 체력을 갖췄습니다.",
        "이익률이 얇아 경기 하강 시 실적 변동성이 커질 수 있습니다.",
        "본업 수익성이 낮아 거시경제 역풍에 버티기 어렵습니다.",
    ), sub_note=opm_note))
    experts.append(build_expert_result("한국", "🇰🇷", "애널리스트·석학", "오건영 단장", "고금리·인플레 생존력 · 현금흐름", c, d))

    # ── 🇬🇧🇩🇪 유럽 ────────────────────────────────────────────────────────
    d, c = [], []
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "50% 이상", 30, 50, 38, 25, True, (
        "독보적 브랜드·기술력 기반의 초고마진 비즈니스입니다.",
        "우수한 마진율이나 펀드스미스 최상위 기준엔 소폭 미달합니다.",
        "원가 비중이 다소 높은 산업 구조입니다.",
        "박리다매 구조로 장기 복리 우량주 기준과 맞지 않습니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "20% 이상", 30, 20, 14, 9, True, (
        "최상위권 투하자본수익률로 장기 복리 효과가 압도적입니다.",
        "우수한 자본효율성을 꾸준히 유지하고 있습니다.",
        "평범한 수준으로 초우량주 기준에는 미달합니다.",
        "자본수익성이 낮아 장기 복리 효과가 제한적입니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "85% 이상", 25, 85, 65, 45, True, (
        "이익 대부분이 현금으로 회수되어 재투자 여력이 탁월합니다.",
        "준수한 현금전환율입니다.",
        "현금 회수 효율이 보통 수준입니다.",
        "장부 이익 대비 실제 현금 유입이 부족합니다.",
    ), sub_note=cc_note))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m["dte_debt"], "{:.1f}%", "70% 이하", 15, 70, 110, 170, False, (
        "빚에 의존하지 않는 깨끗한 재무상태표입니다.",
        "안정적인 범위의 부채를 보유하고 있습니다.",
        "차입금 의존도가 다소 있습니다.",
        "레버리지 비율이 높습니다.",
    ), sub_note=dte_note))
    experts.append(build_expert_result("유럽", "🇬🇧", "투자 대가", "테리 스미스", "초우량주 장기복리 (영국)", c, d))

    d, c = [], []
    c.append(tiered_check(d, "선행 PER (Forward)", m["f_pe"], "{:.1f}배", "16배 이하", 35, 16, 22, 30, False, (
        "향후 실적 대비 대중의 과열이 없는 매력적 가격대입니다.",
        "합리적인 선행 밸류에이션 구간입니다.",
        "낙관론이 꽤 반영된 구간입니다.",
        "기대감이 과도하게 높아 변동성 리스크가 큽니다.",
    ), sub_note="월가 향후 12개월 예상 실적 기준", require_positive=True))
    c.append(tiered_check(d, "52주 고점 대비 조정폭", m["drawdown_52w"], "{:.1f}%", "15% 이상 조정", 35, 15, 8, 3, True, (
        "충분한 가격 조정을 거쳐 소신파가 매집을 검토할 구간입니다.",
        "고점 대비 소폭 눌림목 구간에 있습니다.",
        "고점 부근에서 거래되고 있어 역발상 매력은 적습니다.",
        "신고가 인근 과열권으로 추격 매수 부담이 큽니다.",
    ), sub_note=f"52주 최고가 {format_price_val(m['high_52w'], m['currency'])}" if m["high_52w"] else ""))
    c.append(streak_check(d, "연속 순이익 흑자", m["ni_pos_cnt"], m["ni_tot_cnt"], 30,
        "가격 조정 속에서도 망하지 않고 이익을 내는 탄탄한 본질가치입니다.",
        "일부 기복이 있으나 기본적인 이익 체력은 유지했습니다.",
        "적자가 잦아 단순 낙폭 과대 매수는 위험합니다."))
    experts.append(build_expert_result("유럽", "🇩🇪", "투자 대가", "앙드레 코스톨라니", "역발상 조정매수 · 이익체력", c, d))

    # ── 🇯🇵 일본 ──────────────────────────────────────────────────────────
    d, c = [], []
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m["net_cash_ratio"], "{:.1f}%", "30% 이상", 45, 30, 12, 0, True, (
        "시가총액의 상당 부분을 순현금이 차지하는 극강의 안전마진입니다.",
        "순현금 여력이 양호해 재무 방어력이 높습니다.",
        "순현금 상태이긴 하나 초저평가 기준에는 못 미칩니다.",
        "순차입 구조로 기요하라식 순현금 투자 대상이 아닙니다.",
    ), sub_note="현금·단기투자 - 유이자차입금"))
    c.append(tiered_check(d, "PER (TTM)", m["pe"], "{:.1f}배", "12배 이하", 30, 12, 17, 25, False, (
        "순현금 가치와 본업 이익 모두 저평가 영역입니다.",
        "적정 수준의 이익 배수입니다.",
        "다소 높은 주가수익비율입니다.",
        "저평가 매력이 부족합니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "10% 이상", 25, 10, 6, 3, True, (
        "단순 현금 부자가 아니라 본업 수익성까지 훌륭합니다.",
        "안정적인 흑자 본업을 영위하고 있습니다.",
        "본업 마진이 다소 얇아 가치 함정 여부를 점검해야 합니다.",
        "본업 경쟁력이 약합니다.",
    ), sub_note=opm_note))
    experts.append(build_expert_result("일본", "🇯🇵", "투자 대가", "기요하라 다쓰로", "순현금비율(Net Cash) 가치주", c, d))

    # ── 🇨🇳 중국 ──────────────────────────────────────────────────────────
    d, c = [], []
    c.append(tiered_check(d, "FCF 수익률 (TTM FCF/시총)", m["fcf_yield"], "{:.2f}%", "5.0% 이상", 35, 5.0, 3.0, 1.5, True, (
        "회사를 통째로 사도 20년 내 현금 회수가 가능한 매력적 가격입니다.",
        "현금창출력 대비 합리적인 시가총액입니다.",
        "현금 회수 속도가 다소 느린 편입니다.",
        "현재 주가는 현금창출력 대비 부담스러운 수준입니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "40% 이상", 25, 40, 28, 18, True, (
        "강력한 제품력과 소비자 해자를 갖춘 비즈니스 모델입니다.",
        "양호한 원가 경쟁력을 보유했습니다.",
        "마진이 평범한 편입니다.",
        "가격 결정력이 약한 저마진 구조입니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"ROE ({mode_tag})", roe_v, "{:.1f}%", "15% 이상", 20, 15, 11, 7, True, (
        "주주 자본을 효율적으로 증식시키는 우량 기업입니다.",
        "안정적인 자기자본수익률입니다.",
        "보통 수준의 자본효율성입니다.",
        "장기 복리 매력이 낮습니다.",
    ), sub_note=roe_note))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m["dte_debt"], "{:.1f}%", "60% 이하", 20, 60, 100, 160, False, (
        "무차입에 가까운 재무 건전성으로 망할 가능성이 극히 낮습니다.",
        "안정적인 부채 수준입니다.",
        "보수적 기준 대비 부채가 다소 많습니다.",
        "레버리지 리스크가 큽니다.",
    ), sub_note=dte_note))
    experts.append(build_expert_result("중국", "🇨🇳", "투자 대가", "돤융핑", "현금흐름 · 무차입 우량주", c, d))

    return experts


# ─────────────────────────────────────────────────────────────────────────────
# 9. 상세 근거 팝업 모달 렌더러
# ─────────────────────────────────────────────────────────────────────────────
def render_expert_detail_body(res: dict, company_label: str):
    st.markdown(f"**대상 종목:** {company_label}")
    c1, c2, c3 = st.columns(3)
    c1.metric("종합 점수", f"{res['score']}점 / 100점")
    c2.metric("데이터 반영률", f"{res['coverage']}%")
    c3.metric("항목 분포", res["summary_badges"])
    st.caption(f"{res['country']} · {res['role']} · 핵심 철학: {res['style']}")
    st.divider()

    for item in res["details"]:
        with st.container(border=True):
            top_l, top_r = st.columns([3, 1.2])
            with top_l:
                st.markdown(f"**{item['지표']}** &nbsp; `{item['등급']}`")
            with top_r:
                st.markdown(f"<div style='text-align:right; font-weight:700;'>점수: {item['점수']}</div>", unsafe_allow_html=True)

            m1, m2 = st.columns(2)
            m1.markdown(f"- **기업 수치:** `{item['기업 수치']}`")
            m2.markdown(f"- **대가 기준:** `{item['기준']}`")

            if item.get("보조 정보"):
                st.caption(f"참고 데이터: {item['보조 정보']}")
            st.write(f"💡 **판정 이유:** {item['판정 근거']}")


if hasattr(st, "dialog"):
    @st.dialog("🔍 투자 대가 상세 데이터 및 판정 이유", width="large")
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
        y=alt.Y("증권사:N", sort=order, title=None, axis=alt.Axis(labelLimit=160, labelFontSize=11)),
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


# ─────────────────────────────────────────────────────────────────────────────
# 11. 메인 화면(UI)
# ─────────────────────────────────────────────────────────────────────────────
st.title("글로벌 투자 대가 & 애널리스트 종목 분석기 v4")
st.caption("한글 종목명 검색(한국 시총 TOP 50+) · 증권사별 개별 목표주가 · 10분 자동 최신화(API 키 불필요)")

if "search_input" not in st.session_state:
    st.session_state.search_input = "SK하이닉스"

# 검색창 & 필터
col_search, col_country, col_role, col_mode = st.columns([2.2, 1.0, 1.1, 1.4])
with col_search:
    raw_query = st.text_input(
        "종목명 또는 티커 검색 (예: SK하이닉스, 현대차, 기아, NVDA, MSFT)",
        key="search_input",
    )
with col_country:
    country_filter = st.selectbox("국가 필터", ["전체", "미국", "한국", "유럽", "일본", "중국"])
with col_role:
    role_filter = st.selectbox("구분 필터", ["전체", "투자 대가", "애널리스트·석학"])
with col_mode:
    eval_mode = st.selectbox("채점 기준 시점", ["최신 실적(TTM) 기준", "3~4년 평균 기준"])

use_ttm = (eval_mode == "최신 실적(TTM) 기준")
ticker, resolved_kr_name = resolve_user_query(raw_query)

if ticker:
    kr_code6 = extract_kr_code6(ticker)

    with st.spinner(f"{resolved_kr_name or ticker} 최신 주가 · 재무제표 · 증권사별 목표주가를 불러오는 중..."):
        bundle = fetch_stock_bundle(ticker)
        naver_bundle = fetch_naver_kr_bundle(kr_code6) if kr_code6 else None
        info = dict(bundle["info"] or {})
        if kr_code6 and not info.get("currency"):
            info["currency"] = "KRW"
        bundle_for_analysis = dict(bundle, info=info)

    has_yahoo_full_info = bool(info.get("shortName") or info.get("longName"))
    has_yahoo_any = bool(
        has_yahoo_full_info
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

    if not has_yahoo_any and not has_naver_any:
        err_msg = str(bundle.get("error") or "")
        if "429" in err_msg or "Too Many Requests" in err_msg or "Rate" in err_msg:
            st.error(
                f"'{raw_query}' 데이터를 불러오는 중 Yahoo Finance 서버의 일시적 요청 제한(429)이 발생했습니다. "
                "잠시 후 아래 버튼을 눌러 다시 시도해 주세요."
            )
        else:
            st.error(
                f"'{raw_query}' 종목을 찾을 수 없거나 일시적으로 데이터를 불러오지 못했습니다. "
                "한글 종목명(예: SK하이닉스, 현대차, 기아) 또는 영문 티커(예: NVDA, MSFT, 7203.T)로 다시 시도해 주세요."
            )
        if err_msg:
            st.caption(f"참고 오류 내용: {err_msg[:200]}")
        if st.button("🔄 다시 시도", key=f"retry_{ticker}"):
            fetch_stock_bundle.clear()
            fetch_naver_kr_bundle.clear()
            st.rerun()
    else:
        if not has_yahoo_full_info:
            st.warning(
                "Yahoo Finance 상세 데이터 요청이 일시적으로 지연·제한되어 현재 조회 가능한 정보(네이버 금융·시세 등)를 우선 표시합니다. "
                "잠시 후 우측의 **'🔄 지금 최신화'**를 누르면 전체 재무 데이터가 다시 불러와집니다."
            )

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
            if st.button("🔄 지금 최신화", use_container_width=True, help="캐시를 비우고 최신 주가·실적·증권사 목표주가를 지금 즉시 다시 불러옵니다."):
                fetch_stock_bundle.clear()
                fetch_naver_kr_bundle.clear()
                fetch_peer_snapshot.clear()
                st.rerun()

        fetched_at = bundle.get("fetched_at", "-")
        st.caption(
            f"🕒 최신화: {fetched_at} (10분마다 자동 갱신)  |  "
            f"📅 연간 결산: {metrics['annual_range']}  |  "
            f"최신 TTM: {metrics['ttm_range']}  |  "
            f"재무상태표: {metrics['bs_date']} ({metrics['fin_currency']})"
        )

        if not metrics["same_ccy"]:
            st.info(
                f"거래 통화({metrics['currency']})와 재무제표 통화({metrics['fin_currency']})가 다른 ADR 종목입니다. "
                "시총 대비 절대금액 비율 지표는 통화 왜곡 방지를 위해 자동 제외하고 비율 지표 위주로 환산했습니다."
            )

        # 핵심 요약 KPI 5개
        h1, h2, h3, h4, h5 = st.columns(5)
        h1.metric("현재가", format_price_val(price, ccy))
        h2.metric(f"선택 그룹 평균 ({len(filtered)}명)", f"{avg_score:.1f}점 / 100")

        show_roic = metrics["ttm_roic"] if use_ttm else metrics["avg_roic"]
        h3.metric(
            f"ROIC ({'TTM' if use_ttm else '다년평균'})",
            format_pct(show_roic),
            f"영업이익률 {format_pct(metrics['ttm_opm'] if use_ttm else metrics['avg_opm'])}",
            delta_color="off",
        )
        h4.metric(
            "매출 성장률 (최근 YoY)",
            format_pct(metrics["rev_yoy"], signed=True),
            f"CAGR {format_pct(metrics['rev_cagr'])}",
            delta_color="off",
        )
        if target_mean and price:
            upside = (target_mean - price) / price * 100.0
            h5.metric(target_source or "평균 목표주가", format_price_val(target_mean, ccy), f"{upside:+.1f}%")
        else:
            h5.metric("시가총액", format_big_money(metrics["mcap"], ccy))

        st.divider()

        tab_scores, tab_trend, tab_company = st.tabs([
            "🏆 대가별 점수 & 상세 근거",
            "📈 재무 추세 차트 & 데이터 검증",
            "🏢 기업 정보 · 독점력 · 증권사 목표주가",
        ])

        # ═════════════════════════════════════════════════════════════════════
        # [탭 1] 대가별 점수 카드 + 클릭 팝업
        # ═════════════════════════════════════════════════════════════════════
        with tab_scores:
            if not filtered:
                st.warning("선택한 국가·구분 필터에 해당하는 전문가가 없습니다.")
            else:
                ctrl_l, ctrl_r = st.columns([2, 3])
                with ctrl_l:
                    sort_by_score = st.toggle("점수 높은 순으로 정렬", value=False)
                with ctrl_r:
                    st.caption("💡 각 카드의 **'🔍 데이터 및 이유 보기'**를 누르면 팝업 창으로 전체 근거가 바로 열립니다.")

                display_list = sorted(filtered, key=lambda x: x["score"], reverse=True) if sort_by_score else filtered

                clicked_expert = None
                for i in range(0, len(display_list), 3):
                    cols = st.columns(3)
                    for col, res in zip(cols, display_list[i : i + 3]):
                        with col:
                            with st.container(border=True):
                                st.markdown(f"#### {res['flag']} {res['name']}")
                                st.caption(f"{res['role']} | {res['style']}")
                                st.metric(
                                    label=f"종합 점수 (반영률 {res['coverage']}%)",
                                    value=f"{res['score']}점 / 100점",
                                )
                                st.progress(min(max(res["score"] / 100.0, 0.0), 1.0))
                                st.caption(res["summary_badges"])
                                if st.button(
                                    "🔍 데이터 및 이유 보기",
                                    key=f"btn_{ticker}_{eval_mode}_{res['name']}",
                                    use_container_width=True,
                                ):
                                    clicked_expert = res

                if clicked_expert is not None:
                    if open_expert_dialog is not None:
                        open_expert_dialog(clicked_expert, company_label)
                    else:
                        st.divider()
                        st.subheader(f"🔍 {clicked_expert['flag']} {clicked_expert['name']} 상세 분석")
                        render_expert_detail_body(clicked_expert, company_label)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 2] 재무 추세 차트 & 원본 데이터 검증 (+ 한국 종목 네이버 컨센서스)
        # ═════════════════════════════════════════════════════════════════════
        with tab_trend:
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
                        st.altair_chart(c_rev_op, use_container_width=True)
                with r1_r:
                    c_ni_fcf = make_grouped_bar_chart(
                        trend_df, ["순이익", "FCF"], ["#6366F1", "#F59E0B"], fin_ccy, "순이익 vs 잉여현금흐름(FCF) 추이"
                    )
                    if c_ni_fcf is not None:
                        st.altair_chart(c_ni_fcf, use_container_width=True)

                r2_l, r2_r = st.columns(2)
                with r2_l:
                    c_margin = make_line_ratio_chart(
                        trend_df,
                        ["매출총이익률(%)", "영업이익률(%)", "순이익률(%)"],
                        ["#0EA5E9", "#10B981", "#8B5CF6"],
                        "수익성 마진 추이 (%)",
                    )
                    if c_margin is not None:
                        st.altair_chart(c_margin, use_container_width=True)
                with r2_r:
                    c_cap = make_line_ratio_chart(
                        trend_df,
                        ["ROE(%)", "ROIC(%)"],
                        ["#F97316", "#EC4899"],
                        "자본효율성 추이 — ROE vs ROIC (%)",
                    )
                    if c_cap is not None:
                        st.altair_chart(c_cap, use_container_width=True)

                c_yoy = make_growth_bar_chart(trend_df, "매출YoY(%)", "매출 성장률 (전년 대비 YoY, %)")
                if c_yoy is not None:
                    st.altair_chart(c_yoy, use_container_width=True)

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
                st.dataframe(pd.DataFrame(display_rows), use_container_width=True, hide_index=True)

            # 한국 종목인 경우 네이버 금융 공식 최신 연간 실적 & 향후 컨센서스 추가 표시
            if naver_bundle and not naver_bundle["naver_finance_df"].empty:
                st.markdown("#### 🇰🇷 네이버 금융 공식 연간 실적 & 증권사 컨센서스 예상치 (단위: 억원, %, 배)")
                st.dataframe(naver_bundle["naver_finance_df"], use_container_width=True, hide_index=True)

            with st.expander("🔎 원본 데이터 및 계산식 검증 (네이버금융·토스·Yahoo 대조용)"):
                st.markdown(
                    "- **미국식 부채비율(Debt/Equity)**은 `유이자 차입금 / 자본총계`이며, **한국 네이버금융식 부채비율**은 `총부채 / 자본총계`입니다.\n"
                    "- **ROIC**는 재무제표 원본의 `NOPAT(영업이익 × (1 - 실효세율)) / 투하자본(Invested Capital)`으로 직접 산출했습니다.\n"
                    "- **배당수익률**은 Yahoo 요약 필드의 100배 단위 오류를 피하기 위해 최근 12개월 실제 지급 배당금 합계로 계산했습니다."
                )
                audit_df = pd.DataFrame([{"검증 항목": k, "산출 수치": v} for k, v in raw_audit.items()])
                st.dataframe(audit_df, use_container_width=True, hide_index=True)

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
                        st.link_button("🌐 공식 홈페이지 바로가기", website, use_container_width=True)

            with prof_r:
                with st.container(border=True):
                    st.markdown("#### 📖 뭐하는 회사인가요? (비즈니스 모델)")
                    raw_summary = info.get("longBusinessSummary") or ""
                    if raw_summary:
                        ko_summary, is_translated = translate_to_korean(raw_summary)
                        st.write(ko_summary)
                        if is_translated:
                            with st.expander("영어 원문 보기"):
                                st.caption(raw_summary)
                    else:
                        st.info("무료 Yahoo Finance에 이 종목의 상세 사업 설명이 등록되어 있지 않습니다.")

            st.divider()

            # ── 3-2. 독점력(경제적 해자) 정량 분석 & 경쟁사 비교 ─────────────
            st.markdown("### 👑 독점력 · 경제적 해자(Moat) 분석")
            st.caption(
                "※ 무료 금융 API에는 품목별 정확한 글로벌 시장점유율(%) 데이터가 제공되지 않습니다. "
                "대신 **독점 기업일수록 높게 나타나는 4대 정량 해자 지표(가격결정력·수익독점력·ROIC·현금지배력)**와 **동종 경쟁사 비교**로 독점 위상을 측정합니다."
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

            with st.expander("⚔️ 동종 업계 경쟁사와 체급·수익성 비교하기 (클릭해 조회)"):
                default_peer_str = DEFAULT_PEERS.get(ticker, "")
                peer_input = st.text_input(
                    "비교할 경쟁사 종목명 또는 티커를 쉼표(,)로 입력하세요",
                    value=default_peer_str,
                    placeholder="예: 삼성전자, SK하이닉스, MU 또는 AMD, AVGO, TSM",
                    key=f"peers_{ticker}",
                )
                if st.button("경쟁사 비교 실행", key=f"run_peers_{ticker}"):
                    peer_list = [ticker] + [p.strip() for p in peer_input.split(",") if p.strip()]
                    with st.spinner("경쟁사 데이터를 불러오는 중..."):
                        peer_df = fetch_peer_snapshot(peer_list)
                    if peer_df.empty:
                        st.warning("경쟁사 데이터를 불러오지 못했습니다. 종목명 또는 티커를 확인해 주세요.")
                    else:
                        same_peer_ccy = peer_df["통화"].nunique() == 1 and peer_df["시가총액_원본"].notna().all()
                        if same_peer_ccy and peer_df["시가총액_원본"].sum() > 0:
                            tot_mcap = peer_df["시가총액_원본"].sum()
                            peer_df["비교군 시총 비중"] = peer_df["시가총액_원본"].apply(lambda x: f"{x/tot_mcap*100:.1f}%")
                        show_cols = [c for c in peer_df.columns if c != "시가총액_원본"]
                        st.dataframe(peer_df[show_cols], use_container_width=True, hide_index=True)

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

            a1, a2, a3, a4, a5 = st.columns(5)
            if kr_code6 and kr_cns_op:
                a1.metric("국내 컨센서스 평점", f"{kr_cns_op:.2f} / 5.0", "4.0 이상 = 매수 우위", delta_color="off")
            else:
                rec_mean = info.get("recommendationMean")
                a1.metric("컨센서스 의견", rec_key if rec_key else "없음", f"평점 {rec_mean:.2f}/5 (1=강력매수)" if rec_mean else None, delta_color="off")

            a2.metric("조회된 증권사 수", f"{num_brokers_found}개사" if num_brokers_found else f"{info.get('numberOfAnalystOpinions') or 0}명")
            a3.metric("최저 목표가", format_price_val(low_t, ccy))
            a4.metric("평균 목표가", format_price_val(mean_t, ccy), f"{(mean_t - price)/price*100:+.1f}%" if (mean_t and price) else None)
            a5.metric("최고 목표가", format_price_val(high_t, ccy), f"{(high_t - price)/price*100:+.1f}%" if (high_t and price) else None)

            if not active_brokers_df.empty:
                st.markdown(
                    f"#### 🏦 증권사별 최신 목표주가 ({'국내 증권사 네이버 리서치 실시간 연동' if (kr_code6 and not kr_brokers_df.empty) else '글로벌 월가 IB 최신 목표가'})"
                )
                c_brokers = make_broker_targets_bar_chart(active_brokers_df, price, ccy)
                if c_brokers is not None:
                    st.altair_chart(c_brokers, use_container_width=True)

                if kr_code6 and not kr_brokers_df.empty:
                    show_broker_cols = ["날짜", "증권사", "목표주가", "상승여력", "투자의견", "리포트 제목", "링크"]
                    st.dataframe(
                        kr_brokers_df[show_broker_cols],
                        use_container_width=True,
                        hide_index=True,
                        column_config={"링크": st.column_config.LinkColumn("원문", display_text="리포트 보기")},
                    )
                else:
                    show_broker_cols = ["날짜", "증권사", "목표주가", "이전 목표가", "조정", "상승여력", "투자의견"]
                    st.dataframe(global_brokers_df[show_broker_cols], use_container_width=True, hide_index=True)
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
                        st.altair_chart(c_rec, use_container_width=True)
                with an_r:
                    if not ud_df.empty:
                        st.markdown("#### 📋 최근 글로벌 IB 투자의견·목표가 변경 이력")
                        st.dataframe(ud_df, use_container_width=True, hide_index=True)

            st.divider()

            # ── 3-4. 추가 투자 핵심 인사이트 (주가 추세 · 어닝 서프라이즈 · 리스크/수급 · 뉴스)
            st.markdown("### 🧭 추가 투자 핵심 인사이트")

            ins_l, ins_r = st.columns([1.4, 1])
            with ins_l:
                c_price = make_price_ma_chart(bundle["hist_1y"], ccy)
                if c_price is not None:
                    st.altair_chart(c_price, use_container_width=True)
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
                    st.dataframe(eh_show, use_container_width=True, hide_index=True)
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
