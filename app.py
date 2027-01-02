from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
import html as html_lib
import importlib
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf


def _reload_stale_local_modules() -> None:
    """Streamlit Cloud 핫리로드 시 변경된 보조 .py 모듈이 구버전 캐시로 남아 ImportError가 나는 현상 방지"""
    local_names = (
        "experts_engine",
        "free_data_providers",
        "leading_indicators",
        "market_insights",
        "dividend_engine",
        "decision_engine",
        "quant_engine",
        "v22_research_terminal",
        "insights_feed_engine",
    )
    for name in local_names:
        mod = sys.modules.get(name)
        if mod is None:
            continue
        mod_file = getattr(mod, "__file__", None)
        if not mod_file or not os.path.exists(mod_file):
            continue
        try:
            cur_mtime = os.path.getmtime(mod_file)
            prev_mtime = getattr(mod, "__agy_loaded_mtime__", None)
            if prev_mtime is None or cur_mtime > prev_mtime:
                reloaded = importlib.reload(mod)
                setattr(reloaded, "__agy_loaded_mtime__", cur_mtime)
        except Exception:
            pass


_reload_stale_local_modules()

from experts_engine import EXPERT_GROUPS, GROUP_DESCRIPTIONS, evaluate_all_experts
from free_data_providers import (
    fetch_naver_kr_full_fallback,
    fetch_naver_world_fallback,
    fetch_sec_edgar_financials,
    fetch_sec_ticker_cik_map,
    search_live_suggestions,
)
from leading_indicators import (
    analyze_eps_revisions,
    analyze_inventory_and_margin_alert,
    build_5sec_summary,
    compute_fair_value_band,
    compute_technical_signals,
    detect_sector_characteristics,
    estimate_beta_from_history,
    fetch_kr_supply_trend,
    fetch_macro_weather,
    parse_us_insider_activity,
)
from market_insights import (
    CURATED_MARKET_SHARES,
    build_3y_forecast,
    compute_competition_moat_score,
    evaluate_moat_and_quality_report,
)
from dividend_engine import (
    DIVIDEND_CATALOG,
    TOP50_KR_DIVIDEND,
    TOP100_KR_DIVIDEND,
    TOP100_US_DIVIDEND,
    analyze_dividend_profile,
    compute_accurate_dividend_snapshot,
    fetch_dividend_catalog_live,
    fetch_top100_dividend_board,
    simulate_dividend_growth,
)
from decision_engine import build_buy_decision
from quant_engine import (
    compute_altman_z_score,
    compute_beginner_risk_simulation,
    compute_piotroski_f_score,
    compute_quant_multifactor,
    compute_quant_price_stats,
    compute_stock_defense_backtest,
)
from v22_research_terminal import build_v22_company_payload, render_v22_terminal_html
from insights_feed_engine import (
    ANALYST_REPORT_TOPICS,
    FUTURE_INDUSTRIES,
    analyze_mentions_and_3m_trend,
    fetch_future_industry_revisions,
    fetch_global_analyst_reports,
    fetch_guru_youtube_briefings,
)

for _mname in ("experts_engine", "free_data_providers", "leading_indicators", "market_insights", "dividend_engine", "decision_engine", "quant_engine", "v22_research_terminal", "insights_feed_engine"):
    _mobj = sys.modules.get(_mname)
    _mfile = getattr(_mobj, "__file__", None) if _mobj is not None else None
    if _mobj is not None and _mfile and os.path.exists(_mfile) and getattr(_mobj, "__agy_loaded_mtime__", None) is None:
        try:
            setattr(_mobj, "__agy_loaded_mtime__", os.path.getmtime(_mfile))
        except Exception:
            pass

st.set_page_config(
    page_title="글로벌 투자 대가 · 백테스트 종목 분석기",
    page_icon="📊",
    layout="wide",
)

# 모바일·태블릿·PC 공용 미니멀 클린 CSS (토스증권 톤)
st.html(
    """
    <style>
    html, body, [class*="st-"] {
        word-break: keep-all;
        overflow-wrap: break-word;
        -webkit-font-smoothing: antialiased;
    }

    .block-container {
        max-width: 1140px;
    }

    /* 데스크톱·태블릿 공통 폰트 비율 정리 (과도하게 큰 제목 축소) */
    h3 {
        font-size: 1.2rem !important;
        line-height: 1.35 !important;
    }
    h4 {
        font-size: 1.06rem !important;
        line-height: 1.35 !important;
    }
    h5 {
        font-size: 0.95rem !important;
        line-height: 1.35 !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.3rem !important;
        letter-spacing: -0.02em;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.82rem !important;
    }
    [data-testid="stMetricDelta"] {
        font-size: 0.78rem !important;
    }

    /* 숫자 정렬 균일화 (tabular-nums) */
    [data-testid="stMetricValue"],
    [data-testid="stMetricDelta"],
    [data-testid="stDataFrame"] {
        font-variant-numeric: tabular-nums;
    }

    /* 메트릭 라벨·보조텍스트 말줄임(...) 잘림 방지 */
    [data-testid="stMetricDelta"],
    [data-testid="stMetricDelta"] > div,
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] > div {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        line-height: 1.35 !important;
    }
    [data-testid="stMetricDelta"] svg {
        display: none;
    }
    [data-testid="stMetricValue"] {
        letter-spacing: -0.02em;
    }

    /* 카드 테두리: 그림자·회색배경·이중박스 느낌 제거, 얇고 깨끗한 헤어라인만 유지 */
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 16px !important;
        box-shadow: none !important;
        padding: 1.15rem 1.25rem !important;
    }
    [data-testid="stExpander"] {
        border-radius: 14px !important;
        box-shadow: none !important;
    }

    /* 차트 가로 넘침 방지 */
    [data-testid="stVegaLiteChart"],
    [data-testid="stArrowVegaLiteChart"] {
        max-width: 100% !important;
        overflow-x: auto !important;
    }

    /* 토스 스타일 깔끔한 밑줄 탭 (붉은 배경 제거) */
    .stTabs [data-baseweb="tab-list"] {
        gap: 1.25rem;
        background: transparent !important;
        padding: 0 !important;
        border-radius: 0 !important;
        border-bottom: 1px solid rgba(128, 128, 128, 0.18) !important;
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
        background: transparent !important;
        border-radius: 0 !important;
        padding: 0.65rem 0.15rem !important;
        font-size: 0.96rem !important;
        font-weight: 600 !important;
        opacity: 0.68;
    }
    .stTabs [data-baseweb="tab"][aria-selected="true"] {
        background: transparent !important;
        font-weight: 700 !important;
        opacity: 1;
    }
    .stTabs [data-baseweb="tab-highlight"] {
        height: 2.5px !important;
        border-radius: 2px !important;
    }

    @media (max-width: 768px) {
        .block-container {
            padding-top: 0.65rem !important;
            padding-left: 0.6rem !important;
            padding-right: 0.6rem !important;
            padding-bottom: 2.2rem !important;
        }
        [data-testid="stVerticalBlock"] {
            gap: 0.56rem !important;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 12px !important;
            padding: 0.72rem 0.76rem !important;
        }
        [data-testid="stExpander"] {
            border-radius: 12px !important;
        }
        [data-testid="stExpander"] summary p {
            font-size: 0.84rem !important;
            white-space: normal !important;
            line-height: 1.35 !important;
        }
        p, li, [data-testid="stMarkdownContainer"] {
            font-size: 0.86rem !important;
            line-height: 1.46 !important;
        }
        [data-testid="stCaptionContainer"],
        [data-testid="stCaptionContainer"] p {
            font-size: 0.74rem !important;
            line-height: 1.38 !important;
        }
        h3 {
            font-size: 1.02rem !important;
            line-height: 1.3 !important;
        }
        h4 {
            font-size: 0.94rem !important;
            line-height: 1.32 !important;
        }
        h5 {
            font-size: 0.86rem !important;
            line-height: 1.32 !important;
        }
        [data-testid="stMetricValue"],
        [data-testid="stMetricValue"] > div {
            font-size: 0.96rem !important;
            line-height: 1.24 !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: unset !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.72rem !important;
        }
        [data-testid="stMetricDelta"] {
            font-size: 0.69rem !important;
        }
        /* 모바일 서브 메뉴(segmented_control) 1줄 가로 스크롤 */
        [data-testid="stButtonGroup"] > div {
            flex-wrap: nowrap !important;
            overflow-x: auto !important;
            -webkit-overflow-scrolling: touch;
            scrollbar-width: none;
            max-width: 100%;
        }
        [data-testid="stButtonGroup"] > div::-webkit-scrollbar {
            display: none;
        }
        [data-testid="stButtonGroup"] button {
            white-space: nowrap !important;
            flex-shrink: 0 !important;
            min-height: 2.3rem !important;
            padding: 0.2rem 0.58rem !important;
            font-size: 0.78rem !important;
        }
        /* iOS Safari 입력창 자동 확대 방지 + 44px 터치 타겟 */
        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input {
            font-size: 16px !important;
            min-height: 2.6rem !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {
            min-height: 2.6rem !important;
            font-size: 0.82rem !important;
        }
        .stButton > button {
            min-height: 2.55rem !important;
            padding: 0.3rem 0.52rem !important;
            font-size: 0.80rem !important;
            line-height: 1.25 !important;
            white-space: normal !important;
            word-break: keep-all !important;
        }
        .stButton > button p {
            font-size: 0.80rem !important;
            line-height: 1.25 !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: unset !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.8rem;
        }
        .stTabs [data-baseweb="tab"] {
            font-size: 0.82rem !important;
            padding: 0.5rem 0.1rem !important;
            min-height: 2.5rem !important;
        }
        [data-testid="stDataFrame"] {
            font-size: 0.78rem !important;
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
    ("088980.KS", "맥쿼리인프라", ["맥쿼리인프라", "맥쿼리"]),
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
    ("VIG", "뱅가드 배당성장 ETF (VIG)", ["뱅가드배당성장"]),
    ("DGRO", "아이셰어즈 배당성장 ETF (DGRO)", ["디그로"]),
    ("JEPI", "JP모건 배당프리미엄 ETF (JEPI)", ["제피"]),
    ("JEPQ", "JP모건 나스닥배당 ETF (JEPQ)", ["제피큐"]),
    ("ABBV", "애브비 (AbbVie)", ["애브비", "ABBVIE"]),
    ("HD", "홈디포 (Home Depot)", ["홈디포", "HOMEDEPOT"]),
    ("MAIN", "메인스트리트캐피탈 (Main Street)", ["메인스트리트캐피탈", "메인스트리트"]),
    ("VZ", "버라이즌 (Verizon)", ["버라이즌", "VERIZON"]),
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


def _fmt_max_w(w: float, with_limit: bool = True) -> str:
    if w <= 0:
        return "0% (매수 보류)" if with_limit else "0%"
    num = f"{int(round(w))}%" if abs(w - round(w)) < 1e-6 else f"{w:.1f}%"
    return f"{num} 이하" if with_limit else num


def _is_leveraged_product(name: str, ticker: str) -> bool:
    txt = f"{name or ''} {ticker or ''}".upper()
    if re.search(r"\b(TQQQ|SQQQ|SOXL|SOXS|UPRO|SPXU|QLD|SSO|UVXY|SVXY|NVDL|NVDS|TSLL|TSLQ|AMDL|MSTU|CONL)\b", txt):
        return True
    return any(k in txt for k in ("레버리지", "인버스", "ETN", "2X", "3X", "DIREXION", "GRANITESHARES", "PROSHARES", "ULTRAPRO", "BEAR "))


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

    hist_long = pd.DataFrame()
    hist_1y = pd.DataFrame()
    for attempt in range(2):
        try:
            tk_obj = stock if attempt == 0 else _make_yf_ticker(ticker, fresh_cffi=True)
            h = tk_obj.history(period="6y")
            if not isinstance(h, pd.DataFrame) or h.empty:
                h = tk_obj.history(period="1y")
            if isinstance(h, pd.DataFrame) and not h.empty:
                if isinstance(h.columns, pd.MultiIndex):
                    h.columns = h.columns.get_level_values(0)
                hist_long = h
                hist_1y = h.tail(255)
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
    eps_trend = safe_df("eps_trend")
    eps_revisions = safe_df("eps_revisions")
    insider_transactions = safe_df("insider_transactions")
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
        "hist_long": hist_long,
        "dividends": divs,
        "rec_summary": rec_summary,
        "upgrades_downgrades": upgrades_downgrades,
        "earnings_history": earnings_hist,
        "earnings_dates": earnings_dates,
        "revenue_estimate": revenue_estimate,
        "earnings_estimate": earnings_estimate,
        "eps_trend": eps_trend,
        "eps_revisions": eps_revisions,
        "insider_transactions": insider_transactions,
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
            "hist_long": pd.DataFrame(),
            "dividends": pd.Series(dtype=float),
            "rec_summary": pd.DataFrame(),
            "upgrades_downgrades": pd.DataFrame(),
            "earnings_history": pd.DataFrame(),
            "earnings_dates": pd.DataFrame(),
            "revenue_estimate": pd.DataFrame(),
            "earnings_estimate": pd.DataFrame(),
            "eps_trend": pd.DataFrame(),
            "eps_revisions": pd.DataFrame(),
            "insider_transactions": pd.DataFrame(),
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

    # Beta 누락 시 1년 주가 일봉 vs 시장지수로 직접 계산 (클라우드 Yahoo 차단 대비)
    if info.get("beta") is None and not merged["hist_1y"].empty:
        est_b = estimate_beta_from_history(merged["hist_1y"], is_kr=bool(kr_code6))
        if est_b is not None:
            info["beta"] = est_b

    merged["info"] = info
    return merged, sources


@st.cache_data(ttl=600, show_spinner=False)
def get_cached_macro_weather() -> dict:
    return fetch_macro_weather()


@st.cache_data(ttl=600, show_spinner=False)
def get_cached_kr_supply_trend(code6: str) -> dict:
    return fetch_kr_supply_trend(code6)


@st.cache_data(ttl=300, show_spinner=False)
def get_cached_live_suggestions(query: str) -> list[dict]:
    return search_live_suggestions(query, KR_STOCK_CATALOG, GLOBAL_STOCK_ALIASES, limit=6)


def analyze_single_stock_for_compare(raw_q: str, use_ttm: bool) -> dict | None:
    """종목 비교 탭용 단일 종목 핵심 지표·24인 점수 요약 추출"""
    tk, kr_nm = resolve_user_query(raw_q)
    if not tk:
        return None
    kr6 = extract_kr_code6(tk)
    b = fetch_stock_bundle(tk)
    nb = fetch_naver_kr_bundle(kr6) if kr6 else None
    b, _ = enrich_bundle_with_free_apis(tk, b, kr6)
    inf = dict(b.get("info") or {})
    if not inf.get("shortName") and not inf.get("longName") and b["hist_1y"].empty and not (nb and nb.get("realtime_price")):
        return None
    m, tdf, _ = analyze_financials(b, naver_bundle=nb)
    ex_res = evaluate_all_experts(m, use_ttm=use_ttm)
    avg_sc = sum(r["score"] for r in ex_res) / len(ex_res) if ex_res else 0.0
    rk_list = [r["risk_score"] for r in ex_res if r.get("risk_score") is not None]
    avg_rk = sum(rk_list) / len(rk_list) if rk_list else None
    nf_df = nb["naver_finance_df"] if nb else pd.DataFrame()
    fc = build_3y_forecast(m, tdf, b.get("revenue_estimate"), b.get("earnings_estimate"), naver_finance_df=nf_df)
    fv = compute_fair_value_band(m, inf, forecast=fc, sector=inf.get("sector") or "", industry=inf.get("industry") or "")
    tc = compute_technical_signals(b["hist_1y"])
    disp = kr_nm or inf.get("krName") or (nb.get("kr_name") if nb else None) or inf.get("shortName") or tk
    return {
        "티커": tk,
        "종목명": disp,
        "현재가": format_price_val(m["price"], m["currency"]),
        "24인 평균": round(avg_sc, 1),
        "🛡️ 리스크 방어": round(avg_rk, 1) if avg_rk is not None else None,
        "자체 안전마진": f"{fv['margin_pct']:+.1f}%" if fv.get("ok") else "-",
        "향후 3년 매출": fc["rev_trend"]["label"].split(" (")[0] if fc.get("ok") else "-",
        "ROIC": format_pct(m["ttm_roic"] if use_ttm else m["avg_roic"]),
        "영업이익률": format_pct(m["ttm_opm"] if use_ttm else m["avg_opm"]),
        "PER": f"{m['pe']:.1f}배" if (m.get("pe") and m["pe"] > 0) else "-",
        "RSI(14)": f"{tc['rsi']:.1f}" if tc.get("ok") else "-",
    }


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


@st.cache_data(ttl=1800, show_spinner=False)
def get_cached_dividend_catalog_live(category: str) -> pd.DataFrame:
    return fetch_dividend_catalog_live(category)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_top100_dividend_board(market: str) -> pd.DataFrame:
    return fetch_top100_dividend_board(market)


def get_cached_top50_dividend_board(market: str) -> pd.DataFrame:
    return get_cached_top100_dividend_board(market).head(50).reset_index(drop=True)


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
    rd_s = extract_dated_series(fin, ["Research And Development"])
    ocf_s = extract_dated_series(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    capex_s = extract_dated_series(cf, ["Capital Expenditure", "Capital Expenditure Reported", "Purchase Of PPE"])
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
    q_rd_s = extract_dated_series(q_fin, ["Research And Development"])
    q_ocf_s = extract_dated_series(q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    q_capex_s = extract_dated_series(q_cf, ["Capital Expenditure", "Capital Expenditure Reported", "Purchase Of PPE"])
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
    ttm_rd, _ = calc_ttm_from_quarterly(q_rd_s)
    ttm_ocf, _ = calc_ttm_from_quarterly(q_ocf_s)
    ttm_capex, _ = calc_ttm_from_quarterly(q_capex_s)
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

    # 배당수익률: 정밀 교정 엔진 적용 (한국 네이버 공식 KRX 배당률 우선 · 미국 검증된 연환산 정기배당률 · ETF TTM)
    _sym_for_div = str(info.get("symbol") or "")
    _is_kr_div = bool(trade_ccy == "KRW" or re.search(r"\.(KS|KQ)$", _sym_for_div.upper()))
    _nav_div_info = info if _is_kr_div else None
    if _is_kr_div and naver_bundle and isinstance(naver_bundle, dict):
        # 네이버 integration 공식 배당수익률/DPS가 info에 없을 경우 보강
        if info.get("trailingAnnualDividendYield") is None and naver_bundle.get("dividend_yield"):
            _nav_div_info = dict(info, trailingAnnualDividendYield=float(naver_bundle["dividend_yield"]) / 100.0)
    _div_snap = compute_accurate_dividend_snapshot(
        ticker=_sym_for_div,
        price=price,
        yf_info=info,
        divs=divs,
        naver_info=_nav_div_info,
        is_kr=_is_kr_div,
    )
    div_yield_pct = _div_snap["div_yield_pct"]
    if div_yield_pct is not None:
        if _is_kr_div:
            div_source = "네이버·KRX 공식 배당수익률 기준"
        elif _div_snap["annual_dps"]:
            div_source = f"연환산 정기배당 ({_div_snap['annual_dps']:,.2f} {trade_ccy})"
        else:
            div_source = "최근 12개월 실제 배당 기준"
    else:
        div_source = "없음"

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

    capex_val = ttm_capex if ttm_capex is not None else (float(capex_s.iloc[-1]) if not capex_s.empty else None)
    capex_to_rev = None
    if capex_val is not None and pd.notna(capex_val) and ttm_rev and float(ttm_rev) > 0:
        cx_pct = abs(float(capex_val)) / float(ttm_rev) * 100.0
        if 0.0 <= cx_pct <= 200.0:
            capex_to_rev = round(cx_pct, 1)
    capex_to_ocf = None
    if capex_val is not None and pd.notna(capex_val) and ocf_val is not None and pd.notna(ocf_val) and float(ocf_val) > 0:
        cxo_pct = abs(float(capex_val)) / float(ocf_val) * 100.0
        if 0.0 <= cxo_pct <= 500.0:
            capex_to_ocf = round(cxo_pct, 1)

    rd_val = ttm_rd if ttm_rd is not None else (float(rd_s.iloc[-1]) if not rd_s.empty else None)
    rd_to_rev = None
    if rd_val is not None and pd.notna(rd_val) and ttm_rev and float(ttm_rev) > 0:
        rd_pct = abs(float(rd_val)) / float(ttm_rev) * 100.0
        if 0.0 <= rd_pct <= 200.0:
            rd_to_rev = round(rd_pct, 1)

    # 총주주환원율 (Shareholder Yield = 배당 + 순자사주매입, Boudoukh 2007 / Fama-French 2008)
    buyback_yield_pct = None
    shareholder_yield_pct = div_yield_pct
    if same_ccy and mcap and mcap > 0 and isinstance(cf, pd.DataFrame) and not cf.empty:
        bb_s = extract_dated_series(cf, ["Repurchase Of Capital Stock", "Common Stock Payments"])
        if not bb_s.empty:
            bb_amt = abs(float(bb_s.iloc[-1]))
            if bb_amt > 0:
                buyback_yield_pct = round((bb_amt / float(mcap)) * 100.0, 2)
                shareholder_yield_pct = round((float(div_yield_pct or 0.0) + buyback_yield_pct), 2)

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
        "buyback_yield_pct": buyback_yield_pct,
        "shareholder_yield_pct": shareholder_yield_pct,
        "div_source": div_source,
        "drawdown_52w": drawdown_52w,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "peg": peg,
        "interest_cov": interest_cov,
        "interest_cov_note": interest_cov_note,
        "net_debt_ebitda": net_debt_ebitda,
        "ocf_to_liab": ocf_to_liab,
        "ttm_capex": capex_val,
        "capex_to_rev": capex_to_rev,
        "capex_to_ocf": capex_to_ocf,
        "ttm_rd": rd_val,
        "rd_to_rev": rd_to_rev,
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
        "설비투자(CAPEX)/매출": format_pct(capex_to_rev),
        "연구개발비(R&D)/매출": format_pct(rd_to_rev),
        "시장 민감도(Beta)": f"{beta_val:.2f}" if beta_val is not None else "-",
        "배당수익률 산출 기준": div_source,
        "총주주환원율(배당+자사주매입)": f"{shareholder_yield_pct:.2f}%" if shareholder_yield_pct is not None else "-",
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
def evaluate_monopoly_power(
    m: dict,
    trend_df: pd.DataFrame | None = None,
    ticker: str = "",
    sector: str = "",
    industry: str = "",
) -> dict:
    """
    단일 호황기(TTM) 착시로 만점이 나오는 왜곡을 방지하는 6대 정량 경제적 해자(Moat) 100점 평가:
    - 수익성·자본효율 4대 축(65점): TTM 40% + 최근 3~4년 평균 60% 혼합
    - 불황 방어·마진 안정성(15점): OPM 최대 낙폭 · 무적자 방어 · FCF 흑자 유지
    - 시장 지배력·경쟁 강도(20점): 점유율 · 2위 격차 · 경쟁 구조(단독독점/과점/다자경쟁)
    """
    def _valid(v) -> float | None:
        if v is None or pd.isna(v):
            return None
        try:
            fv = float(v)
            return fv if math.isfinite(fv) else None
        except Exception:
            return None

    def _blend_metric(ttm_v, avg_v) -> tuple[float | None, str]:
        tv, av = _valid(ttm_v), _valid(avg_v)
        if tv is not None and av is not None:
            blended = 0.40 * tv + 0.60 * av
            if abs(tv - av) >= 5.0:
                return blended, f"보정 {blended:.1f}% (최근 {tv:.1f}% · 다년평균 {av:.1f}%)"
            return blended, format_pct(blended)
        val = tv if tv is not None else av
        return val, format_pct(val)

    def score_linear(val, low, high, max_pts):
        if val is None or pd.isna(val):
            return None
        clipped = min(max((float(val) - low) / (high - low), 0.0), 1.0)
        return round(clipped * max_pts, 1)

    gm, gm_lbl = _blend_metric(m.get("ttm_gm"), m.get("avg_gm"))
    opm, opm_lbl = _blend_metric(m.get("ttm_opm"), m.get("avg_opm"))
    roic, roic_lbl = _blend_metric(m.get("ttm_roic"), m.get("avg_roic"))
    fcfm, fcfm_lbl = _blend_metric(m.get("ttm_fcfm"), m.get("avg_fcfm"))

    cycle_gap = any(
        _valid(m.get(tk_k)) is not None
        and _valid(m.get(av_k)) is not None
        and abs(float(m[tk_k]) - float(m[av_k])) >= 12.0
        for tk_k, av_k in (("ttm_gm", "avg_gm"), ("ttm_opm", "avg_opm"), ("ttm_roic", "avg_roic"), ("ttm_fcfm", "avg_fcfm"))
    )
    cycle_adjusted_note = (
        "사이클 보정 적용: 최근 1년(TTM) 호황 수익성과 3~4년 평균 수익성 격차가 커 다년 평균(60%) 비중을 높여 거품을 제거했습니다."
        if cycle_gap
        else ""
    )

    comp_info = compute_competition_moat_score(ticker, m, sector=sector, industry=industry)

    # 불황 방어 · 마진 안정성 (15점)
    df_t = trend_df if (isinstance(trend_df, pd.DataFrame) and not trend_df.empty) else pd.DataFrame()
    opm_hist: list[float] = []
    if "영업이익률(%)" in df_t.columns:
        for x in df_t["영업이익률(%)"]:
            fx = _valid(x)
            if fx is not None:
                opm_hist.append(fx)
    ni_pos = int(m.get("ni_pos_cnt") or 0)
    ni_tot = int(m.get("ni_tot_cnt") or 0)
    fcf_pos = int(m.get("fcf_pos_cnt") or 0)
    fcf_tot = int(m.get("fcf_tot_cnt") or 0)

    res_pts = 0.0
    res_avail = False
    if len(opm_hist) >= 2:
        res_avail = True
        peak = opm_hist[0]
        max_dd = 0.0
        for v in opm_hist[1:]:
            if peak - v > max_dd:
                max_dd = peak - v
            if v > peak:
                peak = v
        mn_opm = min(opm_hist)
        dd_sc = 6.0 if max_dd <= 4.0 else (4.5 if max_dd <= 8.0 else (2.5 if max_dd <= 15.0 else 0.0))
        if (ni_tot > 0 and ni_pos < ni_tot) or mn_opm < 0:
            floor_sc = 0.5
        elif mn_opm >= 15.0:
            floor_sc = 5.0
        elif mn_opm >= 5.0:
            floor_sc = 3.5
        else:
            floor_sc = 2.0
        fcf_sc = round((fcf_pos / fcf_tot) * 4.0, 1) if fcf_tot > 0 else 2.0
        res_pts = round(min(dd_sc + floor_sc + fcf_sc, 15.0), 1)
        res_val_str = f"최대낙폭 -{max_dd:.1f}%p · 최저 {mn_opm:.1f}%"
        res_desc = (
            f"다년 OPM 변동폭(고점 대비 최대 -{max_dd:.1f}%p) · 순이익 흑자 {ni_pos}/{ni_tot} · FCF 흑자 {fcf_pos}/{fcf_tot}"
            if (ni_tot > 0 and fcf_tot > 0)
            else f"다년 OPM 고점 대비 최대 -{max_dd:.1f}%p · 최저 마진 {mn_opm:.1f}%"
        )
    elif ni_tot > 0:
        res_avail = True
        ni_ratio = ni_pos / ni_tot
        fcf_ratio = (fcf_pos / fcf_tot) if fcf_tot > 0 else 0.5
        res_pts = round((ni_ratio * 10.0) + (fcf_ratio * 5.0), 1)
        res_val_str = f"흑자 {ni_pos}/{ni_tot} · FCF {fcf_pos}/{fcf_tot}"
        res_desc = "연간 이익·현금흑자 연속성을 기준으로 경기 내성을 반영했습니다."
    else:
        res_val_str = "추세 부족"
        res_desc = "다년간 영업이익률 시계열이 부족합니다."

    items = []
    pairs = [
        ("가격결정력 (GPM · 다년 보정)", gm, gm_lbl, 20.0, 68.0, 18, "TTM(40%)과 다년평균(60%)을 결합해 일시적 단가 급등 착시를 걸러낸 가격결정력입니다."),
        ("수익 독점력 (OPM · 다년 보정)", opm, opm_lbl, 8.0, 42.0, 16, "경기 사이클 전반의 본업 영업이익률 수준을 측정합니다."),
        ("자본 진입장벽 (ROIC · 다년 보정)", roic, roic_lbl, 8.0, 32.0, 16, "투하자본 대비 초과수익을 지속적으로 내는 자본 진입장벽입니다."),
        ("현금 지배력 (FCF 마진 · 보정)", fcfm, fcfm_lbl, 5.0, 32.0, 15, "설비투자 이후 실제 현금으로 남는 잉여현금흐름 비율입니다."),
    ]
    earned, avail = 0.0, 0
    core_avail = 0
    for title, val, val_str, lo, hi, w, desc in pairs:
        sc = score_linear(val, lo, hi, w)
        if sc is not None:
            earned += sc
            avail += w
            core_avail += w
            pct_fill = round(sc / w * 100)
        else:
            pct_fill = 0
        items.append({
            "항목": title,
            "수치": val_str,
            "점수": f"{sc:g} / {w}" if sc is not None else f"- / {w}",
            "달성도": pct_fill,
            "해석": desc,
        })

    # 불황 방어 · 마진 안정성 (15점)
    if res_avail:
        earned += res_pts
        avail += 15
        res_fill = round((res_pts / 15.0) * 100)
    else:
        res_fill = 0
    items.append({
        "항목": "불황 방어 · 마진 안정성",
        "수치": res_val_str,
        "점수": f"{res_pts:g} / 15" if res_avail else "- / 15",
        "달성도": res_fill,
        "해석": res_desc,
    })

    # 시장 지배력 · 경쟁 강도 (20점)
    c_sc = float(comp_info["score"])
    earned += c_sc
    avail += 20
    items.append({
        "항목": "시장 지배력 · 경쟁 강도",
        "수치": comp_info["value_str"],
        "점수": f"{c_sc:g} / 20",
        "달성도": comp_info["pct_fill"],
        "해석": comp_info["desc"],
    })

    # 은행·보험 등 금융업은 GPM/OPM/ROIC/FCF 마진 개념이 없어 0점 왜곡 방지 -> ROE·순이익률·흑자안정성·금융입지로 평가
    si = f"{sector} {industry}".lower()
    is_bank_sector = any(k in si for k in ("bank", "insurance", "은행", "보험", "증권"))
    if core_avail < 30 or (is_bank_sector and core_avail < 40):
        roe_v, roe_lbl = _blend_metric(m.get("ttm_roe"), m.get("avg_roe"))
        ttm_ni = m.get("ttm_ni")
        ttm_rev = m.get("ttm_rev")
        nm_v = (float(ttm_ni) / float(ttm_rev) * 100.0) if (ttm_ni is not None and ttm_rev and float(ttm_rev) > 0) else None
        streak_pct = (ni_pos / ni_tot * 100.0) if ni_tot > 0 else None

        fin_pairs = [
            ("자본수익력 (ROE · 다년 보정)", roe_v, roe_lbl, 5.0, 15.0, 30, "금융·특수업종은 자기자본이익률(ROE) 10% 이상 유지 여부가 핵심 경쟁력입니다."),
            ("순이익 마진 (순이익/매출)", nm_v, format_pct(nm_v), 8.0, 32.0, 25, "대손충당금·이자비용을 감당하고 남는 최종 순이익률로 과점 수익성을 측정합니다."),
            ("실적 방어력 (연속 흑자율)", streak_pct, f"{ni_pos}/{ni_tot}개 기간" if ni_tot > 0 else "-", 50.0, 100.0, 25, "경기·금리 변동 속에서도 적자 없이 이익을 지킨 안정성입니다."),
        ]
        items, earned, avail = [], 0.0, 0
        for title, val, val_str, lo, hi, w, desc in fin_pairs:
            sc = score_linear(val, lo, hi, w)
            if sc is not None:
                earned += sc
                avail += w
                pct_fill = round(sc / w * 100)
            else:
                pct_fill = 0
            items.append({
                "항목": title,
                "수치": val_str,
                "점수": f"{sc:g} / {w}" if sc is not None else f"- / {w}",
                "달성도": pct_fill,
                "해석": desc,
            })
        earned += c_sc
        avail += 20
        items.append({
            "항목": "시장 지배력 · 경쟁 강도",
            "수치": comp_info["value_str"],
            "점수": f"{c_sc:g} / 20",
            "달성도": comp_info["pct_fill"],
            "해석": comp_info["desc"],
        })

    total = round((earned / avail) * 100) if avail >= 40 else 0
    if total >= 82:
        grade, summary = "👑 초강력 독과점 / Wide Moat", "압도적 시장 지배력과 불황에서도 꺾이지 않는 마진·자본효율을 갖춘 최상위 해자 기업입니다."
    elif total >= 60:
        grade, summary = "🛡️ 우위 해자 / Strong Moat", "경쟁 우위와 수익성은 우수하나 과점 경쟁·업황 변동성이나 설비투자 사이클을 함께 고려한 점수입니다."
    elif total >= 40:
        grade, summary = "⚖️ 제한적 해자 / Narrow Moat", "일정 수준의 경쟁력은 있으나 경쟁 강도가 높거나 업황 사이클에 따라 수익성이 크게 출렁입니다."
    else:
        grade, summary = "⚔️ 치열한 경쟁 / No Moat", "가격결정력이 약하거나 대규모 설비·원가 경쟁에 노출된 구조입니다."

    return {
        "score": total,
        "coverage": avail,
        "grade": grade,
        "summary": summary,
        "items": items,
        "comp_info": comp_info,
        "cycle_adjusted_note": cycle_adjusted_note,
    }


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
    beta = m.get("beta") if m.get("beta") is not None else info.get("beta")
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
            st.metric("종합 점수", f"{res['score']}점 / 100점")
            st.metric("🛡️ 리스크 방어", risk_val)
            st.metric("데이터 반영률", f"{res['coverage']}%")
            st.metric("항목 분포", res["summary_badges"])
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

    _gap()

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
    df["MA200"] = df["Close"].rolling(200).mean()
    df = df.reset_index()
    date_col = df.columns[0]
    df["날짜"] = pd.to_datetime(df[date_col]).dt.tz_localize(None)

    melted = df.melt(id_vars=["날짜"], value_vars=["Close", "MA20", "MA60", "MA200"], var_name="구분", value_name="가격").dropna()
    name_map = {"Close": "종가", "MA20": "20일선", "MA60": "60일선", "MA200": "200일선"}
    melted["구분"] = melted["구분"].map(name_map)

    return (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.2)
        .encode(
            x=alt.X("날짜:T", title=None),
            y=alt.Y("가격:Q", title=f"주가 ({currency})", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "구분:N",
                sort=["종가", "20일선", "60일선", "200일선"],
                scale=alt.Scale(domain=["종가", "20일선", "60일선", "200일선"], range=["#2563EB", "#F59E0B", "#10B981", "#8B5CF6"]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("구분:N", title="선"),
                alt.Tooltip("가격:Q", title="가격", format=",.2f"),
            ],
        )
        .properties(title="최근 1년 주가 및 20·60·200일 이동평균선", height=290)
    )


def make_kr_supply_chart(supply_df: pd.DataFrame):
    if supply_df is None or supply_df.empty:
        return None
    melted = supply_df.melt(id_vars=["날짜"], value_vars=["외국인(주)", "기관(주)"], var_name="주체", value_name="순매수(주)")
    melted["날짜_짧게"] = melted["날짜"].astype(str).str.slice(5)
    order = list(supply_df["날짜"].astype(str).str.slice(5))
    zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#94A3B8", strokeDash=[4, 4]).encode(y="y:Q")
    bars = (
        alt.Chart(melted)
        .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X("날짜_짧게:N", sort=order, title=None, axis=alt.Axis(labelAngle=-35, labelFontSize=10)),
            xOffset=alt.XOffset("주체:N"),
            y=alt.Y("순매수(주):Q", title="순매수 수량(주)"),
            color=alt.Color("주체:N", scale=alt.Scale(domain=["외국인(주)", "기관(주)"], range=["#2563EB", "#F59E0B"]), legend=alt.Legend(orient="top", title=None)),
            tooltip=[
                alt.Tooltip("날짜:N", title="날짜"),
                alt.Tooltip("주체:N", title="수급 주체"),
                alt.Tooltip("순매수(주):Q", title="순매수", format="+,d"),
            ],
        )
    )
    return (bars + zero_rule).properties(title="최근 외국인 · 기관 일별 순매수 추이", height=260)


def make_quant_factor_chart(factor_df: pd.DataFrame):
    if factor_df is None or factor_df.empty:
        return None
    sub = factor_df.copy()
    sub["구분색"] = sub["점수"].apply(lambda x: "우수(70↑)" if x >= 70 else ("보통(45~70)" if x >= 45 else "미흡(45↓)"))
    sub["라벨"] = sub["점수"].apply(lambda x: f"{float(x):.1f}")
    order = list(sub["팩터"])
    base = alt.Chart(sub).encode(
        y=alt.Y("팩터:N", sort=order, title=None, axis=alt.Axis(labelLimit=130, labelFontSize=12)),
        x=alt.X("점수:Q", title="퀀트 팩터 점수 (0~100)", scale=alt.Scale(domain=[0, 108])),
        color=alt.Color(
            "구분색:N",
            scale=alt.Scale(domain=["우수(70↑)", "보통(45~70)", "미흡(45↓)"], range=["#10B981", "#F59E0B", "#EF4444"]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("팩터:N", title="팩터"),
            alt.Tooltip("점수:Q", title="점수", format=".1f"),
            alt.Tooltip("설명:N", title="구성 지표"),
        ],
    )
    bars = base.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=22)
    labels = base.mark_text(align="left", dx=6, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    return (bars + labels).properties(title="6대 팩터 퀀트 스코어 프로파일", height=245)


def make_underwater_dd_chart(dd_df: pd.DataFrame):
    if dd_df is None or dd_df.empty:
        return None
    return (
        alt.Chart(dd_df)
        .mark_area(color="#EF4444", opacity=0.35, line={"color": "#DC2626", "strokeWidth": 1.8})
        .encode(
            x=alt.X("날짜:T", title=None),
            y=alt.Y("낙폭(%):Q", title="고점 대비 낙폭 (%)"),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("낙폭(%):Q", title="낙폭(%)", format=".1f"),
            ],
        )
        .properties(title="최근 1년 최대낙폭(MDD) 수중(Underwater) 추이", height=230)
    )


def make_backtest_chart(bt_df: pd.DataFrame):
    if bt_df is None or bt_df.empty:
        return None
    melted = bt_df.melt(
        id_vars=["날짜"],
        value_vars=[c for c in ["퀀트추세전략", "중기추세전략(60/120)", "단순보유(Buy&Hold)"] if c in bt_df.columns],
        var_name="전략",
        value_name="누적수익률(%)",
    )
    zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#94A3B8", strokeDash=[4, 4]).encode(y="y:Q")
    lines = (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.3)
        .encode(
            x=alt.X("날짜:T", title=None),
            y=alt.Y("누적수익률(%):Q", title="누적 수익률 (%)"),
            color=alt.Color(
                "전략:N",
                scale=alt.Scale(
                    domain=["퀀트추세전략", "중기추세전략(60/120)", "단순보유(Buy&Hold)"],
                    range=["#2563EB", "#10B981", "#94A3B8"],
                ),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("전략:N", title="전략"),
                alt.Tooltip("누적수익률(%):Q", title="수익률(%)", format="+.1f"),
            ],
        )
    )
    return (lines + zero_rule).properties(title="최근 1년 퀀트 추세 전략 vs 단순 보유 누적 수익률 (%)", height=260)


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


def make_moat_margin_trend_chart(trend_df: pd.DataFrame, is_bank: bool = False):
    """경제적 해자 지속성 확인용 다년간 마진 · 자본효율(ROE/ROIC) 추이 차트"""
    if trend_df is None or not isinstance(trend_df, pd.DataFrame) or trend_df.empty or "기간" not in trend_df.columns:
        return None
    cand_cols = ["순이익률(%)", "ROE(%)"] if is_bank else ["매출총이익률(%)", "영업이익률(%)", "ROIC(%)"]
    cols = [c for c in cand_cols if c in trend_df.columns and trend_df[c].notna().sum() >= 2]
    if not cols or len(trend_df) < 2:
        return None

    sub = trend_df[["기간"] + cols].copy()
    order = list(sub["기간"])
    melted = sub.melt(id_vars=["기간"], value_vars=cols, var_name="지표", value_name="비율(%)").dropna()
    if melted.empty:
        return None

    color_map = {
        "매출총이익률(%)": "#2563EB",
        "영업이익률(%)": "#10B981",
        "ROIC(%)": "#F59E0B",
        "순이익률(%)": "#2563EB",
        "ROE(%)": "#10B981",
    }
    active_colors = [color_map.get(c, "#64748B") for c in cols]
    return (
        alt.Chart(melted)
        .mark_line(point=True, strokeWidth=2.5)
        .encode(
            x=alt.X("기간:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("비율(%):Q", title="비율 (%)"),
            color=alt.Color("지표:N", scale=alt.Scale(domain=cols, range=active_colors), legend=alt.Legend(orient="top", title=None)),
            tooltip=[
                alt.Tooltip("기간:N", title="기간"),
                alt.Tooltip("지표:N", title="지표"),
                alt.Tooltip("비율(%):Q", title="수치", format=".1f"),
            ],
        )
        .properties(title="해자 지속성: 연도별 수익성 · 자본효율 방어 추이", height=255)
    )


def make_dividend_history_chart(annual_df: pd.DataFrame, currency: str):
    """연도별 주당 배당금(DPS) 성장 추이 막대 차트"""
    if annual_df is None or not isinstance(annual_df, pd.DataFrame) or annual_df.empty:
        return None
    sub = annual_df[annual_df["연간배당금_숫자"].notna()].copy()
    if sub.empty:
        return None
    c = (currency or "USD").upper()
    sub["라벨"] = sub["연간배당금_숫자"].apply(
        lambda x: f"{float(x):,.0f}" if c == "KRW" else (f"${float(x):.2f}" if float(x) >= 0.1 else f"${float(x):.3f}")
    )
    sub["구분색"] = sub["비고"].apply(lambda x: "올해 진행중" if "진행중" in str(x) else "연간 지급액")
    order = list(sub["연도"])
    y_max = float(sub["연간배당금_숫자"].max())
    base = alt.Chart(sub).encode(
        x=alt.X("연도:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("연간배당금_숫자:Q", title=f"연간 주당 배당금 ({c})", scale=alt.Scale(domain=[0, max(y_max * 1.18, 0.01)])),
        color=alt.Color(
            "구분색:N",
            scale=alt.Scale(domain=["연간 지급액", "올해 진행중"], range=["#10B981", "#94A3B8"]),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=[
            alt.Tooltip("연도:N", title="연도"),
            alt.Tooltip("라벨:N", title="연간 주당배당금"),
            alt.Tooltip("지급횟수:N", title="지급횟수"),
            alt.Tooltip("비고:N", title="상태"),
        ],
    )
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=26)
    labels = base.mark_text(dy=-8, fontSize=11, fontWeight="bold").encode(text="라벨:N")
    return (bars + labels).properties(title=f"연도별 주당 배당금(DPS) 성장 추이 ({c})", height=265)


def make_dividend_sim_chart(proj_df: pd.DataFrame):
    """내 투자금 기준 1~10년차 예상 연간 배당금(만 원) 성장 차트"""
    if proj_df is None or not isinstance(proj_df, pd.DataFrame) or proj_df.empty:
        return None
    sub = proj_df.copy()
    sub["라벨"] = sub["예상 연간 배당금(만 원)"].apply(lambda x: f"{float(x):,.1f}만")
    order = list(sub["연차"])
    y_max = float(sub["예상 연간 배당금(만 원)"].max())
    base = alt.Chart(sub).encode(
        x=alt.X("연차:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("예상 연간 배당금(만 원):Q", title="예상 연간 배당금 (만 원)", scale=alt.Scale(domain=[0, max(y_max * 1.2, 1.0)])),
        tooltip=[
            alt.Tooltip("연차:N", title="보유 기간"),
            alt.Tooltip("예상 연간 배당금(만 원):Q", title="연간 배당금(만 원)", format=",.1f"),
            alt.Tooltip("월 환산(만 원):Q", title="월 환산(만 원)", format=",.2f"),
            alt.Tooltip("원금 대비 배당률(YOC %):Q", title="원금 대비 배당률(YOC %)", format=".2f"),
        ],
    )
    bars = base.mark_bar(color="#2563EB", cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=24)
    labels = base.mark_text(dy=-8, fontSize=10, fontWeight="bold").encode(text="라벨:N")
    return (bars + labels).properties(title="1~10년 보유 시 예상 연간 배당금 성장 추이 (배당 재투자 제외 보수 추정)", height=235)


def _render_dividend_simulator_body(ticker: str, display_name: str, div_yield_pct: float, eff_cagr: float | None):
    c_in1, c_in2 = st.columns([1.4, 1.0], vertical_alignment="bottom")
    with c_in1:
        inv_man = st.number_input(
            "투자 금액 (만 원)",
            min_value=100,
            max_value=100000,
            value=1000,
            step=100,
            key=f"div_sim_inv_{ticker}",
        )
    with c_in2:
        after_tax = st.toggle(
            "배당소득세 15.4% 차감 (세후 실수령 기준)",
            value=True,
            key=f"div_sim_tax_{ticker}",
        )

    sim = simulate_dividend_growth(
        invest_manwon=float(inv_man),
        div_yield_pct=float(div_yield_pct),
        div_cagr_pct=eff_cagr,
        after_tax=bool(after_tax),
    )
    tax_lbl = "세후 실수령" if sim["after_tax"] else "세전"
    if hasattr(st, "grid"):
        with st.grid(4, min_column_width=145, gap="small"):
            st.metric(
                f"1년차 예상 배당 ({tax_lbl})",
                f"연 {sim['y1_annual']:,.1f}만 원",
                f"월 약 {sim['y1_monthly']:,.2f}만 원",
                delta_color="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "5년차 예상 연 배당금",
                f"연 {sim['y5_annual']:,.1f}만 원",
                f"원금 대비 배당률(YOC) {sim['y5_yoc']:.2f}%",
                delta_color="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "10년차 예상 연 배당금",
                f"연 {sim['y10_annual']:,.1f}만 원",
                f"원금 대비 배당률(YOC) {sim['y10_yoc']:.2f}%",
                delta_color="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "10년 누적 예상 배당 합계",
                f"총 {sim['cum_10y']:,.1f}만 원",
                f"투자금의 {sim['cum_10y'] / sim['invest_manwon'] * 100.0:.1f}% 현금 회수",
                delta_color="off",
                border=True,
                height="stretch",
            )
    else:
        s1, s2, s3, s4 = st.columns(4)
        s1.metric(f"1년차 ({tax_lbl})", f"{sim['y1_annual']:,.1f}만 원")
        s2.metric("5년차 연 배당", f"{sim['y5_annual']:,.1f}만 원")
        s3.metric("10년차 연 배당", f"{sim['y10_annual']:,.1f}만 원")
        s4.metric("10년 누적 배당", f"{sim['cum_10y']:,.1f}만 원")

    c_sim = make_dividend_sim_chart(sim["proj_df"])
    if c_sim is not None:
        st.altair_chart(c_sim, width="stretch")

    cap_note = " (과장 방지를 위해 연 12% 상한 적용)" if sim["was_capped"] else ""
    st.caption(
        f"※ {display_name} 현재 배당수익률 `{div_yield_pct:.2f}%` · 적용 배당성장률 `연 {sim['used_growth_pct']:.1f}%`{cap_note} 기준. "
        "실제 미래 배당금·주가·환율 변동에 따라 달라질 수 있으며 배당 재투자(DRIP) 복리 효과는 포함하지 않은 보수적 계산입니다."
    )


if hasattr(st, "fragment"):
    render_dividend_simulator = st.fragment(_render_dividend_simulator_body)
else:
    render_dividend_simulator = _render_dividend_simulator_body


def _render_top100_dividend_board_body(auto_load: bool = True):
    st.markdown("#### 미국 TOP 100 · 한국 TOP 50 배당주")

    mkt_opts = ["🇺🇸 미국 TOP 100", "🇰🇷 한국 TOP 50"]
    if st.session_state.get("top100_div_market_sel") not in mkt_opts:
        prev_sel = str(st.session_state.get("top100_div_market_sel") or "")
        st.session_state["top100_div_market_sel"] = mkt_opts[1] if ("국내" in prev_sel or "한국" in prev_sel) else mkt_opts[0]
    if hasattr(st, "segmented_control"):
        sel_mkt_lbl = st.segmented_control(
            "시장 선택",
            mkt_opts,
            key="top100_div_market_sel",
            label_visibility="collapsed",
        )
    else:
        sel_mkt_lbl = st.radio(
            "시장 선택",
            mkt_opts,
            horizontal=True,
            key="top100_div_market_sel",
            label_visibility="collapsed",
        )
    if not sel_mkt_lbl:
        sel_mkt_lbl = mkt_opts[0]

    mkt_code = "KR" if ("한국" in sel_mkt_lbl or "국내" in sel_mkt_lbl) else "US"
    base_items = TOP50_KR_DIVIDEND if mkt_code == "KR" else TOP100_US_DIVIDEND
    tot_n = len(base_items)
    state_loaded_key = f"top100_div_loaded_{mkt_code}"

    should_load = bool(auto_load or st.session_state.get(state_loaded_key))

    top_l, top_r = st.columns([3.5, 1.3], vertical_alignment="center")
    with top_l:
        st.caption(
            "한국은 네이버·KRX 공식 배당률, 미국은 연환산 정기배당률 기준입니다. "
            "원하는 종목을 누르면 바로 배당 상세 분석으로 이동합니다."
        )
    with top_r:
        btn_lbl = "새로고침" if should_load else f"{tot_n}종목 불러오기"
        if st.button(btn_lbl, key=f"btn_load_top100_{mkt_code}", type="primary" if not should_load else "secondary", width="stretch"):
            if should_load:
                get_cached_top100_dividend_board.clear()
            st.session_state[state_loaded_key] = True
            should_load = True

    if should_load:
        with st.spinner(f"{sel_mkt_lbl} 실시간 배당률·배당성장률·현금안전도를 불러오는 중..."):
            raw_df = get_cached_top100_dividend_board(mkt_code)

        if raw_df is None or raw_df.empty:
            st.warning("실시간 데이터를 일시적으로 불러오지 못했습니다. 우측 '새로고침' 버튼으로 다시 시도해 주세요.")
            return

        # 상단 4대 요약 KPI (모바일 2×2 자동 정렬)
        valid_y = raw_df[raw_df["_yield"] > 0]
        valid_g = raw_df[raw_df["_growth"] > -500]
        green_cnt = int((raw_df["안전등급"] == "🟢 우량").sum())
        avg_y = float(valid_y["_yield"].mean()) if not valid_y.empty else 0.0
        top_y_row = valid_y.sort_values("_yield", ascending=False).iloc[0] if not valid_y.empty else None
        avg_g = float(valid_g["_growth"].mean()) if not valid_g.empty else 0.0
        top_g_row = valid_g.sort_values("_growth", ascending=False).iloc[0] if not valid_g.empty else None
        cash_safe_cnt = int((raw_df["_cash_grade"] >= 3).sum())

        with st.container(border=True):
            if hasattr(st, "grid"):
                with st.grid(4, min_column_width=142, gap="small"):
                    st.metric(
                        "조회 배당주",
                        f"{len(raw_df)}종목",
                        f"우량 {green_cnt}개 · 현금안전 {cash_safe_cnt}개",
                        delta_color="off",
                    )
                    st.metric(
                        f"TOP {tot_n} 평균 배당률",
                        f"{avg_y:.2f}%",
                        f"최고: {top_y_row['종목']} ({top_y_row['배당률']})" if top_y_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(
                        "평균 5년 배당성장률",
                        f"{avg_g:+.1f}%",
                        f"최고: {top_g_row['종목']} ({top_g_row['배당성장률(5년)']})" if top_g_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(
                        "월·분기 배당 비중",
                        f"{int((raw_df['_freq_n'] >= 4).sum())} / {len(raw_df)}개",
                        f"월배당 {int((raw_df['_freq_n'] >= 12).sum())}개 · 분기 {int((raw_df['_freq_n'] == 4).sum())}개",
                        delta_color="off",
                    )
            else:
                k1, k2, k3, k4 = st.columns(4)
                k1.metric("조회 종목", f"{len(raw_df)}개")
                k2.metric("평균 배당률", f"{avg_y:.2f}%")
                k3.metric("평균 5년 성장률", f"{avg_g:+.1f}%")
                k4.metric("현금안전", f"{cash_safe_cnt}개")

        # 보기 방식 전환 (모바일 카드 / 표 보기) + 필터·정렬
        view_mode = _seg_choice("표시 방식", ["📊 표 보기 (종목 고정)", "📱 모바일 카드 보기"], key=f"top_div_view_{mkt_code}")

        f1, f2, f3 = st.columns([1.45, 1.45, 1.1])
        all_flt_lbl = f"전체 {tot_n}종목 보기"
        with f1:
            flt_mode = st.selectbox(
                "배당주 필터",
                [
                    all_flt_lbl,
                    "🟢 배당 안전등급(우량)만",
                    "🟢 현금 초안전·안전만",
                    "💰 고배당주 (배당률 4% 이상)",
                    "🌱 배당성장주 (5년 연 5% 이상)",
                    "📅 월배당 · 분기배당만",
                ],
                key=f"top100_flt_{mkt_code}",
            )
        with f2:
            sort_mode = st.selectbox(
                "정렬 기준",
                [
                    "배당률 높은 순",
                    "5년 배당성장률 높은 순",
                    "배당+성장(차우더) 높은 순",
                    "현금안전도 높은 순",
                    "시가총액 큰 순",
                    "영업이익률 높은 순",
                ],
                key=f"top100_sort_{mkt_code}",
            )
        with f3:
            kw_flt = st.text_input(
                "종목 · 섹터 검색",
                value="",
                placeholder="예: 금융, 리츠, 코카, 삼성...",
                key=f"top100_kw_{mkt_code}",
            )

        view_df = raw_df.copy()
        if flt_mode == "🟢 배당 안전등급(우량)만":
            view_df = view_df[view_df["안전등급"] == "🟢 우량"]
        elif flt_mode == "🟢 현금 초안전·안전만":
            view_df = view_df[view_df["_cash_grade"] >= 3]
        elif flt_mode == "💰 고배당주 (배당률 4% 이상)":
            view_df = view_df[view_df["_yield"] >= 4.0]
        elif flt_mode == "🌱 배당성장주 (5년 연 5% 이상)":
            view_df = view_df[view_df["_growth"] >= 5.0]
        elif flt_mode == "📅 월배당 · 분기배당만":
            view_df = view_df[view_df["_freq_n"] >= 4]

        if kw_flt.strip():
            kw_lo = kw_flt.strip().lower()
            mask_kw = (
                view_df["종목"].astype(str).str.lower().str.contains(kw_lo, na=False)
                | view_df["티커"].astype(str).str.lower().str.contains(kw_lo, na=False)
                | view_df["섹터"].astype(str).str.lower().str.contains(kw_lo, na=False)
                | view_df["배당유형"].astype(str).str.lower().str.contains(kw_lo, na=False)
            )
            view_df = view_df[mask_kw]

        sort_col_map = {
            "배당률 높은 순": "_yield_num" if "_yield_num" in view_df.columns else "_yield",
            "5년 배당성장률 높은 순": "_growth_num" if "_growth_num" in view_df.columns else "_growth",
            "배당+성장(차우더) 높은 순": "_chowder_num" if "_chowder_num" in view_df.columns else "_chowder",
            "현금안전도 높은 순": "_cash_grade",
            "시가총액 큰 순": "_mcap_unit" if "_mcap_unit" in view_df.columns else "_mcap",
            "영업이익률 높은 순": "_opm_num" if "_opm_num" in view_df.columns else "_opm",
        }
        s_col = sort_col_map.get(sort_mode, "_yield_num" if "_yield_num" in view_df.columns else "_yield")
        if s_col == "_cash_grade":
            view_df = view_df.sort_values(["_cash_grade", "_cash"], ascending=[False, False], na_position="last")
        elif s_col in view_df.columns:
            view_df = view_df.sort_values(s_col, ascending=False, na_position="last")

        view_df = view_df.reset_index(drop=True)
        view_df.insert(0, "순위", [f"{i + 1}위" for i in range(len(view_df))])

        # 실시간 원/달러 환율로 시가총액을 한국 원화(조 원)로 통일 환산
        _fx_macro = get_cached_macro_weather()
        usdkrw_rate = float(_fx_macro.get("usdkrw") or 1400.0)
        _raw_mcap_s = pd.to_numeric(view_df["_mcap"], errors="coerce")
        _raw_mcap_s = _raw_mcap_s.where(_raw_mcap_s > 0, other=float("nan"))
        mcap_krw_tril = (_raw_mcap_s / 1e12) if mkt_code == "KR" else ((_raw_mcap_s * usdkrw_rate) / 1e12)
        mcap_krw_tril = mcap_krw_tril.round(2)

        if view_mode == "📱 모바일 카드 보기":
            page_size = 20
            total_pages = max((len(view_df) - 1) // page_size + 1, 1)
            page_opts = [f"{p * page_size + 1}~{min((p + 1) * page_size, len(view_df))}위" for p in range(total_pages)]
            sel_page = st.selectbox("구간 선택", page_opts, key=f"mob_div_page_{mkt_code}") if total_pages > 1 else page_opts[0]
            p_idx_num = page_opts.index(sel_page) if sel_page in page_opts else 0
            page_df = view_df.iloc[p_idx_num * page_size : (p_idx_num + 1) * page_size]

            for r_i, crow in page_df.iterrows():
                m_tr = mcap_krw_tril.loc[r_i]
                mcap_disp_krw = f"{m_tr:,.1f}조원" if pd.notna(m_tr) else str(crow["시가총액"])
                with st.container(border=True):
                    c_top1, c_top2 = st.columns([3.2, 1.1], vertical_alignment="center")
                    with c_top1:
                        st.markdown(
                            f"**{crow['순위']} · {crow['종목']}** &nbsp; `{crow['안전등급']}`  \n"
                            f"<span style='font-size:0.82rem; opacity:0.68;'>{crow['배당유형']} · {crow['배당횟수']} · 시총 {mcap_disp_krw}</span>",
                            unsafe_allow_html=True,
                        )
                    with c_top2:
                        if st.button("분석", key=f"mob_pick_{mkt_code}_{crow['티커']}", width="stretch"):
                            _on_pick_suggestion(str(crow["티커"]), str(crow["종목"]))
                            if "main_analysis_tabs" in st.session_state:
                                st.session_state["main_analysis_tabs"] = "배당"
                                st.session_state["div_sub_view"] = "현재 종목 배당"
                            _rerun_full_app()
                    if hasattr(st, "grid"):
                        with st.grid(4, min_column_width=130, gap="xsmall"):
                            st.metric("배당률", str(crow["배당률"]), str(crow["현재가"]), delta_color="off")
                            st.metric("5년 성장", str(crow["배당성장률(5년)"]), str(crow["배당+성장(차우더)"]), delta_color="off")
                            st.metric("시가총액", mcap_disp_krw, f"영업이익률 {crow['영업이익률']}", delta_color="off")
                            st.metric("현금안전도", str(crow["현금안전도"]).split(" (")[0], str(crow["현금보유(차입대비)"]), delta_color="off")
                    else:
                        m1, m2 = st.columns(2)
                        m1.metric("배당률", str(crow["배당률"]))
                        m2.metric("5년 성장", str(crow["배당성장률(5년)"]))
        else:
            def _num_series(col_name: str, fallback_col: str | None = None, neg_sentinel: float | None = None) -> pd.Series:
                if col_name in view_df.columns:
                    return pd.to_numeric(view_df[col_name], errors="coerce")
                if fallback_col and fallback_col in view_df.columns:
                    s = pd.to_numeric(view_df[fallback_col], errors="coerce")
                    if neg_sentinel is not None:
                        s = s.where(s > neg_sentinel, other=float("nan"))
                    return s
                return pd.Series([float("nan")] * len(view_df), index=view_df.index)

            tbl_df = pd.DataFrame(
                {
                    "종목": view_df["종목"],
                    "배당률": _num_series("_yield_num", "_yield", -0.5),
                    "배당성장률(5년)": _num_series("_growth_num", "_growth", -500.0),
                    "시가총액(조원)": mcap_krw_tril,
                    "영업이익률": _num_series("_opm_num", "_opm", -500.0),
                    "안전등급": view_df["안전등급"],
                    "배당횟수": pd.to_numeric(view_df["_freq_n"], errors="coerce"),
                    "현금안전도": view_df["현금안전도"],
                    "배당성향": _num_series("_payout_num"),
                    "연속배당": _num_series("_streak_num"),
                    "배당+성장(차우더)": _num_series("_chowder_num", "_chowder", -500.0),
                    "현금보유(차입대비)": view_df["현금보유(차입대비)"],
                    "현재가": _num_series("_price_num"),
                    "PER": _num_series("_pe_num"),
                    "순위": list(range(1, len(view_df) + 1)),
                },
                index=view_df.index,
            )
            fx_note = f" · 시가총액은 실시간 환율({usdkrw_rate:,.0f}원/$) 기준 원화 환산" if mkt_code == "US" else ""
            st.caption(
                f"{len(view_df)}종목 표시 중{fx_note} · 모든 숫자 컬럼은 오름차순·내림차순 정확히 정렬되며, 행 클릭 시 바로 분석합니다."
            )
            nonce_key = f"top100_df_nonce_{mkt_code}"
            df_nonce = int(st.session_state.get(nonce_key, 0))
            df_ev = None
            col_cfg = None
            if hasattr(st, "column_config"):
                cc = st.column_config
                col_cfg = {
                    "종목": cc.TextColumn("종목", pinned=True, width=188),
                    "배당률": cc.NumberColumn("배당률", format="%.2f%%", width=88),
                    "배당성장률(5년)": cc.NumberColumn("5년 성장률", format="%+.1f%%", width=102),
                    "시가총액(조원)": cc.NumberColumn("시가총액", format="%,.1f조원", width=138),
                    "영업이익률": cc.NumberColumn("영업이익률", format="%.1f%%", width=98),
                    "안전등급": cc.TextColumn("안전등급", width=94),
                    "배당횟수": cc.NumberColumn("배당횟수", format="연 %d회", width=90),
                    "현금안전도": cc.TextColumn("현금안전도", width=188),
                    "배당성향": cc.NumberColumn("배당성향", format="%.0f%%", width=88),
                    "연속배당": cc.NumberColumn("연속배당", format="%d년", width=86),
                    "배당+성장(차우더)": cc.NumberColumn("배당+성장", format="%.1f점", width=96),
                    "현금보유(차입대비)": cc.TextColumn("현금보유(차입대비)", width=176),
                    "현재가": cc.NumberColumn("현재가", format="%,.0f원" if mkt_code == "KR" else "$%,.2f", width=120),
                    "PER": cc.NumberColumn("PER", format="%.1f배", width=82),
                    "순위": cc.NumberColumn("순위", format="%d위", width=72),
                }
            try:
                df_ev = st.dataframe(
                    tbl_df,
                    width="stretch",
                    hide_index=True,
                    height=600,
                    key=f"top100_df_{mkt_code}_{df_nonce}",
                    on_select="rerun",
                    selection_mode="single-row",
                    column_config=col_cfg,
                )
            except TypeError:
                st.dataframe(tbl_df, width="stretch", hide_index=True, height=600)

            sel_rows = getattr(getattr(df_ev, "selection", None), "rows", None) or []
            if sel_rows:
                sel_idx = int(sel_rows[0])
                if 0 <= sel_idx < len(view_df):
                    picked_row = view_df.iloc[sel_idx]
                    _on_pick_suggestion(str(picked_row["티커"]), str(picked_row["종목"]))
                    if "main_analysis_tabs" in st.session_state:
                        st.session_state["main_analysis_tabs"] = "배당"
                        st.session_state["div_sub_view"] = "현재 종목 배당"
                    st.session_state[nonce_key] = df_nonce + 1
                    _rerun_full_app()

        st.caption(
            "현금안전도: 현금 ÷ 총차입금 기준 (`초안전`=무차입·순현금 · `안전`=40%↑ · `보통`=15~39% · `주의`=15% 미만) · "
            "배당+성장(차우더) = 현재 배당률 + 5년 배당성장률"
        )
    else:
        preview_df = pd.DataFrame([
            {
                "번호": i + 1,
                "종목": it["name"],
                "배당유형": it["div_type"],
                "티커": it["ticker"],
                "섹터": it["sector"],
                "배당횟수(기본)": it["default_freq"],
            }
            for i, it in enumerate(base_items)
        ])
        st.caption("원하는 종목의 행을 클릭하면 바로 정밀 분석으로 이동합니다.")
        prev_nonce_key = f"top100_prev_nonce_{mkt_code}"
        prev_nonce = int(st.session_state.get(prev_nonce_key, 0))
        prev_ev = None
        prev_cfg = (
            {
                "번호": st.column_config.NumberColumn("번호", format="%d"),
                "종목": st.column_config.TextColumn("종목", pinned=True),
            }
            if hasattr(st, "column_config")
            else None
        )
        try:
            prev_ev = st.dataframe(
                preview_df,
                width="stretch",
                hide_index=True,
                height=520,
                key=f"top100_prev_{mkt_code}_{prev_nonce}",
                on_select="rerun",
                selection_mode="single-row",
                column_config=prev_cfg,
            )
        except TypeError:
            st.dataframe(preview_df, width="stretch", hide_index=True, height=520)

        prev_sel = getattr(getattr(prev_ev, "selection", None), "rows", None) or []
        if prev_sel:
            p_idx = int(prev_sel[0])
            if 0 <= p_idx < len(preview_df):
                p_row = preview_df.iloc[p_idx]
                _on_pick_suggestion(str(p_row["티커"]), str(p_row["종목"]))
                if "main_analysis_tabs" in st.session_state:
                    st.session_state["main_analysis_tabs"] = "배당"
                    st.session_state["div_sub_view"] = "현재 종목 배당"
                st.session_state[prev_nonce_key] = prev_nonce + 1
                _rerun_full_app()

    # 빠른 종목 이동 드롭다운 (키보드/모바일 보조)
    pick_labels = [f"{it['name']} ({it['ticker']}) — {it['div_type']}" for it in base_items]
    jmp_l, jmp_r = st.columns([3.5, 1.3], vertical_alignment="bottom")
    with jmp_l:
        chosen_lbl = st.selectbox(
            f"분석할 TOP {tot_n} 종목 선택",
            pick_labels,
            key=f"top100_jump_sel_{mkt_code}",
            label_visibility="collapsed",
        )
    with jmp_r:
        if st.button("이 종목 분석", key=f"top100_jump_btn_{mkt_code}", type="primary", width="stretch"):
            idx_pick = pick_labels.index(chosen_lbl)
            picked = base_items[idx_pick]
            _on_pick_suggestion(picked["ticker"], picked["name"])
            if "main_analysis_tabs" in st.session_state:
                st.session_state["main_analysis_tabs"] = "배당"
                st.session_state["div_sub_view"] = "현재 종목 배당"
            _rerun_full_app()


if hasattr(st, "fragment"):
    render_top100_dividend_board = st.fragment(_render_top100_dividend_board_body)
else:
    render_top100_dividend_board = _render_top100_dividend_board_body
render_top50_dividend_board = render_top100_dividend_board


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_guru_youtube(day_key: str, schema_v: str = "yt_v3") -> dict:
    return fetch_guru_youtube_briefings(max_per_channel=3)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_future_revisions(day_key: str, schema_v: str = "rev_v5") -> dict:
    return fetch_future_industry_revisions()


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_analyst_reports(day_key: str, topic: str) -> dict:
    return fetch_global_analyst_reports(topic=None if topic == "전체" else topic)


@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_mentions_summary(day_key: str, schema_v: str = "monthly_v6") -> dict:
    yt_d = get_cached_guru_youtube(day_key, "yt_v3")
    rep_d = get_cached_analyst_reports(day_key, "전체")
    rev_d = get_cached_future_revisions(day_key, "rev_v5")
    return analyze_mentions_and_3m_trend(
        yt_d.get("items") or [],
        rep_d.get("items") or [],
        rev_df=rev_d.get("df"),
        n_months=6,
    )


def _render_future_and_youtube_hub_body(auto_load: bool = True, key_prefix: str = "fut"):
    kst_now = datetime.now(timezone(timedelta(hours=9)))
    today_key = kst_now.strftime("%Y-%m-%d")

    hdr_l, hdr_r = st.columns([3.6, 1.2], vertical_alignment="center")
    with hdr_l:
        st.markdown("#### 투자 대가 유튜브 요약 · 해외 애널리스트 미래산업 Revision")
        st.caption(
            f"기준일 `{today_key} (KST)` · 매일 자동 갱신(1시간 주기) · "
            "글로벌·국내 투자 대가 최신 유튜브, 8대 미래 산업 EPS/IB Revision, 월가 애널리스트 리포트를 한곳에서 조회합니다."
        )
    with hdr_r:
        if st.button("오늘 최신 새로고침", key=f"{key_prefix}_refresh_all", width="stretch"):
            get_cached_guru_youtube.clear()
            get_cached_future_revisions.clear()
            get_cached_analyst_reports.clear()
            get_cached_mentions_summary.clear()

    sub_view = _seg_choice(
        "미래산업·유튜브 보기",
        ["🔮 6개월 선행 예측 · 추이", "📺 대가 유튜브 요약", "🚀 미래산업 8대 Revision", "🌍 해외 애널리스트 리포트"],
        key=f"{key_prefix}_sub_view",
    )

    if sub_view == "🔮 6개월 선행 예측 · 추이":
        with st.spinner("향후 6~12개월 미래 산업 선행 예측(실적+유튜브+리포트 5축 통합) 및 최근 6개월 추이를 분석하는 중..."):
            rev_pack = get_cached_future_revisions(today_key, "rev_v5")
            ms_data = get_cached_mentions_summary(today_key, "monthly_v6")
            if not ms_data.get("month_cols") or len(ms_data.get("month_cols") or []) < 6:
                get_cached_mentions_summary.clear()
                ms_data = get_cached_mentions_summary(today_key, "monthly_v6")

        # 거시경제(금리·VIX) 선행 환경 1줄 가이드 연동
        _m_cur = get_cached_macro_weather()
        _us10y = _m_cur.get("us10y")
        _vix = _m_cur.get("vix")
        _eq_w = _m_cur.get("macro_equity_weight", 75)
        if _vix is not None and _vix >= 25.0:
            st.warning(f"⚡ 거시 선행 가이드 (VIX {_vix:.1f} 고변동성 · 권장 주식비중 {_eq_w}%): 선행 점수가 높은 산업도 1회 몰빵 금지, 3~4회 분할 진입을 권장합니다.")
        elif _us10y is not None and _us10y >= 4.5:
            st.info(f"🏦 거시 선행 가이드 (미국 10년물 금리 {_us10y:.2f}% 고금리 · 권장 주식비중 {_eq_w}%): 고PER 성장 산업보다 실적·현금흐름이 탄탄한 AI·전력·방산 중심 선별 분할이 유리합니다.")
        else:
            _rate_s = f"미국 10년물 금리 {_us10y:.2f}%" if _us10y is not None else "금리 안정"
            _vix_s = f"VIX {_vix:.1f}" if _vix is not None else "변동성 보통"
            st.info(f"🌐 거시 선행 가이드 ({_rate_s} · {_vix_s} · 권장 주식비중 {_eq_w}%): 선행 예측 상위(60점↑) 및 눌림목 선행 산업 중심 분할 비중 확대에 우호적인 환경입니다.")

        rev_df_top = ms_data.get("integrated_rev_df")
        if rev_df_top is None or rev_df_top.empty:
            rev_df_top = rev_pack.get("df")
        ind_df = ms_data.get("industry_df")
        ind_long = ms_data.get("industry_long_df")
        stk_df = ms_data.get("stock_df")
        m_labels = ms_data.get("month_labels") or ["M-5", "M-4", "M-3", "M-2", "M-1", "M0"]
        m_cols = ms_data.get("month_cols") or [f"{m} 비중" for m in m_labels]
        m_counts = ms_data.get("month_doc_counts") or {}
        m_cnt_str = " · ".join(f"{ml} {m_counts.get(ml, 0)}건" for ml in m_labels)

        st.caption(
            f"마지막 집계: `{ms_data.get('updated_kst', '-')}` · "
            "**통합 선행 예측(100점)** = 향후 12M 컨센서스 성장(25) + 30일 균등 EPS Revision·IB 상향(25) + "
            "월가 목표가·PER 안전마진(20) + 6M S&P500 상대강도(15) + **대가 유튜브·해외 리포트 6M 가속·톤(15, 실적 하향 시 과열 자동 감점)**"
        )

        # ── 상단 4대 선행 예측 요약 KPI ──────────────────────────────────────
        lead1_row = rev_df_top.iloc[0] if (rev_df_top is not None and not rev_df_top.empty and "선행 예측 점수" in rev_df_top.columns) else None
        cur_m_col = m_cols[-1]
        has_ind_cols = (ind_df is not None and not ind_df.empty and cur_m_col in ind_df.columns and "6개월 가속도" in ind_df.columns)
        has_stk_cols = (stk_df is not None and not stk_df.empty and cur_m_col in stk_df.columns and "6개월 가속도" in stk_df.columns)
        accel_row = ind_df.sort_values("6개월 가속도", ascending=False).iloc[0] if has_ind_cols else None
        top_stk_name = str(stk_df.iloc[0]["종목"]) if has_stk_cols else "-"
        top_stk_pct = f"{m_labels[-1]} {stk_df.iloc[0][cur_m_col]:.1f}% (가속 {stk_df.iloc[0]['6개월 가속도']:+.1f}%p)" if has_stk_cols else "-"

        with st.container(border=True):
            if hasattr(st, "grid"):
                with st.grid(4, min_column_width=136, gap="small"):
                    st.metric(
                        "향후 6~12개월 선행 1위",
                        str(lead1_row["미래 산업"]).split(" ", 1)[-1] if lead1_row is not None else "-",
                        f"{lead1_row['선행 예측 점수']:.1f}점 · {lead1_row['향후 6~12개월 전망']}" if lead1_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(
                        "6개월 관심 가속 1위",
                        str(accel_row["산업군"]).split(" ", 1)[-1] if accel_row is not None else "-",
                        f"후반3M vs 전반3M {accel_row['6개월 가속도']:+.1f}%p" if accel_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(f"{m_labels[-1]} 최다 언급 종목", top_stk_name, top_stk_pct, delta_color="off")
                    st.metric("최근 6개월 분석 표본", f"총 {ms_data.get('total_docs', 0)}건", f"{m_labels[0]}~{m_labels[-1]} 월별 집계", delta_color="off")
            else:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("선행 1위 산업", str(lead1_row["미래 산업"]) if lead1_row is not None else "-")
                m2.metric("관심 가속 1위", str(accel_row["산업군"]) if accel_row is not None else "-")
                m3.metric("최다 언급 종목", top_stk_name)
                m4.metric("6개월 표본", f"{ms_data.get('total_docs', 0)}건")

        # ── ① 향후 6~12개월 미래 산업 선행 예측 랭킹 ───────────────────────────
        st.markdown("##### ① 향후 6~12개월 미래 산업 선행 예측 (실적·Revision·밸류·상대강도 + 유튜브·리포트 5축 통합)")
        if rev_df_top is not None and not rev_df_top.empty and "선행 예측 점수" in rev_df_top.columns:
            p_chart_df = rev_df_top.copy()
            p_chart_df["라벨"] = p_chart_df.apply(
                lambda r: f"{r['선행 예측 점수']:.1f}점 · {str(r['선행 국면'])}"
                + (f" (EPS {r['향후 EPS 성장']:+.0f}%)" if pd.notna(r.get("향후 EPS 성장")) else ""),
                axis=1,
            )
            p_bars = (
                alt.Chart(p_chart_df)
                .mark_bar(cornerRadiusEnd=6, height=22)
                .encode(
                    y=alt.Y("미래 산업:N", sort="-x", title=None, axis=alt.Axis(labelLimit=160)),
                    x=alt.X("선행 예측 점수:Q", title="향후 6~12개월 선행 예측 점수 (100점)", scale=alt.Scale(domain=[0, 128])),
                    color=alt.Color(
                        "향후 6~12개월 전망:N",
                        scale=alt.Scale(
                            domain=["🚀 강력 선행 주도", "🟢 유망 선행", "🟡 선별·중립", "🔴 둔화·경계"],
                            range=["#3182F6", "#00B894", "#F59F00", "#F04452"],
                        ),
                        legend=alt.Legend(orient="top", title=None),
                    ),
                    tooltip=[
                        alt.Tooltip("미래 산업:N", title="미래 산업"),
                        alt.Tooltip("선행 예측 점수:Q", title="선행 점수", format=".1f"),
                        alt.Tooltip("향후 6~12개월 전망:N", title="전망 등급"),
                        alt.Tooltip("선행 국면:N", title="선행 국면"),
                        alt.Tooltip("향후 EPS 성장:Q", title="향후 12M EPS 성장(%)", format="+.1f"),
                        alt.Tooltip("향후 매출 성장:Q", title="향후 12M 매출 성장(%)", format="+.1f"),
                        alt.Tooltip("월가 목표가 여력:Q", title="월가 목표가 여력(%)", format="+.1f"),
                    ],
                )
            )
            p_txt = (
                alt.Chart(p_chart_df)
                .mark_text(align="left", dx=6, fontSize=11.5, fontWeight=600)
                .encode(
                    y=alt.Y("미래 산업:N", sort="-x"),
                    x=alt.X("선행 예측 점수:Q"),
                    text="라벨:N",
                )
            )
            st.altair_chart((p_bars + p_txt).properties(height=max(240, len(p_chart_df) * 34)), width="stretch")

            # 상위 3개 선행 산업 세부 점수 분해 · 핵심 리스크 · 국내 수혜주 투명 카드
            top3_pred = rev_df_top.head(3)
            if hasattr(st, "grid") and len(top3_pred) > 0:
                with st.grid(3, min_column_width=240, gap="small"):
                    for idx_p, prow in top3_pred.iterrows():
                        with st.container(border=True):
                            st.markdown(f"**{idx_p + 1}위 · {prow['미래 산업']}** &nbsp; `{prow['선행 예측 점수']:.1f}점`")
                            st.caption(f"{prow.get('점수 분해', '-')}")
                            st.markdown(f"<div style='font-size:0.83rem; margin:4px 0;'>⚠️ <b>주의 리스크:</b> {html_lib.escape(str(prow.get('핵심 리스크', '-')))}</div>", unsafe_allow_html=True)
                            st.caption(f"🇺🇸 {prow.get('대장주', '-')}  |  🇰🇷 {prow.get('국내 수혜주', '-')}")

            pred_cols = [
                "미래 산업", "선행 예측 점수", "향후 6~12개월 전망", "선행 국면", "점수 분해", "유튜브·리포트 신호",
                "향후 EPS 성장", "향후 매출 성장", "상향 비중(균등)", "월가 목표가 여력",
                "평균 Fwd PER", "52주 고점대비", "6개월 수익률", "S&P대비 6M RS", "대장주", "국내 수혜주", "핵심 리스크",
            ]
            pred_cols = [c for c in pred_cols if c in rev_df_top.columns]
            pred_cfg = None
            if hasattr(st, "column_config"):
                cc = st.column_config
                pred_cfg = {
                    "미래 산업": cc.TextColumn("미래 산업", pinned=True, width=162),
                    "선행 예측 점수": cc.ProgressColumn("선행 점수", format="%.1f점", min_value=0, max_value=100, width=116),
                    "향후 6~12개월 전망": cc.TextColumn("6~12M 전망", width=124),
                    "선행 국면": cc.TextColumn("선행 국면", width=132),
                    "점수 분해": cc.TextColumn("5축 세부 점수", width=310),
                    "유튜브·리포트 신호": cc.TextColumn("유튜브·리포트 신호", width=185),
                    "향후 EPS 성장": cc.NumberColumn("예상 EPS성장", format="%+.1f%%", width=98),
                    "향후 매출 성장": cc.NumberColumn("예상 매출성장", format="%+.1f%%", width=98),
                    "상향 비중(균등)": cc.NumberColumn("EPS 상향", format="%.0f%%", width=84),
                    "월가 목표가 여력": cc.NumberColumn("목표가 여력", format="%+.1f%%", width=92),
                    "평균 Fwd PER": cc.NumberColumn("Fwd PER", format="%.1f배", width=82),
                    "52주 고점대비": cc.NumberColumn("고점 대비", format="%+.1f%%", width=86),
                    "6개월 수익률": cc.NumberColumn("6개월 ETF", format="%+.1f%%", width=88),
                    "S&P대비 6M RS": cc.NumberColumn("S&P대비 RS", format="%+.1f%%p", width=92),
                    "대장주": cc.TextColumn("미국 대장주", width=120),
                    "국내 수혜주": cc.TextColumn("국내 수혜주", width=185),
                    "핵심 리스크": cc.TextColumn("핵심 주의 리스크", width=250),
                }
            _mobile_df(rev_df_top[pred_cols], pin_col="미래 산업", extra_config=pred_cfg)
        else:
            st.info("선행 예측 데이터를 일시적으로 불러오지 못했습니다.")

        _gap()

        # ── ② 산업군별 최근 6개월 월별 언급 비중(%) 선행 추이 ───────────────────
        st.markdown(f"##### ② 산업군별 최근 6개월 월별 언급 비중(%) 선행 추이 ({m_labels[0]} → {m_labels[-1]})")
        early_note = ms_data.get("early_month_note") or ""
        st.caption(
            f"6개월 월별 표본: {m_cnt_str} · `6개월 가속도` = 후반 3개월 평균 − 전반 3개월 평균"
            + (f"  \n{early_note}" if early_note else "")
        )
        if ind_df is not None and not ind_df.empty:
            if ind_long is not None and not ind_long.empty:
                top6_names = list(ind_df["산업군"].head(6))
                line_df = ind_long[ind_long["산업군"].isin(top6_names)].copy()
                c_trend = (
                    alt.Chart(line_df)
                    .mark_line(point=alt.OverlayMarkDef(size=65, filled=True), strokeWidth=2.3)
                    .encode(
                        x=alt.X("월:N", sort=m_labels, title=None, axis=alt.Axis(labelAngle=0)),
                        y=alt.Y("언급 비중(%):Q", title="월별 언급 비중 (%)"),
                        color=alt.Color("산업군:N", legend=alt.Legend(orient="top", title=None, columns=3)),
                        tooltip=[
                            alt.Tooltip("산업군:N", title="산업군"),
                            alt.Tooltip("월:N", title="월"),
                            alt.Tooltip("언급 비중(%):Q", title="언급 비중(%)", format=".1f"),
                        ],
                    )
                    .properties(height=255)
                )
                st.altair_chart(c_trend, width="stretch")

            ind_cfg = None
            if hasattr(st, "column_config"):
                cc = st.column_config
                ind_cfg = {"산업군": cc.TextColumn("산업군", pinned=True, width=162)}
                for mc, ml in zip(m_cols, m_labels):
                    ind_cfg[mc] = cc.NumberColumn(ml, format="%.1f%%", width=68)
                ind_cfg.update({
                    "6개월 가속도": cc.NumberColumn("6M 가속도", format="%+.1f%%p", width=90),
                    "전월 대비": cc.NumberColumn("전월 대비", format="%+.1f%%p", width=86),
                    "선행 예측": cc.NumberColumn("선행 점수", format="%.1f점", width=84),
                    "향후 6~12M 전망": cc.TextColumn("6~12M 전망", width=118),
                    "실적·과열 검증": cc.TextColumn("실적·과열 검증", width=132),
                    "관심 추세": cc.TextColumn("관심 추세", width=98),
                    "EPS 상향 비중": cc.NumberColumn("EPS 상향", format="%.0f%%", width=82),
                    "향후 EPS 성장": cc.NumberColumn("예상 EPS성장", format="%+.1f%%", width=96),
                    "평균 Fwd PER": cc.NumberColumn("Fwd PER", format="%.1f배", width=82),
                    "52주 고점대비": cc.NumberColumn("고점 대비", format="%+.1f%%", width=86),
                    "누적 언급": cc.NumberColumn("6M 건수", format="%d건", width=80),
                    "대표 ETF": cc.TextColumn("ETF", width=64),
                })
            _mobile_df(ind_df, pin_col="산업군", extra_config=ind_cfg)
        else:
            st.info("집계된 6개월 월별 산업군 데이터가 없습니다.")

        _gap()

        # ── ③ 최다 언급 종목 TOP · 6개월 월별 비중(%) (행 클릭 → 정밀 분석) ────
        st.markdown(f"##### ③ 대가·애널리스트 최다 언급 종목 TOP · 최근 6개월 월별 비중(%) ({m_labels[0]} → {m_labels[-1]})")
        if stk_df is not None and not stk_df.empty:
            st.caption("원하는 종목의 행을 클릭하면 바로 해당 종목 정밀 분석으로 이동합니다.")
            show_stk_cols = (
                ["종목"] + m_cols + [
                    "6개월 가속도", "전월 대비", "실적·과열 검증", "EPS 상향 비중",
                    "Fwd PER", "3개월 주가", "52주 고점대비", "목표가 여력", "누적 언급", "산업",
                ]
            )
            show_stk_cols = [c for c in show_stk_cols if c in stk_df.columns]
            stk_cfg = None
            if hasattr(st, "column_config"):
                cc = st.column_config
                stk_cfg = {"종목": cc.TextColumn("종목", pinned=True, width=174)}
                for mc, ml in zip(m_cols, m_labels):
                    stk_cfg[mc] = cc.NumberColumn(ml, format="%.1f%%", width=68)
                stk_cfg.update({
                    "6개월 가속도": cc.NumberColumn("6M 가속도", format="%+.1f%%p", width=90),
                    "전월 대비": cc.NumberColumn("전월 대비", format="%+.1f%%p", width=86),
                    "실적·과열 검증": cc.TextColumn("실적·과열 검증", width=132),
                    "EPS 상향 비중": cc.NumberColumn("EPS 상향", format="%.0f%%", width=82),
                    "Fwd PER": cc.NumberColumn("Fwd PER", format="%.1f배", width=82),
                    "3개월 주가": cc.NumberColumn("3개월 주가", format="%+.1f%%", width=88),
                    "52주 고점대비": cc.NumberColumn("고점 대비", format="%+.1f%%", width=86),
                    "목표가 여력": cc.NumberColumn("목표가 여력", format="%+.1f%%", width=92),
                    "누적 언급": cc.NumberColumn("6M 건수", format="%d건", width=80),
                    "산업": cc.TextColumn("산업", width=96),
                })
            stk_nonce_k = f"{key_prefix}_mention_stk_nonce"
            stk_nonce = int(st.session_state.get(stk_nonce_k, 0))
            stk_ev = None
            try:
                stk_ev = st.dataframe(
                    stk_df[show_stk_cols],
                    width="stretch",
                    hide_index=True,
                    key=f"{key_prefix}_mention_stk_df_{stk_nonce}",
                    on_select="rerun",
                    selection_mode="single-row",
                    column_config=stk_cfg,
                )
            except TypeError:
                _mobile_df(stk_df[show_stk_cols], pin_col="종목")

            sel_srows = getattr(getattr(stk_ev, "selection", None), "rows", None) or []
            if sel_srows:
                s_idx = int(sel_srows[0])
                if 0 <= s_idx < len(stk_df):
                    p_srow = stk_df.iloc[s_idx]
                    _on_pick_suggestion(str(p_srow["티커"]), str(p_srow["종목"]))
                    st.session_state[stk_nonce_k] = stk_nonce + 1
                    _rerun_full_app()
        else:
            st.info("집계된 월별 종목 언급 데이터가 없습니다.")

    elif sub_view == "📺 대가 유튜브 요약":
        with st.spinner("글로벌·국내 투자 대가 최신 유튜브 영상을 불러와 요약하는 중..."):
            yt_data = get_cached_guru_youtube(today_key, "yt_v3")
        items = yt_data.get("items") or []
        st.caption(f"마지막 조회: `{yt_data.get('updated_kst', '-')}` · 수집 영상 **{len(items)}건** (유튜브 공식 RSS 실시간 연동)")

        if not items:
            st.warning("유튜브 피드를 일시적으로 불러오지 못했습니다. 우측 '오늘 최신 새로고침'을 눌러 다시 시도해 주세요.")
            return

        groups = ["전체"] + sorted({it["group"] for it in items})
        themes = ["전체"] + sorted({it["theme"] for it in items})
        f1, f2, f3 = st.columns([1.3, 1.3, 1.4])
        with f1:
            sel_grp = st.selectbox("채널 그룹", groups, key=f"{key_prefix}_yt_grp")
        with f2:
            sel_thm = st.selectbox("산업 · 주제", themes, key=f"{key_prefix}_yt_thm")
        with f3:
            yt_kw = st.text_input("키워드 검색", placeholder="예: AI, 엔비디아, 금리, 원전...", key=f"{key_prefix}_yt_kw")

        filt = items
        if sel_grp != "전체":
            filt = [x for x in filt if x["group"] == sel_grp]
        if sel_thm != "전체":
            filt = [x for x in filt if x["theme"] == sel_thm]
        if yt_kw.strip():
            kl = yt_kw.strip().lower()
            filt = [
                x for x in filt
                if kl in x["title_ko"].lower()
                or kl in x["title_orig"].lower()
                or kl in x["summary_ko"].lower()
                or kl in x["channel"].lower()
            ]

        st.caption(f"필터 결과 **{len(filt)}건** (최신순 · 국내·해외 22개 공식 채널 + 윤지호·오건영 등 인물 출연 자동 수집)")
        for idx_y, vid in enumerate(filt[:36]):
            with st.container(border=True):
                c_left, c_right = st.columns([3.7, 1.0], vertical_alignment="center")
                with c_left:
                    views_txt = f" · 조회 {vid['views']:,}회" if vid.get("views") else ""
                    st.markdown(
                        f"<div style='font-size:0.78rem; opacity:0.68; margin-bottom:2px;'>"
                        f"<b>{html_lib.escape(vid['channel'])}</b> · `{html_lib.escape(vid['theme'])}` · "
                        f"{html_lib.escape(vid['tone'])} · {html_lib.escape(str(vid.get('summary_badge') or '📝 설명 요약'))} · "
                        f"{html_lib.escape(vid['rel_time'])} ({html_lib.escape(vid['published_kst'])}{views_txt})"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**{vid['title_ko']}**")
                    if vid["lang"] == "en" and vid["title_orig"] != vid["title_ko"]:
                        st.caption(vid["title_orig"])
                    st.markdown(f"<div style='font-size:0.86rem; opacity:0.88; margin-top:4px;'>📝 {html_lib.escape(vid['summary_ko'])}</div>", unsafe_allow_html=True)
                with c_right:
                    st.link_button("▶ 유튜브 보기", vid["url"], width="stretch")

    elif sub_view == "🚀 미래산업 8대 Revision":
        with st.spinner("8대 미래 산업 ETF 모멘텀 및 해외 애널리스트 30일 균등가중 EPS/IB Revision·PER을 집계하는 중..."):
            rev_data = get_cached_future_revisions(today_key, "rev_v5")
        rev_df = rev_data.get("df")
        st.caption(
            f"마지막 조회: `{rev_data.get('updated_kst', '-')}` · "
            "대형주 1개사 쏠림을 방지하기 위해 대장주 3개사의 **균등가중 EPS 상향 비중(%)**, **평균 Forward PER**, **52주 고점 대비 낙폭(%)**을 함께 검증합니다. (미제공 종목은 0이 아닌 빈칸 처리)"
        )
        if rev_df is None or rev_df.empty:
            st.warning("미래 산업 Revision 데이터를 일시적으로 불러오지 못했습니다.")
            return

        up_col = "상향 비중(균등)" if "상향 비중(균등)" in rev_df.columns else "상향 비중"
        up_dom_cnt = int((rev_df["Revision 판정"] == "🟢 상향 우세").sum())
        valid_up = rev_df[rev_df[up_col].notna()] if up_col in rev_df.columns else pd.DataFrame()
        best_rev_row = valid_up.sort_values(up_col, ascending=False).iloc[0] if not valid_up.empty else None
        valid_1m = rev_df[rev_df["1개월 수익률"].notna()]
        best_1m_row = valid_1m.sort_values("1개월 수익률", ascending=False).iloc[0] if not valid_1m.empty else None
        avg_tp_up = float(rev_df["월가 목표가 여력"].dropna().mean()) if rev_df["월가 목표가 여력"].notna().any() else None

        with st.container(border=True):
            if hasattr(st, "grid"):
                with st.grid(4, min_column_width=138, gap="small"):
                    st.metric("컨센서스 상향 우세", f"{up_dom_cnt} / {len(rev_df)}개 산업", "대장주 균등가중 기준", delta_color="off")
                    st.metric(
                        "최강 Revision 산업",
                        str(best_rev_row["미래 산업"]).split(" ", 1)[-1] if best_rev_row is not None else "-",
                        f"균등 상향 비중 {best_rev_row[up_col]:.0f}%" if best_rev_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(
                        "1개월 수익률 1위",
                        str(best_1m_row["미래 산업"]).split(" ", 1)[-1] if best_1m_row is not None else "-",
                        f"{best_1m_row['1개월 수익률']:+.1f}% ({best_1m_row['대표 ETF']})" if best_1m_row is not None else "-",
                        delta_color="off",
                    )
                    st.metric(
                        "8대 산업 평균 목표가 여력",
                        f"{avg_tp_up:+.1f}%" if avg_tp_up is not None else "-",
                        "월가 애널리스트 평균",
                        delta_color="off",
                    )
            else:
                k1, k2, k3, k4 = st.columns(4)
                k1.metric("상향 우세 산업", f"{up_dom_cnt}/{len(rev_df)}")
                k2.metric("최강 Revision", str(best_rev_row["미래 산업"]) if best_rev_row is not None else "-")
                k3.metric("1개월 1위", f"{best_1m_row['1개월 수익률']:+.1f}%" if best_1m_row is not None else "-")
                k4.metric("평균 목표가 여력", f"{avg_tp_up:+.1f}%" if avg_tp_up is not None else "-")

        show_rev_cols = [
            "미래 산업", "Revision 판정", up_col, "평균 Fwd PER", "가격 부담", "52주 고점대비",
            "1개월 수익률", "3개월 수익률", "EPS 상향(30일)", "EPS 하향(30일)", "확인 종목",
            "월가 목표가 여력", "IB 상향/하향", "최근 IB 동향", "대표 ETF", "대장주", "핵심 투자 포인트",
        ]
        show_rev_cols = [c for c in show_rev_cols if c in rev_df.columns]
        rev_cfg = None
        if hasattr(st, "column_config"):
            cc = st.column_config
            rev_cfg = {
                "미래 산업": cc.TextColumn("미래 산업", pinned=True, width=165),
                "Revision 판정": cc.TextColumn("Revision 판정", width=115),
                up_col: cc.NumberColumn("상향 비중(균등)", format="%.0f%%", width=104),
                "평균 Fwd PER": cc.NumberColumn("평균 Fwd PER", format="%.1f배", width=98),
                "가격 부담": cc.TextColumn("가격 부담", width=106),
                "52주 고점대비": cc.NumberColumn("고점 대비", format="%+.1f%%", width=88),
                "1개월 수익률": cc.NumberColumn("1개월", format="%+.1f%%", width=84),
                "3개월 수익률": cc.NumberColumn("3개월", format="%+.1f%%", width=84),
                "EPS 상향(30일)": cc.NumberColumn("EPS 상향", format="%d건", width=86),
                "EPS 하향(30일)": cc.NumberColumn("EPS 하향", format="%d건", width=86),
                "확인 종목": cc.TextColumn("확인 종목", width=82),
                "월가 목표가 여력": cc.NumberColumn("목표가 여력", format="%+.1f%%", width=96),
                "IB 상향/하향": cc.TextColumn("IB 변경", width=88),
                "최근 IB 동향": cc.TextColumn("최근 IB 동향", width=165),
                "대표 ETF": cc.TextColumn("ETF", width=66),
                "대장주": cc.TextColumn("대장주", width=128),
                "핵심 투자 포인트": cc.TextColumn("핵심 투자 포인트", width=260),
            }
        _mobile_df(rev_df[show_rev_cols], pin_col="미래 산업", extra_config=rev_cfg)

        st.markdown("###### 🇺🇸 미국 대장주 · 🇰🇷 국내 대표 수혜주 클릭해서 바로 정밀 분석하기")
        all_leaders = []
        all_kr_leaders = []
        for ind in FUTURE_INDUSTRIES:
            sec_short = ind["sector"].split(" ", 1)[-1].split("·")[0].strip()
            for ltk in ind["leaders"]:
                all_leaders.append((ltk, ltk, f"🇺🇸 {ltk} ({sec_short})"))
            for ktk, knm in (ind.get("kr_leaders") or []):
                all_kr_leaders.append((ktk, knm, f"🇰🇷 {knm} ({sec_short})"))
        if hasattr(st, "grid"):
            with st.grid(4, min_column_width=136, gap="xsmall"):
                for ltk, lnm, llbl in all_leaders + all_kr_leaders:
                    st.button(
                        llbl,
                        key=f"{key_prefix}_pick_leader_{ltk}",
                        on_click=_on_pick_suggestion,
                        args=(ltk, lnm),
                        width="stretch",
                    )
        else:
            lcols = st.columns(4)
            for idx_l, (ltk, lnm, llbl) in enumerate(all_leaders + all_kr_leaders):
                lcols[idx_l % 4].button(
                    llbl,
                    key=f"{key_prefix}_pick_leader_{ltk}",
                    on_click=_on_pick_suggestion,
                    args=(ltk, lnm),
                    width="stretch",
                )

    else:
        topic_opts = ["전체"] + list(ANALYST_REPORT_TOPICS.keys())
        r1, r2 = st.columns([2.2, 1.3])
        with r1:
            sel_topic = st.selectbox("미래 산업 · 월가 주제", topic_opts, key=f"{key_prefix}_rep_topic")
        with r2:
            sel_tone = st.selectbox("시그널 필터", ["전체", "🟢 강세·상향", "🔴 주의·하향", "⚪ 중립·전망"], key=f"{key_prefix}_rep_tone")

        with st.spinner("골드만삭스·모건스탠리·JP모건 등 해외 애널리스트 최신 리포트·전망을 불러오는 중..."):
            rep_data = get_cached_analyst_reports(today_key, sel_topic)
        rep_items = rep_data.get("items") or []
        if sel_tone != "전체":
            rep_items = [x for x in rep_items if x["tone"] == sel_tone]

        st.caption(f"마지막 조회: `{rep_data.get('updated_kst', '-')}` · 수집 리포트·뉴스 **{len(rep_items)}건** (자동 한글 번역)")
        if not rep_items:
            st.info("선택한 조건에 해당하는 최신 리포트가 없습니다. 필터를 '전체'로 바꿔 확인해 보세요.")
        for rep in rep_items[:24]:
            with st.container(border=True):
                rc_l, rc_r = st.columns([3.7, 1.0], vertical_alignment="center")
                with rc_l:
                    st.markdown(
                        f"<div style='font-size:0.78rem; opacity:0.68; margin-bottom:2px;'>"
                        f"<b>{html_lib.escape(rep['source'])}</b> · `{html_lib.escape(rep['topic'])}` · "
                        f"{html_lib.escape(rep['tone'])} · {html_lib.escape(rep['rel_time'])} ({html_lib.escape(rep['published_kst'])})"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**{rep['title_ko']}**")
                    if rep["title_orig"] != rep["title_ko"]:
                        st.caption(rep["title_orig"])
                with rc_r:
                    st.link_button("원문 보기", rep["url"], width="stretch")


if hasattr(st, "fragment"):
    render_future_and_youtube_hub = st.fragment(_render_future_and_youtube_hub_body)
else:
    render_future_and_youtube_hub = _render_future_and_youtube_hub_body


def make_5y_defense_chart(eq_df: pd.DataFrame, period_label: str):
    if eq_df is None or eq_df.empty:
        return None
    val_cols = [c for c in eq_df.columns if c != "날짜"]
    if not val_cols:
        return None
    melted = eq_df.melt(id_vars=["날짜"], value_vars=val_cols, var_name="전략", value_name="누적수익률(%)").dropna()
    if melted.empty:
        return None
    color_map = {
        "월간 매크로 비중방어": "#10B981",
        "월간 200일선 방어": "#2563EB",
        "월간 60일선 방어": "#2563EB",
        "단순 보유 (B&H)": "#94A3B8",
        "비교: S&P 500 지수": "#F59E0B",
        "비교: 코스피 지수": "#F59E0B",
        "내 종목 70% + 금·국채 30%": "#10B981",
        "내 종목 100%": "#2563EB",
        "S&P 500 (SPY)": "#F59E0B",
    }
    active_domain = [c for c in color_map if c in val_cols] + [c for c in val_cols if c not in color_map]
    active_range = [color_map.get(c, "#64748B") for c in active_domain]

    y_min = float(melted["누적수익률(%)"].min())
    y_max = float(melted["누적수익률(%)"].max())
    y_floor = max(-100.0, math.floor(y_min / 20.0) * 20.0 - 10.0)
    y_ceil = max(y_max * 1.06, 15.0)
    return (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.3)
        .encode(
            x=alt.X("날짜:T", title=None, axis=alt.Axis(format="%Y-%m")),
            y=alt.Y("누적수익률(%):Q", title="누적 수익률 (%)", scale=alt.Scale(domain=[y_floor, y_ceil])),
            color=alt.Color(
                "전략:N",
                scale=alt.Scale(domain=active_domain, range=active_range),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("전략:N", title="전략"),
                alt.Tooltip("누적수익률(%):Q", title="누적 수익률", format="+.1f"),
            ],
        )
        .properties(title=f"5년 자본 방어 전략별 누적 수익률 ({period_label} · 수수료 0.2% 반영)", height=290)
    )


def make_5y_dd_chart(dd_df: pd.DataFrame):
    if dd_df is None or dd_df.empty:
        return None
    val_cols = [c for c in dd_df.columns if c != "날짜"]
    if not val_cols:
        return None
    melted = dd_df.melt(id_vars=["날짜"], value_vars=val_cols, var_name="전략", value_name="고점대비낙폭(%)").dropna()
    if melted.empty:
        return None
    color_map = {
        "월간 매크로 비중방어": "#10B981",
        "월간 200일선 방어": "#2563EB",
        "월간 60일선 방어": "#2563EB",
        "단순 보유 (B&H)": "#EF4444",
        "내 종목 70% + 금·국채 30%": "#10B981",
        "내 종목 100%": "#EF4444",
        "S&P 500 (SPY)": "#F59E0B",
    }
    active_domain = [c for c in color_map if c in val_cols] + [c for c in val_cols if c not in color_map]
    active_range = [color_map.get(c, "#64748B") for c in active_domain]
    return (
        alt.Chart(melted)
        .mark_line(strokeWidth=2.0)
        .encode(
            x=alt.X("날짜:T", title=None, axis=alt.Axis(format="%Y-%m")),
            y=alt.Y("고점대비낙폭(%):Q", title="고점 대비 낙폭 (%)", scale=alt.Scale(domain=[-100, 0])),
            color=alt.Color(
                "전략:N",
                scale=alt.Scale(domain=active_domain, range=active_range),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                alt.Tooltip("날짜:T", title="날짜", format="%Y-%m-%d"),
                alt.Tooltip("전략:N", title="전략"),
                alt.Tooltip("고점대비낙폭(%):Q", title="낙폭", format=".1f"),
            ],
        )
        .properties(title="5년 고점 대비 낙폭(MDD) 방어 비교 — 0%에 가까울수록 계좌 방어 우수", height=240)
    )


# ─────────────────────────────────────────────────────────────────────────────
# 11. 메인 화면(UI) — 토스증권 스타일 미니멀 레이아웃 (자산 보호 핵심 숫자 중심)
# ─────────────────────────────────────────────────────────────────────────────
if "active_query" not in st.session_state:
    st.session_state.active_query = ""
if "search_box" not in st.session_state:
    st.session_state.search_box = ""
if "last_typed_applied" not in st.session_state:
    st.session_state.last_typed_applied = ""

macro = get_cached_macro_weather()
idx_b = macro.get("index_briefing") or {}
eq_w = macro.get("macro_equity_weight", 75)
fg_tag = f" · 공포탐욕 {macro['fg_score']:.0f}" if macro.get("fg_score") is not None else ""


def _gap() -> None:
    if hasattr(st, "space"):
        st.space("small")


def _seg_choice(label: str, options: list[str], key: str) -> str:
    if hasattr(st, "segmented_control"):
        val = st.segmented_control(label, options, default=options[0], key=key, label_visibility="collapsed")
    else:
        val = st.radio(label, options, horizontal=True, key=key, label_visibility="collapsed")
    return val if val in options else options[0]


def _mobile_df(df: pd.DataFrame, pin_col: str | None = None, extra_config: dict | None = None, **kwargs):
    """모바일 가로 스와이프 시 첫 기준 컬럼을 고정(pinned=True)해 가독성을 높인 공용 표 렌더러"""
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return st.dataframe(df, width="stretch", hide_index=True, **kwargs)
    col_cfg = dict(extra_config or {})
    target_pin = pin_col if (pin_col and pin_col in df.columns) else (str(df.columns[0]) if len(df.columns) >= 3 else None)
    if target_pin and hasattr(st, "column_config") and target_pin not in col_cfg:
        col_cfg[target_pin] = st.column_config.TextColumn(target_pin, pinned=True)
    if col_cfg:
        try:
            return st.dataframe(df, width="stretch", hide_index=True, column_config=col_cfg, **kwargs)
        except TypeError:
            pass
    return st.dataframe(df, width="stretch", hide_index=True, **kwargs)


def _on_pick_suggestion(tkr: str, disp_name: str):
    st.session_state.active_query = tkr
    st.session_state.search_box = disp_name
    st.session_state.last_typed_applied = disp_name
    st.session_state._trigger_app_rerun = True


def _rerun_full_app() -> None:
    try:
        st.rerun(scope="app")
    except TypeError:
        st.rerun()


st.html(
    f"""
    <div style="display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; gap:6px 14px; margin-bottom:0.4rem;">
      <div style="font-size:1.38rem; font-weight:800; letter-spacing:-0.02em;">종목 분석</div>
      <div style="font-size:0.84rem; opacity:0.75;">
        오늘 시장 <b>{html_lib.escape(str(macro['regime']))}</b>{html_lib.escape(fg_tag)} ·
        권장 비중 <b>주식 {eq_w}% / 현금 {100 - eq_w}%</b>
      </div>
    </div>
    """
)


def _render_live_search_section():
    if st.session_state.pop("_trigger_app_rerun", False):
        _rerun_full_app()

    sc_l, sc_r = st.columns([4.6, 0.9], vertical_alignment="bottom")
    with sc_l:
        ti_kwargs = {
            "label": "종목 검색",
            "key": "search_box",
            "placeholder": "종목명 또는 티커 검색 (예: SK하이닉스, 삼성전자, NVDA, KO)",
            "label_visibility": "collapsed",
        }
        try:
            typed = st.text_input(**ti_kwargs, type="search", live="300ms")
        except Exception:
            typed = st.text_input(**ti_kwargs)
    with sc_r:
        run_search_clicked = st.button("검색", width="stretch", type="primary")

    typed_clean = (typed or "").strip()
    norm_typed = typed_clean.replace(" ", "").upper()

    exact_hit = (
        norm_typed in NAME_TO_TICKER
        or norm_typed in TICKER_TO_KR_NAME
        or bool(re.fullmatch(r"\d{6}(\.(KS|KQ))?", norm_typed))
    )
    if run_search_clicked:
        st.session_state.active_query = typed_clean
        st.session_state.last_typed_applied = typed_clean
        _rerun_full_app()
    elif exact_hit and typed_clean != st.session_state.last_typed_applied:
        st.session_state.active_query = typed_clean
        st.session_state.last_typed_applied = typed_clean
        _rerun_full_app()

    if typed_clean and len(typed_clean) >= 1:
        suggestions = get_cached_live_suggestions(typed_clean)
        cur_active_tkr = resolve_user_query(st.session_state.active_query)[0].upper()
        show_sugs = [
            s for s in suggestions
            if not (len(suggestions) == 1 and s["ticker"].upper() == cur_active_tkr)
        ]
        if show_sugs:
            if hasattr(st, "grid"):
                with st.grid(3, min_column_width=155, gap="xsmall"):
                    for idx, s in enumerate(show_sugs):
                        lev_prefix = "레버리지 주의 · " if _is_leveraged_product(s["name"], s["ticker"]) else ""
                        btn_lbl = f"{lev_prefix}{s['name']} ({s['ticker']})"
                        st.button(
                            btn_lbl,
                            key=f"sug_{idx}_{s['ticker']}",
                            on_click=_on_pick_suggestion,
                            args=(s["ticker"], s["name"]),
                            width="stretch",
                        )
            else:
                scols = st.columns(min(len(show_sugs), 3))
                for idx, s in enumerate(show_sugs[:3]):
                    btn_lbl = f"{s['name']} ({s['ticker']})"
                    scols[idx].button(
                        btn_lbl,
                        key=f"sug_{idx}_{s['ticker']}",
                        on_click=_on_pick_suggestion,
                        args=(s["ticker"], s["name"]),
                        width="stretch",
                    )


if hasattr(st, "fragment"):
    st.fragment(_render_live_search_section)()
else:
    _render_live_search_section()

with st.expander(f"시장 브리핑 · 채점 설정 (권장 주식 {eq_w}% · 현금 {100 - eq_w}%)", expanded=False):
    st.caption(macro["regime_desc"])
    if macro.get("contrarian_chance"):
        st.success("역발상 분할매수 기회 구간 (공포·탐욕 20 이하 또는 VIX 30 이상 패닉 구간)")
    if idx_b:
        if hasattr(st, "grid"):
            with st.grid(3, min_column_width=155, gap="small"):
                st.metric("미국 지수 (S&P·나스닥)", idx_b["us_status"], idx_b["us_dca"], delta_color="off")
                st.metric("한국 지수 (코스피200)", idx_b["kr_status"], idx_b["kr_action"], delta_color="off")
                st.metric("오늘 권장 계좌 배분", f"주식 {eq_w}% · 현금 {idx_b['cash_safe_w']}%", f"지수ETF {idx_b['core_etf_w']}% · 개별주 {idx_b['sat_stock_w']}%", delta_color="off")
        else:
            b1, b2, b3 = st.columns(3)
            b1.metric("미국 지수 (S&P·나스닥)", idx_b["us_status"], idx_b["us_dca"], delta_color="off")
            b2.metric("한국 지수 (코스피200)", idx_b["kr_status"], idx_b["kr_action"], delta_color="off")
            b3.metric("오늘 권장 계좌 배분", f"주식 {eq_w}% · 현금 {idx_b['cash_safe_w']}%", f"지수ETF {idx_b['core_etf_w']}% · 개별주 {idx_b['sat_stock_w']}%", delta_color="off")

    fg_val_str = f"{macro['fg_score']:.0f} / 100" if macro.get("fg_score") is not None else "-"
    us10y_s = f"{macro['us10y']:.2f}%" if macro.get("us10y") is not None else "-"
    vix_s = f"{macro['vix']:.1f}" if macro.get("vix") is not None else "-"
    fx_s = f"{macro['usdkrw']:,.0f}원" if macro.get("usdkrw") is not None else "-"
    if hasattr(st, "grid"):
        with st.grid(4, min_column_width=136, gap="small"):
            st.metric("공포·탐욕 지수", fg_val_str)
            st.metric("VIX 변동성", vix_s)
            st.metric("미국 10년 금리", us10y_s)
            st.metric("원/달러 환율", fx_s)
    else:
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("공포·탐욕 지수", fg_val_str)
        mc2.metric("VIX 변동성", vix_s)
        mc3.metric("미국 10년 금리", us10y_s)
        mc4.metric("원/달러 환율", fx_s)

    f_col1, f_col2, f_col3 = st.columns([1.0, 1.8, 1.3])
    with f_col1:
        country_filter = st.selectbox("24인 대가 국가 필터", ["전체", "미국", "한국", "유럽", "일본"])
    with f_col2:
        role_filter = st.selectbox("24인 대가 그룹 필터", ["전체", *EXPERT_GROUPS])
    with f_col3:
        eval_mode = st.selectbox("채점 기준 시점", ["최신 실적(TTM) 기준", "3~4년 평균 기준"])

raw_query = st.session_state.active_query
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

        # 선행지표 · 3년 전망 · 자체 적정주가 · 5초 핵심 요약 사전 계산
        naver_fin_df = naver_bundle["naver_finance_df"] if naver_bundle else pd.DataFrame()
        forecast = build_3y_forecast(
            metrics=metrics,
            trend_df=trend_df,
            rev_est_df=bundle.get("revenue_estimate"),
            earn_est_df=bundle.get("earnings_estimate"),
            naver_finance_df=naver_fin_df,
        )
        tech_signals = compute_technical_signals(bundle["hist_1y"])
        # Yahoo 차단 시 국내 금융·은행·리츠 종목의 sector가 비어 Altman Z/적정가 오판이 나는 것을 방지
        if (not sector or sector == "업종 정보 없음") and display_name:
            if any(k in display_name for k in ("금융", "은행", "지주", "증권", "보험", "생명", "화재", "카드", "캐피탈")):
                sector = "Financial Services"
                industry = industry or "Banks"
            elif any(k in display_name for k in ("리츠", "리얼티", "REIT")):
                sector = "Real Estate"
                industry = industry or "REIT"

        moat = evaluate_monopoly_power(metrics, trend_df=trend_df, ticker=ticker, sector=sector, industry=industry)
        fair_val = compute_fair_value_band(metrics, info, forecast=forecast, sector=sector, industry=industry)
        eps_rev = analyze_eps_revisions(
            bundle.get("eps_trend"),
            bundle.get("eps_revisions"),
            broker_targets_df=active_brokers_df,
            price=price,
        )
        inv_margin_alert = analyze_inventory_and_margin_alert(
            bundle["q_financials"], bundle["q_balance_sheet"], bundle["financials"], bundle["balance_sheet"]
        )
        kr_supply = get_cached_kr_supply_trend(kr_code6) if kr_code6 else {"ok": False}
        us_insiders = parse_us_insider_activity(bundle.get("insider_transactions")) if not kr_code6 else {"ok": False}
        quant_f = compute_piotroski_f_score(bundle["financials"], bundle["balance_sheet"], bundle["cashflow"])
        quant_z = compute_altman_z_score(metrics, bundle["financials"], bundle["balance_sheet"], sector=sector, industry=industry)
        quant_p = compute_quant_price_stats(bundle["hist_1y"], is_kr=bool(kr_code6))
        quant_mf = compute_quant_multifactor(metrics, quant_p, quant_f, quant_z, forecast, eps_rev)
        hist_for_bt = bundle.get("hist_long") if (isinstance(bundle.get("hist_long"), pd.DataFrame) and not bundle["hist_long"].empty) else bundle["hist_1y"]
        bench_ser = macro.get("ks_series") if kr_code6 else macro.get("sp_series")
        bench_nm = "코스피 지수" if kr_code6 else "S&P 500 지수"
        stock_bt = compute_stock_defense_backtest(
            hist_for_bt,
            macro_score_series=macro.get("macro_score_series"),
            is_kr=bool(kr_code6),
            bench_series=bench_ser,
            bench_name=bench_nm,
        )
        beginner_sim = compute_beginner_risk_simulation(hist_for_bt, stock_bt=stock_bt)

        # PEAD (어닝 서프라이즈 직후 추세 — Bernard & Thomas 1989) 산출
        eh_df_top = parse_earnings_surprise(bundle["earnings_history"], bundle["earnings_dates"])
        pead_info: dict = {"ok": False}
        if not eh_df_top.empty and "서프라이즈(%)" in eh_df_top.columns:
            surps = pd.to_numeric(eh_df_top["서프라이즈(%)"], errors="coerce").dropna()
            if not surps.empty:
                last_s = float(surps.iloc[-1])
                beats = int((surps.tail(4) > 0).sum())
                tot_q = int(len(surps.tail(4)))
                if last_s >= 5.0 and beats >= 3:
                    pead_info = {"ok": True, "badge": f"🔥 연속 서프라이즈 강세 (최근 {last_s:+.1f}% · {beats}/{tot_q}분기 상회)"}
                elif last_s > 0:
                    pead_info = {"ok": True, "badge": f"🟢 최근 분기 상회 ({last_s:+.1f}% · {beats}/{tot_q}분기 상회)"}
                elif last_s <= -5.0:
                    pead_info = {"ok": True, "badge": f"🔴 실적 어닝쇼크 주의 (최근 {last_s:+.1f}%)"}

        sector_char = detect_sector_characteristics(sector, industry)
        summary_5s = build_5sec_summary(
            display_name=display_name,
            metrics=metrics,
            all_results=all_results,
            forecast=forecast,
            tech=tech_signals,
            fair_val=fair_val,
            eps_rev=eps_rev,
        )
        buy_decision = build_buy_decision(
            display_name=display_name,
            metrics=metrics,
            all_results=all_results,
            moat=moat,
            forecast=forecast,
            tech=tech_signals,
            fair_val=fair_val,
            eps_rev=eps_rev,
            inv_margin_alert=inv_margin_alert,
            kr_supply=kr_supply,
            us_insiders=us_insiders,
            quant_f=quant_f,
            quant_z=quant_z,
            quant_p=quant_p,
            quant_mf=quant_mf,
            macro=macro,
            target_mean=target_mean,
            sector=sector,
            industry=industry,
            pead_info=pead_info,
        )

        # 상단 종목 타이틀 + 새로고침 (불필요한 이모지·긴 메타 줄 정리)
        hdr_l, hdr_r = st.columns([4.8, 0.95], vertical_alignment="center")
        with hdr_l:
            sec_sub = f"{sector} · {industry}" if industry else sector
            st.markdown(
                f"<div style='margin-top:0.35rem;'>"
                f"<span style='font-size:1.5rem; font-weight:800; letter-spacing:-0.02em;'>{html_lib.escape(display_name)}</span> "
                f"<span style='font-size:0.95rem; opacity:0.62; font-weight:600; margin-left:4px;'>{html_lib.escape(ticker)}</span>"
                f"<div style='font-size:0.83rem; opacity:0.62; margin-top:2px;'>{html_lib.escape(sec_sub)} · 결산 {html_lib.escape(str(metrics['annual_range']))} ({html_lib.escape(str(metrics['fin_currency']))}) · 기준 {html_lib.escape(str(bundle.get('fetched_at', '-')))}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with hdr_r:
            if st.button("새로고침", width="stretch", help="캐시를 비우고 최신 시세·재무 데이터를 다시 불러옵니다."):
                fetch_stock_bundle.clear()
                fetch_naver_kr_bundle.clear()
                get_cached_naver_world_fallback.clear()
                get_cached_naver_kr_full_fallback.clear()
                get_cached_sec_edgar_financials.clear()
                get_cached_kr_supply_trend.clear()
                get_cached_macro_weather.clear()
                fetch_peer_snapshot.clear()
                get_cached_dividend_catalog_live.clear()
                get_cached_top100_dividend_board.clear()
                st.rerun()

        # 사이클 업종(반도체·경기민감주)에서 호황 정점(TTM) 기준 사용 시 3~4년 평균 기준과 나란히 안내
        is_cyc_sector = bool(sector_char and any(k in sector_char.get("badge", "") for k in ("사이클", "반도체", "경기")))
        if is_cyc_sector and use_ttm and metrics.get("years_count", 0) >= 2:
            avg_alt_res = evaluate_all_experts(metrics, use_ttm=False)
            avg_ttm_s = sum(r["score"] for r in all_results) / len(all_results) if all_results else 0.0
            avg_hist_s = sum(r["score"] for r in avg_alt_res) / len(avg_alt_res) if avg_alt_res else 0.0
            if abs(avg_ttm_s - avg_hist_s) >= 5.0:
                st.info(
                    f"ℹ️ **사이클 업종 기준 비교 안내:** 최근 1년 호황(TTM) 24인 평균 **`{avg_ttm_s:.0f}점`** vs "
                    f"최근 {metrics['years_count']}년 평균 기준 **`{avg_hist_s:.0f}점`** — "
                    "상단 `시장 브리핑 · 채점 설정`에서 `3~4년 평균 기준`으로 바꾸면 사이클 착시를 제거한 보수적 점수로 볼 수 있습니다."
                )

        if not metrics["same_ccy"]:
            st.info(
                f"거래 통화({metrics['currency']})와 재무제표 통화({metrics['fin_currency']})가 다른 ADR 종목입니다. "
                "비율 지표 위주로 자동 환산했습니다."
            )

        # 핵심 의사결정 요약 카드 (토스증권 톤: 이중 박스 제거, 핵심 숫자 4개 + 한 줄 관문만 노출)
        max_w_badge_str = _fmt_max_w(buy_decision["rec_max_weight"])
        with st.container(border=True):
            badge_safe = html_lib.escape(buy_decision["action_badge"])
            headline_safe = html_lib.escape(buy_decision["action_headline"].replace("**", ""))
            accent = buy_decision["action_color"]
            st.html(
                f"""
                <div style="display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; gap:8px;
                            padding-bottom:0.65rem; margin-bottom:0.75rem; border-bottom:1px solid rgba(128,128,128,0.15);">
                    <div style="font-size:1.18rem; font-weight:800; color:{accent};">{badge_safe}</div>
                    <div style="font-size:0.84rem; font-weight:600; opacity:0.75;">5대 안전 관문 {buy_decision['pass_cnt']}/5 통과 · 최대 한도 {html_lib.escape(max_w_badge_str)}</div>
                </div>
                <div style="font-size:0.93rem; opacity:0.88; margin-bottom:0.85rem; line-height:1.5;">{headline_safe}</div>
                """
            )

            if buy_decision["hard_red_flags"]:
                st.error(
                    "치명적 결격 경보 (신규 매수 자동 차단)\n"
                    + "\n".join(f"- {rf}" for rf in buy_decision["hard_red_flags"])
                )

            pp = buy_decision["price_plan"]
            if pp["current"] is not None:
                if fair_val.get("ok"):
                    m_pct = float(fair_val["margin_pct"])
                    fv_delta = f"적정가 대비 {m_pct:+.1f}%"
                elif target_mean and price:
                    t_pct = (target_mean - price) / price * 100.0
                    fv_delta = f"목표가 대비 {t_pct:+.1f}%"
                else:
                    fv_delta = "현재 시세"
                pb_pct = f"-{abs((pp['pullback_1atr'] / pp['current'] - 1) * 100):.1f}% 눌림목" if (pp["pullback_1atr"] and pp["current"]) else "분할 기준가"
                st_pct = f"-{abs((pp['stop_2atr'] / pp['current'] - 1) * 100):.1f}% 이탈 시 축소" if (pp["stop_2atr"] and pp["current"]) else "손실 방어선"
                w_sub_txt = "신규 진입 보류" if buy_decision["rec_max_weight"] <= 0 else f"시장 주식비중 {eq_w}% 반영"
                if hasattr(st, "grid"):
                    with st.grid(4, min_column_width=142, gap="small"):
                        st.metric("현재 주가", pp["current_fmt"], fv_delta, delta_color="off")
                        st.metric("1차 분할매수가", pp["pullback_fmt"], pb_pct, delta_color="off")
                        st.metric("손절 · 비중축소선", pp["stop_fmt"], st_pct, delta_color="off")
                        st.metric("계좌 최대 한도", max_w_badge_str, w_sub_txt, delta_color="off")
                else:
                    p1, p2, p3, p4 = st.columns(4)
                    p1.metric("현재 주가", pp["current_fmt"], fv_delta, delta_color="off")
                    p2.metric("1차 분할매수가", pp["pullback_fmt"], pb_pct, delta_color="off")
                    p3.metric("손절 · 비중축소선", pp["stop_fmt"], st_pct, delta_color="off")
                    p4.metric("계좌 최대 한도", max_w_badge_str, w_sub_txt, delta_color="off")

            # (2) 5대 관문 상세 + 2대 보조 참고표 (상단 5대 관문 X/5와 100% 일치!) — 한 줄 요약 후 접이식 상세

            gates = buy_decision["gates"]
            g1, g2, g3, g4, g5 = gates[0], gates[1], gates[2], gates[3], gates[4]
            avg_exp_s = round(sum(r["score"] for r in all_results) / len(all_results)) if all_results else None

            def _plain_sig(status: str, ok_lbl: str, mid_lbl: str, bad_lbl: str) -> str:
                if status == "pass":
                    return f"🟢 {ok_lbl}"
                if status == "caution":
                    return f"🟡 {mid_lbl}"
                if status == "fail":
                    return f"🔴 {bad_lbl}"
                return "⚪ 확인 필요"

            # [관문 ①] 회사 체력 (돈 잘 버는 탄탄한 회사인가?)
            si_chk = f"{sector} {industry}".lower()
            is_bank_ui = any(k in si_chk for k in ("bank", "financial", "insurance", "은행", "금융", "보험"))
            is_reit_ui = any(k in si_chk for k in ("reit", "real estate", "리츠", "부동산"))
            q1_parts = []
            if is_bank_ui:
                roe_ui = metrics.get("ttm_roe") if (metrics.get("ttm_roe") is not None and pd.notna(metrics.get("ttm_roe"))) else metrics.get("avg_roe")
                if roe_ui is not None and pd.notna(roe_ui):
                    q1_parts.append(f"금융·은행 업종 기준 평가 (자기자본 수익률 {float(roe_ui):.1f}%)")
                else:
                    q1_parts.append("금융·은행 업종 전용 안전 기준으로 평가")
            elif is_reit_ui:
                dy_ui = metrics.get("div_yield_pct")
                opm_ui = metrics.get("ttm_opm")
                r_bits = []
                if dy_ui is not None and pd.notna(dy_ui):
                    r_bits.append(f"배당 연 {float(dy_ui):.1f}%")
                if opm_ui is not None and pd.notna(opm_ui):
                    r_bits.append(f"영업이익률 {float(opm_ui):.1f}%")
                q1_parts.append(f"부동산 리츠 업종 기준 평가 ({' · '.join(r_bits)})" if r_bits else "부동산 리츠 업종 전용 기준으로 평가")
            elif avg_exp_s is not None:
                q1_parts.append(f"투자 전문가 24인 평가 평균 {avg_exp_s}점")
            if quant_f.get("ok") and (quant_f.get("valid_cnt") or 0) >= 5:
                q1_parts.append(f"최근 수익·현금흐름 건전성 {quant_f['valid_cnt']}개 중 {quant_f['score']}개 합격")
            if not q1_parts:
                q1_parts.append(g1["evidence"])
            q1_row = {
                "구분 · 질문": "[관문 ①] 돈 잘 버는 탄탄한 회사인가?",
                "신호등": _plain_sig(g1["status"], "통과 (탄탄함)", "보통 · 점검", "미달 (부실 주의)"),
                "쉬운 풀이 (내 돈 기준)": " · ".join(q1_parts),
            }

            # [관문 ②] 미래 성장 (앞으로 2~3년 더 성장할까?)
            q2_parts = []
            if eps_rev.get("ok") and eps_rev.get("mode") == "eps":
                v_eps = eps_rev.get("verdict", "")
                if "상향" in v_eps:
                    q2_parts.append("증권사 이익 전망이 올라가는 중")
                elif "하향" in v_eps:
                    q2_parts.append("증권사 이익 전망이 내려가는 중(주의)")
                else:
                    q2_parts.append("증권사 이익 전망 큰 변화 없음")
            if forecast and forecast.get("ok"):
                r_cagr = forecast.get("rev_trend", {}).get("cagr")
                o_cagr = forecast.get("op_trend", {}).get("cagr")
                if r_cagr is not None:
                    q2_parts.append(f"앞으로 3년 매출 연 {r_cagr:+.1f}% 예상")
                elif o_cagr is not None:
                    q2_parts.append(f"앞으로 3년 이익 연 {o_cagr:+.1f}% 예상")
            if pead_info.get("ok"):
                if "🔥" in pead_info["badge"] or "🟢" in pead_info["badge"]:
                    q2_parts.append("최근 분기 실적도 예상보다 좋음")
                elif "🔴" in pead_info["badge"]:
                    q2_parts.append("최근 분기 실적 예상 하회(주의)")
            if not q2_parts:
                q2_parts.append("미래 실적 전망 데이터 부족(보수적 접근)")
            q2_row = {
                "구분 · 질문": "[관문 ②] 앞으로 2~3년 더 성장할까?",
                "신호등": _plain_sig(g2["status"], "통과 (성장 기대)", "보합 · 선별", "미달 (역성장 주의)"),
                "쉬운 풀이 (내 돈 기준)": " · ".join(q2_parts),
            }

            # [관문 ③] 지금 가격 (지금 주가가 싼 편인가?)
            q3_parts = []
            if fair_val.get("ok"):
                mp = float(fair_val["margin_pct"])
                if mp >= 15:
                    q3_parts.append(f"추정 적정 가격보다 낮은 싼 구간 (상승 여력 +{mp:.1f}%)")
                elif mp >= -10:
                    q3_parts.append(f"추정 적정 가격과 비슷한 적정 수준 ({mp:+.1f}%)")
                else:
                    q3_parts.append(f"추정 적정 가격보다 약 {abs(mp):.1f}% 비싼 편")
            if target_mean and price:
                tp_gap = (target_mean - price) / price * 100.0
                if tp_gap >= 0:
                    q3_parts.append(f"증권사 평균 목표가까지 +{tp_gap:.1f}% 여력")
                else:
                    q3_parts.append(f"증권사 평균 목표가보다 {abs(tp_gap):.1f}% 높은 편")
            if not q3_parts:
                q3_parts.append("적정 가격 계산 데이터 부족(보수적 접근)")
            q3_row = {
                "구분 · 질문": "[관문 ③] 지금 주가가 싼 편인가?",
                "신호등": _plain_sig(g3["status"], "통과 (할인 · 싼 편)", "보통 · 적정 가격대", "미달 (고평가 주의)"),
                "쉬운 풀이 (내 돈 기준)": " · ".join(q3_parts),
            }

            # [관문 ④] 타이밍 (지금 사도 되는 주가 흐름인가?)
            d200 = tech_signals.get("dist_ma200") if tech_signals.get("ok") else None
            if d200 is not None:
                if d200 > 25:
                    q4_txt = f"최근 1년 평균 주가보다 +{d200:.1f}% 급등한 과열 상태 — 추격 매수 금지, 눌림목 대기"
                elif d200 >= 0:
                    q4_txt = f"최근 1년 평균 주가보다 +{d200:.1f}% 위에서 안정적으로 상승 중인 흐름"
                else:
                    q4_txt = f"최근 1년 평균 주가보다 {d200:.1f}% 아래(떨어지는 중) — 1~3번이 탄탄할 때만 소액 분할"
            else:
                q4_txt = "장기 추세 데이터 부족 — 천천히 나눠서 분할 매수 권장"
            q4_row = {
                "구분 · 질문": "[관문 ④] 지금 사도 되는 흐름(타이밍)인가?",
                "신호등": _plain_sig(g4["status"], "통과 (흐름 양호)", "흔들림 · 분할", "미달 (하락·과열 주의)"),
                "쉬운 풀이 (내 돈 기준)": q4_txt,
            }

            # [관문 ⑤] 흔들림·손실 위험 (관문 g5["status"]와 100% 통일!)
            if beginner_sim.get("ok") and beginner_sim.get("drop20_ls_pct") is not None:
                d20_v = beginner_sim["drop20_ls_pct"]
                uw_v = beginner_sim["uw_months"]
                uw_un = beginner_sim["uw_unrec"]
                uw_note = f"고점 물림 시 {uw_v:.0f}개월째 미회복!" if uw_un else f"최악 물림 시 본전 회복 최대 {uw_v:.0f}개월"
                q5_txt = f"몰빵 시 1년 내 -20%↑ 급락 확률 {d20_v:.1f}% · {uw_note} · 계좌 {max_w_badge_str}만 권장"
            else:
                q5_txt = f"{g5['evidence']} · 계좌 {max_w_badge_str}만 권장"
            q5_row = {
                "구분 · 질문": "[관문 ⑤] 주가 흔들림을 버틸 수 있나?",
                "신호등": _plain_sig(g5["status"], "통과 (비교적 잔잔)", "보통 변동성 · 분할", "미달 (급등락 주의)"),
                "쉬운 풀이 (내 돈 기준)": q5_txt,
            }

            # [참고 ①] 부채·파산 안전성 (빚 때문에 망할 위험은 없나?)
            ic_v = metrics.get("interest_cov")
            nd_v = metrics.get("net_debt_ebitda")
            sh_y = metrics.get("shareholder_yield_pct")
            q6_parts = []
            if ic_v is not None and pd.notna(ic_v):
                if float(ic_v) >= 8.0:
                    q6_parts.append(f"번 돈으로 이자 갚기 매우 여유({float(ic_v):.1f}배)")
                elif float(ic_v) >= 3.0:
                    q6_parts.append(f"이자 감당 양호({float(ic_v):.1f}배)")
                else:
                    q6_parts.append(f"이자 부담 큼({float(ic_v):.1f}배 · 주의)")
            if nd_v is not None and pd.notna(nd_v):
                if float(nd_v) <= 0:
                    q6_parts.append("빚보다 가진 현금이 더 많은 무차입 우량 구조")
                elif float(nd_v) <= 2.5:
                    q6_parts.append(f"영업 현금으로 약 {float(nd_v):.1f}년이면 빚 상환 가능")
                else:
                    q6_parts.append(f"빚 상환에 영업 현금 약 {float(nd_v):.1f}년 소요(부담)")
            if sh_y is not None and pd.notna(sh_y) and float(sh_y) >= 2.0:
                q6_parts.append(f"배당·자사주 환원 연 {float(sh_y):.1f}%")
            if not q6_parts or (is_bank_ui and ic_v is None and nd_v is None):
                if is_bank_ui:
                    q6_parts.insert(0, "은행·금융업은 예금·대출 구조라 일반 부채비율 대신 수익성·배당으로 안전성 점검")
                elif is_reit_ui:
                    q6_parts.insert(0, "부동산 리츠는 담보대출 구조라 배당 여력·영업이익률로 안전성 점검")
                elif quant_z.get("ok"):
                    q6_parts.append(f"파산 위험도 점검: {quant_z['zone']}")
                else:
                    q6_parts.append("일반 부채 데이터 미제공 — 수익성·현금흐름으로 안전성 확인")
            if (ic_v is not None and pd.notna(ic_v) and float(ic_v) < 2.0) or (nd_v is not None and pd.notna(nd_v) and float(nd_v) > 4.0):
                q6_sig = "🔴 빚 부담 주의"
            elif (nd_v is not None and pd.notna(nd_v) and float(nd_v) <= 1.0) or (ic_v is not None and pd.notna(ic_v) and float(ic_v) >= 8.0):
                q6_sig = "🟢 매우 안전"
            else:
                q6_sig = "🟡 보통 · 양호"
            q6_row = {
                "구분 · 질문": "[참고 ①] 빚 때문에 망할 위험은 없나?",
                "신호등": q6_sig,
                "쉬운 풀이 (내 돈 기준)": " · ".join(q6_parts),
            }

            # [참고 ②] 지수 ETF 대비 실력
            beginner_rows = [q1_row, q2_row, q3_row, q4_row, q5_row, q6_row]
            if stock_bt.get("ok") and stock_bt.get("bench", {}).get("ok"):
                bm = stock_bt["bench"]
                yr_txt = f"{stock_bt['years']:.1f}년"
                if bm["alpha_cagr"] >= 2.0:
                    q7_sig = "🟢 지수보다 강함"
                    q7_txt = f"최근 {yr_txt} 동안 {bm['name']}보다 매년 +{bm['alpha_cagr']:.1f}%p 더 수익을 냈습니다"
                elif bm["alpha_cagr"] >= 0:
                    q7_sig = "🟡 지수와 비슷"
                    q7_txt = f"최근 {yr_txt} 동안 {bm['name']}과 비슷한 성과 (연 {bm['alpha_cagr']:+.1f}%p)"
                else:
                    q7_sig = "🔴 지수보다 부진"
                    q7_txt = f"최근 {yr_txt} 동안 {bm['name']}보다 매년 {bm['alpha_cagr']:.1f}%p 뒤처짐 — 그냥 지수 ETF가 더 안전할 수 있음"
                beginner_rows.append({
                    "구분 · 질문": f"[참고 ②] 그냥 {bm['name']} ETF보다 나은가?",
                    "신호등": q7_sig,
                    "쉬운 풀이 (내 돈 기준)": q7_txt,
                })

            _gate_icon = {"pass": "🟢", "caution": "🟡", "fail": "🔴"}
            gate_chips = "  ·  ".join(f"{_gate_icon.get(g['status'], '⚪')} {g['title']}" for g in gates)
            st.markdown(f"<div style='margin-top:0.55rem; font-size:0.88rem;'><b>5대 관문</b> &nbsp; {gate_chips}</div>", unsafe_allow_html=True)

            hg = buy_decision["holder_guide"]
            with st.expander("판정 근거 · 5대 관문 상세표 · 보유자 가이드", expanded=False):
                st.markdown(f"**분할 실행 원칙:** `{buy_decision['split_plan']}`")
                _mobile_df(pd.DataFrame(beginner_rows), pin_col="구분 · 질문")
                s_l, s_r = st.columns(2)
                with s_l:
                    if buy_decision["conflicts"]:
                        st.markdown("**주의 요인 (신호 충돌)**")
                        for cf_txt in buy_decision["conflicts"][:3]:
                            st.markdown(f"- {cf_txt}")
                    else:
                        st.markdown("**핵심 강점**")
                        for st_txt in summary_5s["strengths"][:3]:
                            st.markdown(f"- {st_txt}")
                with s_r:
                    st.markdown("**매수 · 비중 확대 전 확인 조건**")
                    for tr_txt in buy_decision["triggers"][:3]:
                        st.markdown(f"- {tr_txt}")
                st.markdown(f"**이미 보유 중이라면 ({hg['badge']}):** {hg['action']}")
                for hc in hg["checks"]:
                    st.markdown(f"- {hc}")

        _tab_labels = [
            "안전성 · 백테스트",
            "가치 · 재무",
            "대가 · 독점력",
            "배당",
            "배당 TOP 100·50",
            "기관 리서치 (v2.2)",
            "미래산업 · 유튜브",
        ]
        _tabs_lazy_ok = False
        try:
            tab_backtest, tab_value, tab_experts, tab_dividend, tab_div_top100, tab_v22, tab_future = st.tabs(
                _tab_labels,
                key="main_analysis_tabs",
                on_change="rerun",
            )
            _tabs_lazy_ok = True
        except TypeError:
            tab_backtest, tab_value, tab_experts, tab_dividend, tab_div_top100, tab_v22, tab_future = st.tabs(_tab_labels)

        with tab_value:
            _val_view = _seg_choice("가치·재무 보기", ["적정주가 · 타이밍", "실적 추이 · 3년 전망", "기업 정보 · 목표주가"], key="val_sub_view")
        with tab_experts:
            _exp_view = _seg_choice("대가·독점력 보기", ["독점력 · 핵심 체력", "24인 투자 대가"], key="exp_sub_view")

        _null_ctx = __import__("contextlib").nullcontext()
        tab_leading = tab_value if _val_view == "적정주가 · 타이밍" else _null_ctx
        tab_trend = tab_value if _val_view == "실적 추이 · 3년 전망" else _null_ctx
        tab_company = tab_value if _val_view == "기업 정보 · 목표주가" else _null_ctx
        tab_moat = tab_experts if _exp_view == "독점력 · 핵심 체력" else _null_ctx
        tab_scores = tab_experts if _exp_view == "24인 투자 대가" else _null_ctx

        # ═════════════════════════════════════════════════════════════════════
        # [탭 1] 24인 대가·애널리스트 점수 카드 + 리스크 방지 상세 근거 팝업
        # ═════════════════════════════════════════════════════════════════════
        with tab_scores:
            if _exp_view != "24인 투자 대가":
                pass
            elif not filtered:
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
                        _gap()
                        st.subheader(f"🔍 {clicked_expert['flag']} {clicked_expert['name']} 상세 분석")
                        render_expert_detail_body(clicked_expert, company_label)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 2] 5년 자본 방어 백테스트 · 재무 안전성(F/Z-Score) · ATR 손절 계산기
        # ═════════════════════════════════════════════════════════════════════
        with tab_backtest:
            _bt_view = _seg_choice("안전성 메뉴", ["매수 수량 · 손절 계산기", "5년 하락장 백테스트", "재무 건전성 (F·Z)"], key="bt_sub_view")
            if _bt_view == "매수 수량 · 손절 계산기":
                # ── (3) ATR 기반 실전 손절·익절 & 계좌 비중 계산기 ───────────────
                st.markdown("#### 내 계좌 맞춤 손절가 · 익절가 · 적정 매수 수량 계산기")
                if quant_p.get("ok"):
                    def _render_position_sizer():
                        is_kr_ccy = (ccy == "KRW")
                        def_cap = 10_000_000 if is_kr_ccy else 10_000
                        step_cap = 1_000_000 if is_kr_ccy else 1_000
                        p_l, p_r = st.columns(2)
                        with p_l:
                            cap = st.number_input(
                                f"총 투자 원금 ({ccy})",
                                min_value=100 if not is_kr_ccy else 100_000,
                                value=def_cap,
                                step=step_cap,
                                key=f"q_cap_{ticker}",
                            )
                        with p_r:
                            risk_pct = st.slider(
                                "1회 매매 최대 허용 손실률 (계좌 대비 %)",
                                min_value=0.5,
                                max_value=5.0,
                                value=1.5,
                                step=0.5,
                                key=f"q_risk_{ticker}",
                            )

                        atr_v = quant_p["atr_14"]
                        base_px = float(price) if (price and price > 0) else float(quant_p["price"])
                        stop_2 = max(base_px - 2.0 * atr_v, 0.0)
                        stop_3 = max(base_px - 3.0 * atr_v, 0.0)
                        tp_2r = base_px + 4.0 * atr_v
                        tp_3r = base_px + 6.0 * atr_v
                        stop_dist = max(2.0 * atr_v, 1e-6)
                        max_loss_amt = float(cap) * (risk_pct / 100.0)
                        raw_shares = max_loss_amt / stop_dist
                        max_w_pct = float(buy_decision["rec_max_weight"])
                        max_vol_amt = float(cap) * (max_w_pct / 100.0)
                        rec_amt = 0.0 if (buy_decision["action_code"] == "AVOID" or max_w_pct <= 0) else min(raw_shares * base_px, max_vol_amt)
                        rec_shares = int(rec_amt // base_px) if base_px > 0 else 0

                        if hasattr(st, "grid"):
                            with st.grid(4, min_column_width=136, gap="small"):
                                st.metric("14일 ATR (일간 변동폭)", format_price_val(atr_v, ccy), f"현재가 대비 {quant_p['atr_pct']:.2f}%", delta_color="off")
                                st.metric("권장 1차 손절가 (2×ATR)", format_price_val(stop_2, ccy), f"2차(3×ATR) {format_price_val(stop_3, ccy)}", delta_color="off")
                                st.metric("권장 익절가 (손익비 1:2)", format_price_val(tp_2r, ccy), f"1:3 목표 {format_price_val(tp_3r, ccy)}", delta_color="off")
                                st.metric("권장 매수 수량 · 금액", f"{rec_shares:,}주", f"약 {format_price_val(rec_shares * base_px, ccy)}", delta_color="off")
                        else:
                            a1, a2, a3, a4 = st.columns(4)
                            a1.metric("14일 ATR", format_price_val(atr_v, ccy))
                            a2.metric("1차 손절가 (2×ATR)", format_price_val(stop_2, ccy))
                            a3.metric("권장 익절가 (1:2)", format_price_val(tp_2r, ccy))
                            a4.metric("권장 수량", f"{rec_shares:,}주")

                        max_w_txt = _fmt_max_w(max_w_pct)
                        if buy_decision["action_code"] == "AVOID" or max_w_pct <= 0:
                            st.warning(
                                "⛔ 현재 **'🔴 매수 보류'** 판정 종목이므로 안전 기준상 **신규 매수 권장 수량은 0주**입니다. "
                                "펀더멘털·추세 회복 신호가 뜬 뒤 재계산하세요."
                            )
                        elif rec_shares == 0 and base_px > 0:
                            eff_ratio = min(max_w_pct / 100.0, (risk_pct / 100.0) / max((2.0 * atr_v) / base_px, 1e-6))
                            need_cap = math.ceil(base_px / max(eff_ratio, 1e-6))
                            st.info(
                                f"ℹ️ **0주로 나온 이유:** 현재 1주 가격({format_price_val(base_px, ccy)})이 "
                                f"안전 한도 금액({format_price_val(rec_amt, ccy)} · 비중 {max_w_txt} 또는 1회 손실 {format_price_val(max_loss_amt, ccy)})보다 비싸서 온전한 1주를 살 수 없습니다. "
                                f"1주 이상 안전 매수하려면 총 투자 원금을 **약 {format_price_val(need_cap, ccy)} 이상**으로 늘리거나, "
                                "**소수점 분할 매수** 또는 **지수 ETF 대체**를 권장합니다."
                            )
                        st.caption(
                            f"💡 1차 손절가 이탈 시 최대 손실이 계좌의 **{risk_pct:.1f}%** ({format_price_val(max_loss_amt, ccy)})를 넘지 않으면서, "
                            f"오늘 매크로·변동성 반영 최대 비중(**{max_w_txt}**) 한도로 자동 계산된 안전 매수 규모입니다."
                        )

                    if hasattr(st, "fragment"):
                        st.fragment(_render_position_sizer)()
                    else:
                        _render_position_sizer()
                else:
                    st.info("1년 일봉 시세 데이터가 부족해 ATR 손절·비중 계산기를 산출할 수 없습니다.")

            elif _bt_view == "5년 하락장 백테스트":
                # ── (1) 이 종목 하락장 기준 5년 자본 방어 백테스트 ─────────────────
                st.markdown("#### 하락장 기준 5년 자본 방어 백테스트 (미래참조 차단 · 왕복 0.2% 비용 반영)")
                if stock_bt.get("ok"):
                    st.caption(
                        f"전체 평가 구간: **{stock_bt['period_label']}** · 최악의 폭락기(**`{stock_bt['worst_period_str']}`**) 및 **2022년 폭락장**에서 "
                        "방어 전략이 실제로 원금을 얼마나 지켜냈는지 비교합니다. *(일간 휩소 방지를 위해 월말 리밸런싱 기준)*"
                    )
                    with st.container(border=True):
                        st.markdown(f"**현재 방어 시그널:** {stock_bt['curr_defense_signal']}")
                        if stock_bt.get("bench", {}).get("ok"):
                            st.markdown(f"**시장 지수 대비 상대강도:** {stock_bt['bench']['rs_badge']}")
                        st.markdown(stock_bt["verdict"])
                        _mobile_df(stock_bt["summary_df"])

                    c_dd5 = make_5y_dd_chart(stock_bt["dd_df"])
                    if c_dd5 is not None:
                        st.altair_chart(c_dd5, width="stretch")

                    c_eq5 = make_5y_defense_chart(stock_bt["eq_df"], stock_bt["period_label"])
                    if c_eq5 is not None:
                        st.altair_chart(c_eq5, width="stretch")
                    st.caption(
                        "※ 배당 재투자 포함(수정주가 기준) · 매매 수수료/세금 왕복 0.2% 반영 (금융소득세·양도세·환차손 미반영 · "
                        "현재 시점에 잘 오른 종목을 사후 조회할 경우 생존·선택 편향이 반영될 수 있습니다.)"
                    )
                else:
                    st.info("장기 일봉 주가 데이터가 부족해 5년 백테스트를 산출할 수 없습니다.")


            else:
                # ── (2) 재무 부실·파산 방어 공식 (피오트로스키 F-Score & 알트만 Z-Score)
                st.markdown("#### 재무 부실 · 파산 방어 체크 (피오트로스키 F-Score & 알트만 Z-Score)")
                fz_l, fz_r = st.columns(2)
                with fz_l:
                    with st.container(border=True):
                        st.markdown("#### 피오트로스키 F-Score (9점 만점)")
                        st.metric("F-Score 판정", quant_f["grade"])
                        st.caption("수익성(4) · 재무건전성(3) · 영업효율(2) 9개 항목 중 2점 이하는 부실 경고")
                with fz_r:
                    with st.container(border=True):
                        st.markdown("#### 알트만 Z-Score (파산 위험 지수)")
                        z_disp = f"{quant_z['z']:.2f}" if quant_z.get("ok") else "-"
                        st.metric("Z-Score 수치", z_disp, quant_z["zone"], delta_color="off")
                        st.caption("2.99 이상 = 안전 지대 · 1.81~2.99 = 경계 지대 · 1.81 미만 = 부실 경보")

                if not quant_f["df"].empty:
                    with st.expander("📋 피오트로스키 F-Score 9개 항목 상세 채점표 보기"):
                        _mobile_df(quant_f["df"])


        # ═════════════════════════════════════════════════════════════════════
        # [탭 3] 선행지표 종합 · 자체 적정주가 · 스마트머니 수급 · 타이밍 분석
        # ═════════════════════════════════════════════════════════════════════
        with tab_leading:
            if _val_view == '적정주가 · 타이밍':
                # ── (1) 자체 적정주가 (내재가치 밴드 & 안전마진) ──────────────────
                st.markdown("#### 자체 적정주가 (내재가치 추정) & 안전마진")
                if fair_val.get("ok"):
                    with st.container(border=True):
                        st.markdown(f"#### {fair_val['verdict']}")
                        if hasattr(st, "grid"):
                            with st.grid(4, min_column_width=150, gap="small"):
                                st.metric("현재가", format_price_val(price, ccy))
                                st.metric("하단 추정가 (보수 밴드)", format_price_val(fair_val["low"], ccy))
                                st.metric("중간 추정가 (기준 밴드)", format_price_val(fair_val["mid"], ccy), f"{fair_val['margin_pct']:+.1f}%")
                                st.metric("상단 추정가 (낙관 밴드)", format_price_val(fair_val["high"], ccy))
                        else:
                            fv1, fv2, fv3, fv4 = st.columns(4)
                            fv1.metric("현재가", format_price_val(price, ccy))
                            fv2.metric("하단 추정가", format_price_val(fair_val["low"], ccy))
                            fv3.metric("중간 추정가", format_price_val(fair_val["mid"], ccy), f"{fair_val['margin_pct']:+.1f}%")
                            fv4.metric("상단 추정가", format_price_val(fair_val["high"], ccy))

                        model_rows = [
                            {
                                "산출 모델": m_nm,
                                "하단 추정가": format_price_val(lo, ccy),
                                "중간 추정가": format_price_val(mi, ccy),
                                "상단 추정가": format_price_val(hi, ccy),
                            }
                            for m_nm, lo, mi, hi in fair_val["models"]
                        ]
                        _mobile_df(pd.DataFrame(model_rows), pin_col="산출 모델")
                        extra_note = f" {fair_val['divergence_note']}" if fair_val.get("divergence_note") else ""
                        peak_warn = " (주의: 호황 피크 이익 기반 계산 시 시장이 미래 이익 감소를 선반영해 적정가가 높게 보일 수 있습니다.)" if fair_val["margin_pct"] >= 50.0 else ""
                        st.caption(f"※ 업종별 적정 PER·배당할인(DDM)·5년 FCF DCF 내재가치를 합산한 모델 추정 범위이며 '하단 추정가'도 현재가보다 높을 수 있습니다.{peak_warn}{extra_note}")
                else:
                    st.info("적자 또는 재무 데이터 부족으로 자체 적정주가를 산출할 수 없습니다.")

                _gap()

                # ── (2) 애널리스트 EPS 추정치 변화 (월가 최강 선행지표) ──────────
                st.markdown("#### 애널리스트 실적 추정치 변화 (EPS Revision)")
                with st.container(border=True):
                    st.markdown(f"#### {eps_rev['verdict']}")
                    st.caption(eps_rev["desc"])
                    if eps_rev.get("ok") and not eps_rev["df"].empty:
                        _mobile_df(eps_rev["df"])

                _gap()

                # ── (3) 스마트머니 수급 (국내 외국인·기관 / 미국 내부자 매매) ──────
                st.markdown("#### 스마트머니 수급 선행 신호")
                if kr_code6:
                    if kr_supply.get("ok"):
                        with st.container(border=True):
                            st.markdown(f"#### {kr_supply['verdict']}")
                            if hasattr(st, "grid"):
                                with st.grid(4, min_column_width=145, gap="small"):
                                    st.metric("외국인 최근 5일", f"{kr_supply['foreign_5d']:+,d}주")
                                    st.metric("기관 최근 5일", f"{kr_supply['organ_5d']:+,d}주")
                                    st.metric(f"외국인 {kr_supply['days']}일 누적", f"{kr_supply['foreign_sum']:+,d}주")
                                    st.metric(f"기관 {kr_supply['days']}일 누적", f"{kr_supply['organ_sum']:+,d}주")
                            else:
                                k1, k2, k3, k4 = st.columns(4)
                                k1.metric("외국인 최근 5일", f"{kr_supply['foreign_5d']:+,d}주")
                                k2.metric("기관 최근 5일", f"{kr_supply['organ_5d']:+,d}주")
                                k3.metric(f"외국인 {kr_supply['days']}일 누적", f"{kr_supply['foreign_sum']:+,d}주")
                                k4.metric(f"기관 {kr_supply['days']}일 누적", f"{kr_supply['organ_sum']:+,d}주")
                            c_sup = make_kr_supply_chart(kr_supply["df"])
                            if c_sup is not None:
                                st.altair_chart(c_sup, width="stretch")
                    else:
                        st.info("네이버 외국인·기관 수급 데이터를 불러오지 못했습니다.")
                else:
                    if us_insiders.get("ok"):
                        with st.container(border=True):
                            st.markdown(f"#### {us_insiders['verdict']}")
                            st.caption("※ 미국 임원의 정기 스톡옵션 매도는 흔하므로, '직접 장내 매수(Buy)' 여부가 가장 강한 호재 신호입니다.")
                            _mobile_df(us_insiders["df"])
                    else:
                        st.info("이 종목의 최근 임원·내부자 매매 공시 내역이 무료 API에 등록되어 있지 않습니다.")

                _gap()

                # ── (4) 재고자산 & 분기 마진 조기경보 ─────────────────────────────
                st.markdown("#### 분기 마진 · 재고자산 조기경보")
                al_l, al_r = st.columns(2)
                with al_l:
                    with st.container(border=True):
                        st.markdown("#### 분기 수익성 마진 변화 (QoQ)")
                        st.markdown(f"**{inv_margin_alert['margin_badge']}**")
                        st.caption("영업이익이 꺾이기 전에 분기 매출총이익률(GPM)과 영업이익률이 먼저 반응합니다.")
                with al_r:
                    with st.container(border=True):
                        st.markdown("#### 재고 증가율 vs 매출 증가율")
                        st.markdown(f"**{inv_margin_alert['inv_badge']}**")
                        st.caption("제조·반도체·유통주는 재고가 매출보다 15%p 이상 빠르게 늘면 1~2분기 뒤 실적 둔화 위험이 커집니다.")

                _gap()

                # ── (5) 기술적 진입 타이밍 (RSI 14일 · 200일선 · 거래량) ──────────
                st.markdown("#### 기술적 진입 타이밍 (RSI · 200일 장기 추세선)")
                if tech_signals.get("ok"):
                    with st.container(border=True):
                        st.markdown(f"**진단:** {tech_signals['timing_summary']}")
                        if hasattr(st, "grid"):
                            with st.grid(4, min_column_width=145, gap="small"):
                                st.metric("RSI (14일)", f"{tech_signals['rsi']:.1f}", tech_signals["rsi_badge"], delta_color="off")
                                st.metric("장기 추세", tech_signals["trend_badge"].split(" (")[0], f"200일선 대비 {tech_signals['dist_ma200']:+.1f}%" if tech_signals["dist_ma200"] is not None else None, delta_color="off")
                                st.metric("20일선 이격도", f"{tech_signals['dist_ma20']:+.1f}%" if tech_signals["dist_ma20"] is not None else "-")
                                st.metric("최근 거래량 강도", f"{tech_signals['vol_ratio']:.2f}배" if tech_signals["vol_ratio"] is not None else "-", "5일 평균 / 20일 평균", delta_color="off")
                        else:
                            t1, t2, t3, t4 = st.columns(4)
                            t1.metric("RSI (14일)", f"{tech_signals['rsi']:.1f}")
                            t2.metric("장기 추세", tech_signals["trend_badge"].split(" (")[0])
                            t3.metric("20일선 이격도", f"{tech_signals['dist_ma20']:+.1f}%" if tech_signals["dist_ma20"] is not None else "-")
                            t4.metric("거래량 강도", f"{tech_signals['vol_ratio']:.2f}배" if tech_signals["vol_ratio"] is not None else "-")
                        c_price_lead = make_price_ma_chart(bundle["hist_1y"], ccy)
                        if c_price_lead is not None:
                            st.altair_chart(c_price_lead, width="stretch")
                else:
                    st.info("주가 일봉 데이터가 부족해 기술적 타이밍 지표를 산출할 수 없습니다.")

        # ═════════════════════════════════════════════════════════════════════
        # [탭 3] 향후 3년 전망 · 재무 추세 차트 & 원본 데이터 검증
        # ═════════════════════════════════════════════════════════════════════
        with tab_trend:
            if _val_view == '실적 추이 · 3년 전망':
                # ── 3-1. 향후 3년 매출액 · 영업이익 전망 & 추세 판정 ───────────────
                st.markdown("#### 향후 3년 매출액 · 영업이익 전망 & 추세 분석")
                if forecast.get("ok"):
                    fc_df = forecast["df"]
                    fc_ccy = forecast["fin_currency"]
                    st.caption(f"산출 근거: {forecast['source_summary']} (통화: {fc_ccy})")

                    ft_l, ft_r = st.columns(2)
                    with ft_l:
                        with st.container(border=True):
                            st.markdown("##### 향후 3년 매출액 추세")
                            st.markdown(f"### {forecast['rev_trend']['label']}")
                            st.caption(forecast["rev_trend"]["desc"])
                    with ft_r:
                        with st.container(border=True):
                            st.markdown("##### 향후 3년 영업이익 추세")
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
                    _mobile_df(pd.DataFrame(fc_rows), pin_col="기간")
                else:
                    st.info("이 종목은 무료 금융 API에서 향후 실적 컨센서스 및 추세 전망을 산출할 데이터가 부족합니다.")

                _gap()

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

                    _gap()

                    st.markdown(f"##### 연도별 + TTM 핵심 재무 요약표 (통화: {fin_ccy})")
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
                    _mobile_df(pd.DataFrame(display_rows), pin_col="기간")

                # 한국 종목인 경우 네이버 금융 공식 최신 연간 실적 & 향후 컨센서스 추가 표시
                if naver_bundle and not naver_bundle["naver_finance_df"].empty:
                    st.markdown("#### 🇰🇷 네이버 금융 공식 연간 실적 & 증권사 컨센서스 예상치 (단위: 억원, %, 배)")
                    _mobile_df(naver_bundle["naver_finance_df"])

                with st.expander("🔎 원본 데이터 및 계산식 검증 (네이버금융·토스·Yahoo 대조용)"):
                    st.markdown(
                        "- **미국식 부채비율** (Debt/Equity)은 `유이자 차입금 / 자본총계`이며, **한국 네이버금융식 부채비율**은 `총부채 / 자본총계`입니다.\n"
                        "- **ROIC**는 재무제표 원본의 `NOPAT(영업이익 × (1 - 실효세율)) / 투하자본(Invested Capital)`으로 직접 산출했습니다.\n"
                        "- **배당수익률**은 Yahoo 요약 필드의 100배 단위 오류를 피하기 위해 최근 12개월 실제 지급 배당금 합계로 계산했습니다."
                    )
                    audit_df = pd.DataFrame([{"검증 항목": k, "산출 수치": v} for k, v in raw_audit.items()])
                    st.dataframe(audit_df, width="stretch", hide_index=True)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 3] 기업 정보 · 독점력(해자) · 증권사별 목표주가 · 추가 인사이트
        # ═════════════════════════════════════════════════════════════════════
        with tab_company:
            if _val_view == '기업 정보 · 목표주가':
                # ── 3-1. 기업명 · 기본 프로필 · 뭐하는 회사인지 ──────────────────
                st.markdown(f"#### {display_name} ({ticker})")
                tags = build_company_tags(info, metrics, moat)
                if tags:
                    st.markdown(" &nbsp; ".join(f"`{t}`" for t in tags))

                prof_l, prof_r = st.columns([1.15, 1.85])
                with prof_l:
                    with st.container(border=True):
                        st.markdown("##### 기업 기본 정보")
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
                        st.markdown("##### 뭐하는 회사인가요? (비즈니스 모델)")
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

                st.caption("💡 이 기업의 **주력 사업 점유율 · 정량 독점력(경제적 해자) · 재산 보호 추천 핵심 지표**는 오른쪽 **👑 독점력 · 시장지위** 탭에서 한눈에 볼 수 있습니다.")

                _gap()

                # ── 3-3. 증권사별 개별 목표주가 (최대 20~30개 증권사) & 애널리스트 평가 ──
                st.markdown("#### 증권사별 목표주가 & 최근 애널리스트 평가")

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
                        st.metric(op_metric[0], op_metric[1], op_metric[2], delta_color="off")
                        st.metric("조회된 증권사 수", broker_cnt_str)
                        st.metric("최저 목표가", format_price_val(low_t, ccy))
                        st.metric("평균 목표가", format_price_val(mean_t, ccy), mean_delta)
                        st.metric("최고 목표가", format_price_val(high_t, ccy), high_delta)
                else:
                    a1, a2, a3, a4, a5 = st.columns(5)
                    a1.metric(op_metric[0], op_metric[1], op_metric[2], delta_color="off")
                    a2.metric("조회된 증권사 수", broker_cnt_str)
                    a3.metric("최저 목표가", format_price_val(low_t, ccy))
                    a4.metric("평균 목표가", format_price_val(mean_t, ccy), mean_delta)
                    a5.metric("최고 목표가", format_price_val(high_t, ccy), high_delta)

                if not active_brokers_df.empty:
                    st.markdown(
                        f"##### 증권사별 최신 목표주가 ({'국내 증권사 네이버 리서치 실시간 연동' if (kr_code6 and not kr_brokers_df.empty) else '글로벌 월가 IB 최신 목표가'})"
                    )
                    c_brokers = make_broker_targets_bar_chart(active_brokers_df, price, ccy)
                    if c_brokers is not None:
                        st.altair_chart(c_brokers, width="stretch")

                    if kr_code6 and not kr_brokers_df.empty:
                        show_broker_cols = ["증권사", "목표주가", "상승여력", "투자의견", "날짜", "리포트 제목", "링크"]
                        _mobile_df(
                            kr_brokers_df[show_broker_cols],
                            pin_col="증권사",
                            extra_config={"링크": st.column_config.LinkColumn("원문", display_text="리포트 보기")} if hasattr(st, "column_config") else None,
                        )
                    else:
                        show_broker_cols = ["증권사", "목표주가", "상승여력", "조정", "이전 목표가", "투자의견", "날짜"]
                        _mobile_df(global_brokers_df[show_broker_cols], pin_col="증권사")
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
                            st.markdown("##### 최근 글로벌 IB 투자의견·목표가 변경 이력")
                            _mobile_df(ud_df)

                _gap()

                # ── 3-4. 추가 투자 핵심 인사이트 (주가 추세 · 어닝 서프라이즈 · 리스크/수급 · 뉴스)
                st.markdown("#### 추가 투자 핵심 인사이트")

                ins_l, ins_r = st.columns([1.4, 1])
                with ins_l:
                    c_price = make_price_ma_chart(bundle["hist_1y"], ccy)
                    if c_price is not None:
                        st.altair_chart(c_price, width="stretch")
                    else:
                        st.info("최근 1년 주가 차트 데이터가 없습니다.")

                with ins_r:
                    with st.expander("🛡️ 보조 참고 지표 (52주 위치 · 지분율 · 공매도 · 다음 실적일)", expanded=False):
                        low52, high52 = metrics["low_52w"], metrics["high_52w"]
                        if low52 and high52 and price and high52 > low52:
                            pos_52 = min(max((price - low52) / (high52 - low52), 0.0), 1.0)
                            st.markdown(f"**52주 가격 범위 내 위치:** `{pos_52*100:.0f}%`")
                            st.progress(pos_52)
                            st.caption(f"52주 최저 {format_price_val(low52, ccy)}  ◀── 현재 {format_price_val(price, ccy)} ──▶  52주 최고 {format_price_val(high52, ccy)}")

                        beta = metrics.get("beta") if metrics.get("beta") is not None else info.get("beta")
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
                    st.markdown("##### 최근 분기 실적 서프라이즈 (예상 vs 실제 EPS)")
                    eh_df = parse_earnings_surprise(bundle["earnings_history"], bundle["earnings_dates"])
                    if not eh_df.empty:
                        eh_show = eh_df.copy()
                        eh_show["판정"] = eh_show["서프라이즈(%)"].apply(
                            lambda x: "🟢 비트(상회)" if (pd.notna(x) and x > 0) else ("🔴 미스(하회)" if pd.notna(x) else "-")
                        )
                        eh_show["서프라이즈(%)"] = eh_show["서프라이즈(%)"].apply(lambda x: f"{x:+.1f}%" if pd.notna(x) else "-")
                        _mobile_df(eh_show)
                    else:
                        st.info("무료 API에서 이 종목의 분기 EPS 서프라이즈 이력을 제공하지 않습니다.")

                with bot_r:
                    st.markdown("##### 최근 주요 뉴스 (자동 한글 번역)")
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

        # ═════════════════════════════════════════════════════════════════════
        # [탭 6] 주력 산업 시장 점유율 · 독점력(경제적 해자) · 재산 보호 핵심 지표
        # ═════════════════════════════════════════════════════════════════════
        with tab_moat:
            if _exp_view == '독점력 · 핵심 체력':
                st.markdown(f"#### {display_name} — 산업 점유율 · 경쟁 강도 · 독점력(해자) 정밀 평가")
                st.caption(
                    "단기 호황 착시로 무조건 만점이 나오지 않도록 **① 다년 보정 마진·ROIC**, **② 불황 방어력(사이클 내성)**, "
                    "**③ 실제 경쟁 구도·경쟁 강도(경쟁률)**, **④ 재산 보호 4대 핵심 지표**를 함께 검증합니다."
                )

                moat_report = evaluate_moat_and_quality_report(
                    metrics=metrics,
                    trend_df=trend_df,
                    moat=moat,
                    quant_f=quant_f,
                    quant_z=quant_z,
                    sector=sector,
                    industry=industry,
                    ticker=ticker,
                )
                comp_info = moat_report["comp_info"]

                # ── 1) 주력 산업 시장 점유율 & 경쟁 구도 ─────────────────────────
                curated_ms = CURATED_MARKET_SHARES.get(ticker.upper())
                if curated_ms:
                    gap_cur = curated_ms["share_pct"] - curated_ms["rival_share_pct"]
                    with st.container(border=True):
                        st.markdown(f"##### 주력 산업 시장 점유율 · 경쟁 구도 — `{curated_ms['segment']}`")
                        st.progress(min(max(float(curated_ms["share_pct"]) / 100.0, 0.0), 1.0))
                        if hasattr(st, "grid"):
                            with st.grid(4, min_column_width=145, gap="small"):
                                st.metric(
                                    "주력 시장 점유율 (추정)",
                                    f"{curated_ms['share_pct']:.1f}%",
                                    curated_ms["rank"],
                                    delta_color="off",
                                )
                                st.metric(
                                    "시장 구조 · 경쟁 강도",
                                    comp_info["structure"],
                                    comp_info["competition_intensity"],
                                    delta_color="off",
                                )
                                st.metric(
                                    f"비교 대상 ({curated_ms['rival_name']})",
                                    f"{curated_ms['rival_share_pct']:.1f}%",
                                    f"점유율 격차 {gap_cur:+.1f}%p",
                                    delta_color="off",
                                )
                                st.metric(
                                    "핵심 해자 원천",
                                    comp_info["moat_sources"].split("·")[0].strip(),
                                    comp_info["key_rivals"],
                                    delta_color="off",
                                )
                        else:
                            ms1, ms2, ms3, ms4 = st.columns(4)
                            ms1.metric("주력 시장 점유율 (추정)", f"{curated_ms['share_pct']:.1f}%", curated_ms["rank"], delta_color="off")
                            ms2.metric("시장 구조", comp_info["structure"], comp_info["competition_intensity"], delta_color="off")
                            ms3.metric(f"비교 대상 ({curated_ms['rival_name']})", f"{curated_ms['rival_share_pct']:.1f}%", f"격차 {gap_cur:+.1f}%p", delta_color="off")
                            ms4.metric("핵심 해자 원천", comp_info["moat_sources"].split("·")[0].strip())
                        st.caption(f"⚔️ **구조적 경쟁사:** {comp_info['key_rivals']}  |  ※ {curated_ms['note']}")
                else:
                    # 미등록 종목은 가짜 경쟁사를 추측하지 않고 공시 기반 체급 · 업종 경쟁 강도를 정직하게 표시
                    mcap_v = metrics.get("mcap")
                    rev_v = metrics.get("ttm_rev")
                    rev_yoy_v = metrics.get("rev_yoy")
                    if mcap_v:
                        if (ccy == "USD" and mcap_v >= 200e9) or (ccy == "KRW" and mcap_v >= 50e12):
                            cap_tier = "초대형주 (Mega Cap)"
                        elif (ccy == "USD" and mcap_v >= 10e9) or (ccy == "KRW" and mcap_v >= 5e12):
                            cap_tier = "대형주 (Large Cap)"
                        elif (ccy == "USD" and mcap_v >= 2e9) or (ccy == "KRW" and mcap_v >= 5000e8):
                            cap_tier = "중형주 (Mid Cap)"
                        else:
                            cap_tier = "중소형 · 전문주 (Small/Niche)"
                    else:
                        cap_tier = "시가총액 미확인"

                    with st.container(border=True):
                        st.markdown(f"##### 기업 체급 · 업종 내 시장 지위 (`{sector}`" + (f" · {industry}`" if industry else "`"))
                        if hasattr(st, "grid"):
                            with st.grid(4, min_column_width=145, gap="small"):
                                st.metric("기업 규모 (시가총액)", format_big_money(mcap_v, ccy), cap_tier, delta_color="off")
                                st.metric(
                                    "최근 연매출 (TTM)",
                                    format_big_money(rev_v, metrics.get("fin_currency") or ccy),
                                    f"매출 성장률 {rev_yoy_v:+.1f}%" if rev_yoy_v is not None else "성장률 미확인",
                                    delta_color="off",
                                )
                                st.metric("추정 업종 경쟁 강도", comp_info["structure"], comp_info["competition_intensity"], delta_color="off")
                                st.metric("정량 독점력 등급", f"{moat['score']}점 / 100점", moat["grade"], delta_color="off")
                        else:
                            p1, p2, p3, p4 = st.columns(4)
                            p1.metric("기업 규모 (시가총액)", format_big_money(mcap_v, ccy), cap_tier, delta_color="off")
                            p2.metric("최근 연매출 (TTM)", format_big_money(rev_v, metrics.get("fin_currency") or ccy))
                            p3.metric("추정 업종 경쟁 강도", comp_info["structure"])
                            p4.metric("정량 독점력 등급", f"{moat['score']}점 / 100점", moat["grade"], delta_color="off")
                        st.caption(
                            "ℹ️ 무료 재무 API에서는 세부 품목별 점유율(%)을 공식 제공하지 않습니다. "
                            "부정확한 경쟁사 자동 추측 대신, 다년 보정 마진·사이클 방어력·공시 CAPEX/성장률(최대 14/20점 상한)로 독점력을 객관 산출합니다."
                        )

                _gap()

                # ── 2) 6대 정량 독점력(경제적 해자) 100점 + 지속성 + 경쟁·사이클 진단 ──
                st.markdown("#### 정량 독점력(경제적 해자, Moat) 100점 & 경쟁·사이클 검증")
                st.caption(
                    "단기 호황 실적만으로 만점이 나오지 않도록 **다년 보정 혼합 수익성** (TTM 40%+평균 60%, 65점), "
                    "**불황 마진 방어력** (15점), **시장 지배력·경쟁 강도** (20점)를 함께 합산합니다."
                )
                if moat.get("cycle_adjusted_note"):
                    st.info(f"ℹ️ {moat['cycle_adjusted_note']}")

                moat_l, moat_r = st.columns([1, 2.15])
                with moat_l:
                    with st.container(border=True):
                        st.metric("종합 독점력(해자) 지수", f"{moat['score']}점 / 100점")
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

                st.markdown(f"##### 해자 지속성 진단: **{moat_report['durability_badge']}**")
                st.caption(moat_report["durability_summary"])

                c_moat_trend = make_moat_margin_trend_chart(trend_df, is_bank=moat_report["is_bank"])
                if c_moat_trend is not None:
                    dur_l, dur_r = st.columns([1.05, 1.35])
                    with dur_l:
                        st.altair_chart(c_moat_trend, width="stretch")
                    with dur_r:
                        _mobile_df(moat_report["durability_df"])
                else:
                    _mobile_df(moat_report["durability_df"])

                with st.container(border=True):
                    st.markdown("##### 경쟁 강도 · 사이클 변동 · 설비/R&D 투자 참고 지표")
                    st.caption("독과점 기업이 실제 경쟁(과점·다자) 속에서 설비투자(CAPEX)·경기 변동 리스크를 얼마나 겪는지 추가 점검합니다.")
                    _mobile_df(moat_report["competition_risk_df"])

                _gap()

                # ── 3) 재산 보호 추천 핵심 지표 4대 패널 ────────────────────────
                st.markdown("#### 재산을 지키는 추천 핵심 지표 4대 정밀 점검")
                st.caption(
                    "해자 점수만 보고 고점 매수하거나 부실주에 물리지 않도록, 기관·대가들이 반드시 교차 확인하는 "
                    "**① 현금 이익의 질 · ② 주주환원/자본배분 · ③ 불황 생존 체력 · ④ 밸류에이션 5대 배수**입니다."
                )

                rec_top_l, rec_top_r = st.columns(2)
                with rec_top_l:
                    with st.container(border=True):
                        st.markdown("##### ① 현금 이익의 질 (장부 흑자 착시 차단)")
                        st.caption("회계상 이익(순이익)이 실제 현금(FCF)으로 꽂히는지 확인합니다. 높을수록 분식·재고적체 위험이 낮습니다.")
                        _mobile_df(moat_report["quality_df"])

                with rec_top_r:
                    with st.container(border=True):
                        st.markdown("##### ② 주주환원 · 자본배분 (배당 · 자사주 · 희석)")
                        st.caption("회사가 번 돈을 배당·자사주 소각으로 주주에게 돌려주는지, 아니면 유상증자로 지분을 깎아먹는지 점검합니다.")
                        _mobile_df(moat_report["capital_df"])

                rec_bot_l, rec_bot_r = st.columns(2)
                with rec_bot_l:
                    with st.container(border=True):
                        st.markdown("##### ③ 고금리 · 불황 생존 체력 (부채 · 파산 방어)")
                        st.caption("금리가 오르거나 불황이 와도 이자와 차입금을 현금으로 거뜬히 갚고 살아남을 기초 체력을 봅니다.")
                        _mobile_df(moat_report["fortress_df"])

                with rec_bot_r:
                    with st.container(border=True):
                        st.markdown("##### ④ 밸류에이션 5대 핵심 배수 (지금 가격 싼가?)")
                        st.caption("아무리 좋은 독점 기업도 너무 비싸게 사면 수익률이 떨어집니다. 5가지 가격표를 한눈에 교차 검증합니다.")
                        _mobile_df(moat_report["valuation_df"])

                # ── 4) 선택 기능(기본 접힘): 사용자가 직접 종목 입력 시에만 비교 ───
                with st.expander("🔧 (선택) 내가 직접 비교하고 싶은 종목을 입력해 나란히 보기", expanded=False):
                    st.caption("자동 추측 경쟁사는 표시하지 않습니다. 직접 비교하고 싶은 종목명이나 티커를 입력했을 때만 즉시 비교표를 만듭니다.")
                    peer_input = st.text_input(
                        "함께 비교할 종목명 또는 티커를 쉼표(,)로 입력하세요 (최대 4개)",
                        value="",
                        placeholder="예: 무라타, 삼성전자 또는 NVDA, AMD, AVGO",
                        key=f"manual_peers_{ticker}",
                    )
                    if st.button("📊 입력한 종목과 나란히 비교하기", key=f"run_manual_peers_{ticker}"):
                        custom_peers = [p.strip() for p in peer_input.split(",") if p.strip()][:4]
                        if not custom_peers:
                            st.info("비교할 종목명이나 티커를 1개 이상 입력해 주세요.")
                        else:
                            with st.spinner("입력한 종목들의 주요 지표를 불러오는 중..."):
                                peer_df = fetch_peer_snapshot([ticker] + custom_peers)
                            if peer_df.empty:
                                st.warning("입력한 종목의 무료 데이터를 불러오지 못했습니다. 종목명 또는 티커를 확인해 주세요.")
                            else:
                                show_cols = [c for c in peer_df.columns if c != "시가총액_원본"]
                                st.dataframe(peer_df[show_cols], width="stretch", hide_index=True)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 7] 배당 · 배당성장 정밀 분석 + 대표 배당주/배당성장주 탐색기
        # ═════════════════════════════════════════════════════════════════════
        with tab_dividend:
            _div_view = _seg_choice("배당 메뉴", ["현재 종목 배당", "대표 배당주 탐색"], key="div_sub_view")
            if _div_view == "현재 종목 배당":
                st.markdown(f"#### {display_name} — 배당 · 배당성장 정밀 분석 & 대표 배당주 탐색")
                st.caption(
                    "현재 조회한 종목의 **배당수익률 · 5년 배당성장률 · 연속 배당 인상 · 배당 컷 방어력 · 10년 배당 시뮬레이션**을 확인하고, "
                    "아래에서 검증된 **미국·한국 대표 배당성장주 · 고배당주 · 배당 ETF**를 한눈에 탐색할 수 있습니다."
                )

                div_prof = analyze_dividend_profile(
                    ticker=ticker,
                    metrics=metrics,
                    info=info,
                    divs=bundle.get("dividends"),
                    cashflow=bundle.get("cashflow"),
                    financials=bundle.get("financials"),
                    sector=sector,
                    industry=industry,
                )

                # ── 1) 현재 종목 배당 종합 배너 & 4대 핵심 KPI 카드 ──────────────
                with st.container(border=True):
                    if div_prof["has_dividend"]:
                        st.markdown(f"#### {div_prof['category_badge']}  —  배당 매력 **`{div_prof['score']}점 / 100점`**")
                        st.progress(min(max(div_prof["score"] / 100.0, 0.0), 1.0))
                    else:
                        st.markdown(f"#### {div_prof['category_badge']}")
                    st.caption(div_prof["category_summary"])

                    dy_str = f"{div_prof['div_yield_pct']:.2f}%" if div_prof["div_yield_pct"] is not None else "0.00%"
                    cagr_str = f"{div_prof['eff_cagr']:+.1f}% / 년" if div_prof["eff_cagr"] is not None else "이력 부족"
                    cagr_sub = (
                        f"연간 주당배당금 {div_prof['ttm_dps_fmt']}"
                        if div_prof["has_dividend"]
                        else "배당금 미지급"
                    )
                    streak_str = (
                        f"{div_prof['streak_inc']}년 연속 인상·유지"
                        if div_prof["streak_inc"] > 0
                        else (f"{div_prof['streak_paid']}년 연속 지급" if div_prof["streak_paid"] > 0 else "이력 없음")
                    )
                    streak_sub = (
                        f"최근 {div_prof['streak_paid']}년 연속 무중단 지급"
                        if div_prof["streak_paid"] > 0
                        else "배당 이력 미확인"
                    )
                    if hasattr(st, "grid"):
                        with st.grid(4, min_column_width=145, gap="small"):
                            st.metric("현재 배당수익률 (연)", dy_str, div_prof["avg5_note"], delta_color="off")
                            st.metric("배당 성장률 (3~5년 CAGR)", cagr_str, cagr_sub, delta_color="off")
                            st.metric("배당 지속 · 인상 기록", streak_str, streak_sub, delta_color="off")
                            st.metric("배당 지급 주기", div_prof["freq_label"], f"예상 배당월: {div_prof['pay_months']}", delta_color="off")
                    else:
                        d1, d2, d3, d4 = st.columns(4)
                        d1.metric("현재 배당수익률", dy_str)
                        d2.metric("배당 성장률(CAGR)", cagr_str)
                        d3.metric("배당 지속 기록", streak_str)
                        d4.metric("지급 주기", div_prof["freq_label"])

                # ── 2) 연도별 배당금 성장 차트 & 배당 안전성(배당 컷 방어) 점검표 ──
                if div_prof["has_dividend"]:
                    c_div_hist = make_dividend_history_chart(div_prof["annual_df"], div_prof["currency"])
                    if c_div_hist is not None:
                        dh_l, dh_r = st.columns([1.05, 1.35])
                        with dh_l:
                            with st.container(border=True):
                                st.altair_chart(c_div_hist, width="stretch")
                        with dh_r:
                            with st.container(border=True):
                                st.markdown("##### 배당 안전성 (배당 컷 방어) 4대 점검")
                                st.caption("배당률만 보고 샀다가 배당이 삭감(Cut)되는 '고배당 함정'을 거르기 위한 핵심 점검표입니다.")
                                _mobile_df(div_prof["safety_df"])
                    else:
                        with st.container(border=True):
                            st.markdown("##### 배당 안전성 (배당 컷 방어) 4대 점검")
                            _mobile_df(div_prof["safety_df"])

                    if not div_prof["recent_df"].empty:
                        with st.expander("📅 최근 배당 지급 이력 보기 (최근 8회 배당락일 · 주당 지급액)", expanded=False):
                            _mobile_df(div_prof["recent_df"])

                    # ── 3) 내 투자금 기준 10년 배당성장(YOC) 시뮬레이터 ───────────
                    if div_prof["div_yield_pct"] and div_prof["div_yield_pct"] > 0:
                        with st.container(border=True):
                            st.markdown("##### 내 투자금 예상 배당금 · 10년 배당성장(YOC) 시뮬레이터")
                            st.caption("금액이나 세후 옵션을 바꿔도 페이지 전체를 다시 불러오지 않고 즉시 계산됩니다.")
                            render_dividend_simulator(
                                ticker=ticker,
                                display_name=display_name,
                                div_yield_pct=float(div_prof["div_yield_pct"]),
                                eff_cagr=div_prof["eff_cagr"],
                            )
                else:
                    st.info(
                        f"💡 **{display_name}** — 현재 무배당(또는 극소 배당) 종목입니다. "
                        "배당 투자 종목을 찾고 계시다면 아래 **대표 배당성장주 · 고배당주 탐색기**에서 종목을 눌러 바로 분석해 보세요!"
                    )


            else:

                st.markdown("#### 대표 배당성장주 · 고배당주 · 배당 ETF 탐색기")
                st.caption(
                    "미국 배당킹·배당성장 ETF(`SCHD`·`VIG`), 월배당 리츠(`O`·`JEPI`), 한국 밸류업 분기배당주(`KB금융`·`KT&G`)를 모아두었습니다. "
                    "원하는 종목 버튼을 누르면 바로 상단 정밀 분석으로 이동합니다."
                )

                div_cats = list(DIVIDEND_CATALOG.keys())
                if hasattr(st, "segmented_control"):
                    sel_div_cat = st.segmented_control(
                        "배당 카테고리 선택",
                        div_cats,
                        default=div_cats[0],
                        key="div_catalog_cat_sel",
                        label_visibility="collapsed",
                    )
                else:
                    sel_div_cat = st.radio(
                        "배당 카테고리 선택",
                        div_cats,
                        horizontal=True,
                        key="div_catalog_cat_sel",
                        label_visibility="collapsed",
                    )
                if not sel_div_cat:
                    sel_div_cat = div_cats[0]

                cat_items = DIVIDEND_CATALOG.get(sel_div_cat) or []
                live_state_key = f"div_live_loaded_{sel_div_cat}"
                auto_div_cat = bool(_tabs_lazy_ok and getattr(tab_dividend, "open", False))
                should_load_div_cat = bool(auto_div_cat or st.session_state.get(live_state_key))

                btn_l, btn_r = st.columns([3.5, 1.3], vertical_alignment="center")
                with btn_l:
                    st.caption("탭을 열면 실시간 배당률 · 5년 배당성장률 · 배당+성장(차우더)이 자동으로 표시됩니다.")
                with btn_r:
                    if st.button(
                        "🔄 최신 새로고침" if should_load_div_cat else "🔄 실시간 조회",
                        key=f"btn_load_div_live_{sel_div_cat}",
                        width="stretch",
                    ):
                        if should_load_div_cat:
                            get_cached_dividend_catalog_live.clear()
                        st.session_state[live_state_key] = True
                        should_load_div_cat = True

                if should_load_div_cat:
                    with st.spinner(f"{sel_div_cat} 실시간 배당률·5년 성장률·주가를 불러오는 중..."):
                        live_div_df = get_cached_dividend_catalog_live(sel_div_cat)
                    if not live_div_df.empty:
                        if "차우더 지수" in live_div_df.columns:
                            live_div_df = live_div_df.rename(columns={"차우더 지수": "배당+성장(차우더)"})
                        if "_yield_num" in live_div_df.columns:
                            cat_tbl = pd.DataFrame({
                                "종목명": live_div_df["종목명"],
                                "배당수익률": pd.to_numeric(live_div_df["_yield_num"], errors="coerce"),
                                "5년 배당성장": pd.to_numeric(live_div_df["_growth_num"], errors="coerce"),
                                "배당+성장(차우더)": pd.to_numeric(live_div_df["_chowder_num"], errors="coerce"),
                                "1년 주가": pd.to_numeric(live_div_df["_ret1y_num"], errors="coerce"),
                                "현재가": live_div_df["현재가"],
                                "지급 주기": live_div_df["지급 주기"],
                                "배당 성격": live_div_df["배당 성격"],
                                "핵심 포인트": live_div_df["핵심 포인트"],
                                "티커": live_div_df["티커"],
                            })
                            cat_cfg = (
                                {
                                    "종목명": st.column_config.TextColumn("종목명", pinned=True),
                                    "배당수익률": st.column_config.NumberColumn("배당수익률", format="%.2f%%"),
                                    "5년 배당성장": st.column_config.NumberColumn("5년 배당성장", format="%+.1f%%"),
                                    "배당+성장(차우더)": st.column_config.NumberColumn("배당+성장", format="%.1f점"),
                                    "1년 주가": st.column_config.NumberColumn("1년 주가", format="%+.1f%%"),
                                }
                                if hasattr(st, "column_config")
                                else None
                            )
                            _mobile_df(cat_tbl, pin_col="종목명", extra_config=cat_cfg)
                        else:
                            _mobile_df(live_div_df, pin_col="종목명")
                    else:
                        st.warning("실시간 배당 지표를 일시적으로 불러오지 못했습니다. 아래 종목 버튼을 눌러 개별 분석해 주세요.")
                else:
                    static_df = pd.DataFrame([
                        {
                            "종목명": it["name"],
                            "티커": it["ticker"],
                            "배당 성격": it["style"],
                            "지급 주기": it["freq"],
                            "핵심 포인트": it["point"],
                        }
                        for it in cat_items
                    ])
                    st.dataframe(static_df, width="stretch", hide_index=True)

                st.markdown("###### 관심 배당주 클릭해서 바로 정밀 분석하기")
                if hasattr(st, "grid"):
                    with st.grid(4, min_column_width=150, gap="small"):
                        for it in cat_items:
                            st.button(
                                f"💵 {it['name']}",
                                key=f"pick_div_{sel_div_cat}_{it['ticker']}",
                                width="stretch",
                                on_click=_on_pick_suggestion,
                                args=(it["ticker"], it["name"]),
                            )
                else:
                    qcols = st.columns(4)
                    for idx_d, it in enumerate(cat_items):
                        with qcols[idx_d % 4]:
                            st.button(
                                f"💵 {it['name']}",
                                key=f"pick_div_{sel_div_cat}_{it['ticker']}",
                                width="stretch",
                                on_click=_on_pick_suggestion,
                                args=(it["ticker"], it["name"]),
                            )

        # ═════════════════════════════════════════════════════════════════════
        # [탭 8] 국내 · 미국 배당주 TOP 100 전용 보드 (탭 진입 즉시 자동 로딩)
        # ═════════════════════════════════════════════════════════════════════
        with tab_div_top100:
            if _tabs_lazy_ok:
                if getattr(tab_div_top100, "open", False):
                    render_top100_dividend_board(auto_load=True)
                else:
                    st.caption("이 탭을 클릭하면 국내·미국 배당주 TOP 100 실시간 지표가 자동으로 표시됩니다.")
            else:
                render_top100_dividend_board(auto_load=False)

        # ═════════════════════════════════════════════════════════════════════
        # [탭 6] v2.2 기관 투자자용 기업 분석 리서치 터미널 (단일·복수 비교 + JSON/마크다운 입출력)
        # ═════════════════════════════════════════════════════════════════════
        with tab_v22:
            if (not _tabs_lazy_ok) or getattr(tab_v22, "open", False):
                def _load_one_v22_payload(q_str: str) -> dict | None:
                    q_clean = q_str.strip()
                    if not q_clean:
                        return None
                    t_sub, kr_sub = resolve_user_query(q_clean)
                    if t_sub.upper() == ticker.upper():
                        return build_v22_company_payload(
                            ticker=ticker,
                            display_name=display_name,
                            bundle=bundle_for_analysis,
                            naver_bundle=naver_bundle,
                            metrics=metrics,
                            forecast=forecast,
                        )
                    k6_sub = extract_kr_code6(t_sub)
                    b_sub = fetch_stock_bundle(t_sub)
                    nb_sub = fetch_naver_kr_bundle(k6_sub) if k6_sub else None
                    b_sub, _ = enrich_bundle_with_free_apis(t_sub, b_sub, k6_sub)
                    inf_sub = dict(b_sub.get("info") or {})
                    if (
                        not inf_sub.get("shortName")
                        and not inf_sub.get("longName")
                        and b_sub["hist_1y"].empty
                        and not k6_sub
                    ):
                        alt_t, alt_n = search_yahoo_ticker(q_clean)
                        if alt_t and alt_t.upper() != t_sub.upper():
                            t_sub = alt_t.upper()
                            kr_sub = TICKER_TO_KR_NAME.get(t_sub) or kr_sub or alt_n
                            k6_sub = extract_kr_code6(t_sub)
                            b_sub = fetch_stock_bundle(t_sub)
                            nb_sub = fetch_naver_kr_bundle(k6_sub) if k6_sub else None
                            b_sub, _ = enrich_bundle_with_free_apis(t_sub, b_sub, k6_sub)
                            inf_sub = dict(b_sub.get("info") or {})
                    b_sub_full = dict(b_sub, info=inf_sub)
                    m_sub, tr_sub, _ = analyze_financials(b_sub_full, naver_bundle=nb_sub)
                    nf_df_sub = nb_sub["naver_finance_df"] if nb_sub else pd.DataFrame()
                    fc_sub = build_3y_forecast(
                        metrics=m_sub,
                        trend_df=tr_sub,
                        rev_est_df=b_sub_full.get("revenue_estimate"),
                        earn_est_df=b_sub_full.get("earnings_estimate"),
                        naver_finance_df=nf_df_sub,
                    )
                    nm_sub = kr_sub or (nb_sub.get("kr_name") if nb_sub else None) or inf_sub.get("krName") or inf_sub.get("longName") or inf_sub.get("shortName") or t_sub
                    return build_v22_company_payload(
                        ticker=t_sub,
                        display_name=nm_sub,
                        bundle=b_sub_full,
                        naver_bundle=nb_sub,
                        metrics=m_sub,
                        forecast=fc_sub,
                    )

                def _render_v22_section():
                    if st.session_state.get("_v22_synced_primary") != ticker:
                        st.session_state["_v22_synced_primary"] = ticker
                        st.session_state["v22_multi_input"] = display_name

                    vc1, vc2 = st.columns([4.2, 1.0], vertical_alignment="bottom")
                    with vc1:
                        v22_q = st.text_input(
                            "v2.2 종목 조회 및 비교",
                            key="v22_multi_input",
                            placeholder="단일 종목 또는 쉼표(,)로 복수 비교 입력 (예: SK하이닉스, 삼성전자 / MSFT, AAPL)",
                            label_visibility="collapsed",
                        )
                    with vc2:
                        st.button("조회 · 비교", key="v22_run_btn", type="primary", width="stretch")

                    parts = [p.strip() for p in (v22_q or display_name).split(",") if p.strip()][:4]
                    if not parts:
                        parts = [display_name]

                    payloads: list[dict] = []
                    with st.spinner("v2.2 기관 리서치 재무제표 및 정합성 판정표를 구성하는 중..."):
                        for pt in parts:
                            pl = _load_one_v22_payload(pt)
                            if pl is not None:
                                payloads.append(pl)

                    if not payloads:
                        payloads = [
                            build_v22_company_payload(
                                ticker=ticker,
                                display_name=display_name,
                                bundle=bundle_for_analysis,
                                naver_bundle=naver_bundle,
                                metrics=metrics,
                                forecast=forecast,
                            )
                        ]

                    html_doc = render_v22_terminal_html(payloads, start_in_compare=(len(payloads) >= 2))
                    if hasattr(st, "iframe"):
                        st.iframe(html_doc, width="stretch", height="content", alt="v2.2 기관 기업 분석 리서치 터미널")
                    else:
                        _legacy_html = getattr(importlib.import_module("streamlit.components.v1"), "html")
                        _legacy_html(html_doc, height=1180, scrolling=True)

                if hasattr(st, "fragment"):
                    st.fragment(_render_v22_section)()
                else:
                    _render_v22_section()
            else:
                st.caption("이 탭을 클릭하면 v2.2 기관 투자자용 기업 분석 리서치 터미널이 표시됩니다.")

        # ═════════════════════════════════════════════════════════════════════
        # [탭 7] 투자 대가 최신 유튜브 요약 · 해외 애널리스트 미래산업 Revision
        # ═════════════════════════════════════════════════════════════════════
        with tab_future:
            if (not _tabs_lazy_ok) or getattr(tab_future, "open", False):
                render_future_and_youtube_hub(auto_load=True, key_prefix="stock_fut")
            else:
                st.caption("이 탭을 클릭하면 오늘자 투자 대가 유튜브 요약과 해외 애널리스트 미래산업 Revision이 표시됩니다.")
else:
    with st.container(border=True):
        st.markdown("#### 종목을 검색해 분석을 시작하세요")
        st.caption(
            "상단 검색창에 종목명 또는 티커를 입력하면 5대 안전 관문 · 적정주가 · 5년 백테스트 · 배당 · 기관 리서치까지 한 번에 분석합니다."
        )
        quick_picks = [
            ("005930.KS", "삼성전자"),
            ("000660.KS", "SK하이닉스"),
            ("105560.KS", "KB금융"),
            ("033780.KS", "KT&G"),
            ("NVDA", "엔비디아 (NVDA)"),
            ("MSFT", "마이크로소프트 (MSFT)"),
            ("KO", "코카콜라 (KO)"),
            ("SCHD", "슈왑 미국배당 (SCHD)"),
        ]
        if hasattr(st, "grid"):
            with st.grid(4, min_column_width=136, gap="xsmall"):
                for q_tkr, q_nm in quick_picks:
                    st.button(
                        q_nm,
                        key=f"home_qpick_{q_tkr}",
                        on_click=_on_pick_suggestion,
                        args=(q_tkr, q_nm),
                        width="stretch",
                    )
        else:
            qcols = st.columns(4)
            for idx_q, (q_tkr, q_nm) in enumerate(quick_picks):
                qcols[idx_q % 4].button(
                    q_nm,
                    key=f"home_qpick_{q_tkr}",
                    on_click=_on_pick_suggestion,
                    args=(q_tkr, q_nm),
                    width="stretch",
                )

    _gap()
    _home_lazy_ok = False
    try:
        home_tab_div, home_tab_fut = st.tabs(
            ["배당 TOP 100·50", "미래산업 · 유튜브"],
            key="home_landing_tabs",
            on_change="rerun",
        )
        _home_lazy_ok = True
    except TypeError:
        home_tab_div, home_tab_fut = st.tabs(["배당 TOP 100·50", "미래산업 · 유튜브"])

    with home_tab_div:
        if (not _home_lazy_ok) or getattr(home_tab_div, "open", False):
            render_top100_dividend_board(auto_load=True)
    with home_tab_fut:
        if (not _home_lazy_ok) or getattr(home_tab_fut, "open", False):
            render_future_and_youtube_hub(auto_load=True, key_prefix="home_fut")
        else:
            st.caption("이 탭을 클릭하면 오늘자 투자 대가 유튜브 요약과 해외 애널리스트 미래산업 Revision이 표시됩니다.")
