from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import re

import pandas as pd
import yfinance as yf

from free_data_providers import fetch_naver_kr_full_fallback, fetch_naver_world_fallback


# ─────────────────────────────────────────────────────────────────────────────
# 1. 환율(USD 기준) 변환기 (실시간 조회 + 안전 폴백)
# ─────────────────────────────────────────────────────────────────────────────
FALLBACK_FX_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "KRW": 1.0 / 1380.0,
    "JPY": 1.0 / 150.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "GBp": 0.0127,
    "CNY": 1.0 / 7.2,
    "HKD": 1.0 / 7.8,
    "TWD": 1.0 / 32.0,
    "CHF": 1.12,
    "CAD": 1.0 / 1.38,
    "AUD": 1.0 / 1.52,
    "INR": 1.0 / 84.0,
    "SEK": 1.0 / 10.6,
    "DKK": 1.0 / 6.9,
}

FX_YAHOO_PAIRS: dict[str, tuple[str, bool]] = {
    # currency: (yahoo_ticker, invert_flag -> True means USD/CCY so 1 CCY = 1/rate USD)
    "KRW": ("KRW=X", True),
    "JPY": ("JPY=X", True),
    "EUR": ("EURUSD=X", False),
    "GBP": ("GBPUSD=X", False),
    "CNY": ("CNY=X", True),
    "HKD": ("HKD=X", True),
    "TWD": ("TWD=X", True),
    "CHF": ("CHF=X", True),
    "CAD": ("CAD=X", True),
}


def fetch_fx_rates_to_usd() -> dict[str, float]:
    rates = dict(FALLBACK_FX_TO_USD)

    def _one(ccy_pair: tuple[str, tuple[str, bool]]) -> tuple[str, float | None]:
        ccy, (pair, invert) = ccy_pair
        px = None
        try:
            tk = yf.Ticker(pair)
            h = tk.history(period="5d")
            if isinstance(h, pd.DataFrame) and not h.empty and "Close" in h.columns:
                closes = h["Close"].dropna()
                if not closes.empty:
                    px = float(closes.iloc[-1])
            if not px or px <= 0:
                fi = tk.fast_info
                val = fi.get("last_price") if hasattr(fi, "get") else getattr(fi, "last_price", None)
                if val and float(val) > 0:
                    px = float(val)
        except Exception:
            pass
        if px and px > 0:
            return ccy, ((1.0 / px) if invert else px)
        return ccy, None

    with ThreadPoolExecutor(max_workers=6) as ex:
        for ccy, rate in ex.map(_one, FX_YAHOO_PAIRS.items()):
            if rate is not None:
                rates[ccy] = rate
                if ccy == "GBP":
                    rates["GBp"] = rate / 100.0
    return rates


def to_usd(amount: float | None, currency: str, fx_map: dict[str, float]) -> float | None:
    if amount is None or pd.isna(amount):
        return None
    ccy = (currency or "USD").strip()
    if ccy == "GBp":
        rate = fx_map.get("GBp", FALLBACK_FX_TO_USD["GBp"])
    else:
        rate = fx_map.get(ccy.upper(), FALLBACK_FX_TO_USD.get(ccy.upper()))
    if rate is None:
        return None
    return float(amount) * rate


# ─────────────────────────────────────────────────────────────────────────────
# 2. 글로벌 주요 종목별 핵심 사업 시장점유율 참고 DB & 산업별 자동 경쟁사 매핑
# ─────────────────────────────────────────────────────────────────────────────
# (segment, global_share_pct, rank_label, top_rival_name, top_rival_share_pct, note)
CURATED_MARKET_SHARES: dict[str, dict] = {
    "NVDA": {
        "segment": "글로벌 데이터센터 AI 가속기(GPU)",
        "share_pct": 85.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "AMD",
        "rival_share_pct": 10.0,
        "note": "업계 시장조사(Omdia·IDC 등) 기준 데이터센터 AI GPU 출하·매출 추정치",
    },
    "AMD": {
        "segment": "글로벌 데이터센터 AI GPU / 서버 CPU",
        "share_pct": 10.0,
        "rank": "AI GPU 2위 (서버 CPU 약 33%)",
        "rival_name": "엔비디아 (NVIDIA)",
        "rival_share_pct": 85.0,
        "note": "AI GPU 기준 2위, x86 서버 CPU 기준 인텔 대비 점유율 빠르게 확대 중",
    },
    "TSM": {
        "segment": "글로벌 반도체 파운드리 (위탁생산)",
        "share_pct": 64.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "삼성전자 파운드리",
        "rival_share_pct": 11.0,
        "note": "TrendForce 기준 글로벌 파운드리 매출 점유율 (선단 공정 3~5nm 기준 90% 이상)",
    },
    "ASML": {
        "segment": "글로벌 EUV(극자외선) 노광장비",
        "share_pct": 100.0,
        "rank": "글로벌 완전 독점 (1위)",
        "rival_name": "캐논·니콘 (DUV 부문)",
        "rival_share_pct": 0.0,
        "note": "첨단 반도체 필수 장비인 EUV 노광장비 전세계 유일 공급사",
    },
    "000660.KS": {
        "segment": "글로벌 HBM(고대역폭메모리) / 전체 DRAM",
        "share_pct": 53.0,
        "rank": "HBM 글로벌 1위 (전체 DRAM 약 35%)",
        "rival_name": "삼성전자",
        "rival_share_pct": 38.0,
        "note": "TrendForce 기준 HBM 시장점유율 1위 (전체 DRAM은 삼성전자·마이크론과 3강 과점)",
    },
    "005930.KS": {
        "segment": "글로벌 메모리 반도체 (DRAM · NAND)",
        "share_pct": 41.0,
        "rank": "DRAM·NAND 합산 글로벌 1위",
        "rival_name": "SK하이닉스",
        "rival_share_pct": 35.0,
        "note": "TrendForce 기준 전체 DRAM 약 41%, NAND 약 34% (스마트폰 출하량 글로벌 1~2위)",
    },
    "MU": {
        "segment": "글로벌 DRAM 메모리 반도체",
        "share_pct": 22.0,
        "rank": "글로벌 3위 (3강 과점)",
        "rival_name": "삼성전자",
        "rival_share_pct": 41.0,
        "note": "TrendForce 기준 DRAM 글로벌 3위 (HBM 점유율 확대 추세)",
    },
    "AVGO": {
        "segment": "글로벌 커스텀 AI 칩(ASIC) · 고속 네트워킹 칩",
        "share_pct": 65.0,
        "rank": "글로벌 커스텀 AI ASIC 1위",
        "rival_name": "마벨 (Marvell)",
        "rival_share_pct": 15.0,
        "note": "구글 TPU·메타 등 빅테크 맞춤형 AI ASIC 시장 추정 점유율",
    },
    "AAPL": {
        "segment": "글로벌 프리미엄 스마트폰 ($600 이상)",
        "share_pct": 68.0,
        "rank": "프리미엄 1위 (전체 스마트폰 약 20%)",
        "rival_name": "삼성전자",
        "rival_share_pct": 18.0,
        "note": "Counterpoint 기준 글로벌 프리미엄 스마트폰 매출 점유율",
    },
    "MSFT": {
        "segment": "글로벌 PC OS(윈도우) / 클라우드(Azure)",
        "share_pct": 72.0,
        "rank": "PC OS 1위 · 클라우드 2위 (약 24%)",
        "rival_name": "아마존 AWS (클라우드 31%)",
        "rival_share_pct": 31.0,
        "note": "데스크톱 OS·기업용 오피스 압도적 1위, 글로벌 퍼블릭 클라우드 2위",
    },
    "GOOGL": {
        "segment": "글로벌 검색엔진 시장",
        "share_pct": 90.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "마이크로소프트 Bing",
        "rival_share_pct": 4.0,
        "note": "StatCounter 기준 글로벌 검색엔진 점유율 (클라우드 GCP 3위 약 12%)",
    },
    "AMZN": {
        "segment": "글로벌 퍼블릭 클라우드 (AWS)",
        "share_pct": 31.0,
        "rank": "클라우드 글로벌 1위 (미국 이커머스 ~38%)",
        "rival_name": "마이크로소프트 Azure",
        "rival_share_pct": 24.0,
        "note": "Synergy Research 기준 글로벌 클라우드 인프라(IaaS) 1위",
    },
    "META": {
        "segment": "글로벌 소셜미디어(SNS) 디지털 광고",
        "share_pct": 60.0,
        "rank": "글로벌 SNS 광고 1위",
        "rival_name": "틱톡 (ByteDance)",
        "rival_share_pct": 15.0,
        "note": "페이스북·인스타그램·왓츠앱 합산 글로벌 소셜 광고 시장 추정치",
    },
    "TSLA": {
        "segment": "글로벌 순수 전기차(BEV)",
        "share_pct": 18.0,
        "rank": "글로벌 BEV 1~2위 (미국 EV 약 50%)",
        "rival_name": "BYD",
        "rival_share_pct": 18.0,
        "note": "글로벌 순수 전기차(BEV) 판매량 기준 BYD와 글로벌 선두 경쟁",
    },
    "MO": {
        "segment": "미국 내 일반 담배 시장 (말보로 등)",
        "share_pct": 46.0,
        "rank": "미국 1위 (글로벌 담배 매출은 피어 대비 약 20%)",
        "rival_name": "BTI (레이놀즈 아메리칸)",
        "rival_share_pct": 31.0,
        "note": "알트리아(MO)는 미국 내수 중심(말보로 점유율 ~42%). 글로벌 해외 시장은 필립모리스(PM)가 담당",
    },
    "PM": {
        "segment": "글로벌 비미국 담배 · 가열식 전자담배(IQOS)",
        "share_pct": 70.0,
        "rank": "글로벌 가열식 전자담배(HTP) 압도적 1위",
        "rival_name": "BTI (글로)",
        "rival_share_pct": 17.0,
        "note": "글로벌 가열식 전자담배(IQOS) 점유율 약 70%, 글로벌 상장 담배사 매출 1위",
    },
    "BTI": {
        "segment": "글로벌 상장 담배·차세대 니코틴(Vuse)",
        "share_pct": 24.0,
        "rank": "글로벌 상장 담배 2위권 (액상형 1위)",
        "rival_name": "필립모리스 (PM)",
        "rival_share_pct": 38.0,
        "note": "글로벌 상장 4대 담배사(PM·BTI·MO·JT) 중 매출 기준 2위권",
    },
    "005380.KS": {
        "segment": "글로벌 완성차 판매량 (현대·기아 그룹 합산)",
        "share_pct": 8.5,
        "rank": "글로벌 완성차 그룹 3위 (현대차 단독 약 4.8%)",
        "rival_name": "도요타 그룹",
        "rival_share_pct": 12.0,
        "note": "글로벌 신차 판매 기준 도요타(1위)·폭스바겐(2위)에 이은 글로벌 3위권",
    },
    "000270.KS": {
        "segment": "글로벌 완성차 판매량 (기아 단독)",
        "share_pct": 3.7,
        "rank": "단독 글로벌 7~8위 (그룹 합산 3위)",
        "rival_name": "도요타 (단독)",
        "rival_share_pct": 11.0,
        "note": "글로벌 신차 판매 및 수익성(영업이익률) 상위권 완성차 제조사",
    },
    "7203.T": {
        "segment": "글로벌 완성차 판매량",
        "share_pct": 12.0,
        "rank": "글로벌 1위 (하이브리드 약 60%)",
        "rival_name": "폭스바겐 그룹",
        "rival_share_pct": 10.5,
        "note": "글로벌 완성차 판매량 및 하이브리드(HEV) 시장 압도적 1위",
    },
    "373220.KS": {
        "segment": "글로벌 전기차 배터리 (중국 제외 시장)",
        "share_pct": 26.0,
        "rank": "비중국 1~2위 (글로벌 전체 약 12%)",
        "rival_name": "CATL",
        "rival_share_pct": 37.0,
        "note": "SNE리서치 기준 글로벌 전체 3위, 중국 제외 시장 1~2위권",
    },
    "KO": {
        "segment": "글로벌 탄산음료(RTD) 시장",
        "share_pct": 43.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "펩시코 (PepsiCo)",
        "rival_share_pct": 20.0,
        "note": "글로벌 탄산·비알코올 음료 브랜드 기준 압도적 1위",
    },
    "PEP": {
        "segment": "글로벌 스낵(프리토레이) · 음료",
        "share_pct": 20.0,
        "rank": "글로벌 스낵 1위 · 탄산음료 2위",
        "rival_name": "코카콜라 (음료 43%)",
        "rival_share_pct": 43.0,
        "note": "음료 2위이나 스낵(프리토레이) 매출이 커 전체 매출 규모는 코카콜라 상회",
    },
    "V": {
        "segment": "글로벌 카드 결제 네트워크 (중국 제외)",
        "share_pct": 61.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "마스터카드 (Mastercard)",
        "rival_share_pct": 26.0,
        "note": "중국 유니온페이 제외 글로벌 카드 결제 처리액 기준 1위",
    },
    "MA": {
        "segment": "글로벌 카드 결제 네트워크 (중국 제외)",
        "share_pct": 26.0,
        "rank": "글로벌 2위 (비자와 양강 과점)",
        "rival_name": "비자 (Visa)",
        "rival_share_pct": 61.0,
        "note": "비자와 글로벌 카드 결제 네트워크 85%+ 양강 과점",
    },
    "NFLX": {
        "segment": "글로벌 유료 OTT 스트리밍 (SVOD)",
        "share_pct": 25.0,
        "rank": "글로벌 유료 OTT 1위",
        "rival_name": "디즈니+ (Disney+)",
        "rival_share_pct": 14.0,
        "note": "글로벌 유료 스트리밍 매출·가입자 기준 1위",
    },
    "LLY": {
        "segment": "글로벌 GLP-1 비만·당뇨 치료제",
        "share_pct": 45.0,
        "rank": "글로벌 양강 (노보노디스크와 과점)",
        "rival_name": "노보노디스크 (NVO)",
        "rival_share_pct": 52.0,
        "note": "마운자로·젭바운드 기반 글로벌 비만치료제 점유율 빠르게 확대 중",
    },
    "329180.KS": {
        "segment": "글로벌 대형 상선·LNG선 조선 수주",
        "share_pct": 14.0,
        "rank": "글로벌 단일 조선소 1위",
        "rival_name": "중국 CSSC (그룹)",
        "rival_share_pct": 22.0,
        "note": "친환경 고부가 선박(LNG·메탄올선) 기준 글로벌 최상위권",
    },
    "207940.KS": {
        "segment": "글로벌 바이오의약품 CDMO (위탁생산)",
        "share_pct": 12.0,
        "rank": "글로벌 생산능력(Capa) 1위 · 매출 3~4위",
        "rival_name": "론자 (Lonza)",
        "rival_share_pct": 21.0,
        "note": "항체의약품 생산 캐파 기준 세계 최대 규모",
    },
    "035420.KS": {
        "segment": "국내 검색포털 · 커머스 (한국 내수 중심)",
        "share_pct": 58.0,
        "rank": "한국 검색 1위 (글로벌 기준은 소규모)",
        "rival_name": "구글 (국내 약 34%)",
        "rival_share_pct": 34.0,
        "note": "국내 검색·쇼핑 플랫폼 1위 (글로벌 매출 기준으로는 구글·메타 대비 소규모)",
    },
}

DEFAULT_PEERS_MAP: dict[str, list[str]] = {
    "NVDA": ["AMD", "AVGO", "TSM", "INTC"],
    "AMD": ["NVDA", "INTC", "AVGO", "QCOM"],
    "AVGO": ["NVDA", "QCOM", "MRVL", "TXN"],
    "TSM": ["005930.KS", "INTC", "UMC", "GFS"],
    "ASML": ["AMAT", "LRCX", "KLAC", "8035.T"],
    "MU": ["005930.KS", "000660.KS", "WDC"],
    "000660.KS": ["005930.KS", "MU", "TSM"],
    "005930.KS": ["000660.KS", "TSM", "MU", "AAPL"],
    "005380.KS": ["000270.KS", "7203.T", "TSLA", "GM"],
    "000270.KS": ["005380.KS", "7203.T", "TSLA", "GM"],
    "7203.T": ["005380.KS", "000270.KS", "TSLA", "GM", "HMC"],
    "373220.KS": ["006400.KS", "BYDDF", "PCRHY"],
    "MSFT": ["GOOGL", "AAPL", "AMZN", "ORCL"],
    "AAPL": ["MSFT", "005930.KS", "GOOGL", "SONY"],
    "GOOGL": ["META", "MSFT", "AMZN"],
    "META": ["GOOGL", "SNAP", "PINS", "NFLX"],
    "AMZN": ["WMT", "BABA", "MSFT", "GOOGL"],
    "TSLA": ["7203.T", "005380.KS", "GM", "F"],
    "MO": ["PM", "BTI", "IMBBY", "2914.T"],
    "PM": ["MO", "BTI", "IMBBY", "2914.T"],
    "BTI": ["PM", "MO", "IMBBY", "2914.T"],
    "KO": ["PEP", "KDP", "MNST"],
    "PEP": ["KO", "KDP", "MDLZ"],
    "V": ["MA", "AXP", "PYPL"],
    "MA": ["V", "AXP", "PYPL"],
    "O": ["NNN", "ADC", "WPC", "SPG"],
    "LLY": ["NVO", "JNJ", "PFE", "MRK"],
    "NVO": ["LLY", "JNJ", "PFE", "MRK"],
    "COST": ["WMT", "TGT", "KR", "BJ"],
    "WMT": ["COST", "AMZN", "TGT", "KR"],
    "NFLX": ["DIS", "WBD", "PARA"],
    "BKNG": ["ABNB", "EXPE", "TRIP"],
    "PLTR": ["SNOW", "CRM", "MSFT", "NOW"],
    "MCD": ["SBUX", "YUM", "CMG", "QSR"],
    "SBUX": ["MCD", "CMG", "DPZ", "QSR"],
    "JPM": ["BAC", "WFC", "C", "GS"],
    "XOM": ["CVX", "SHEL", "TTE", "BP"],
    "CVX": ["XOM", "SHEL", "TTE", "BP"],
    "035420.KS": ["035720.KS", "GOOGL", "META"],
    "035720.KS": ["035420.KS", "META", "0700.HK"],
    "329180.KS": ["010140.KS", "042660.KS", "009540.KS"],
    "012450.KS": ["064350.KS", "079550.KS", "LMT", "RTX"],
    "207940.KS": ["068270.KS", "LONN.SW", "WUXIBIO.HK"],
    "105560.KS": ["055550.KS", "086790.KS", "316140.KS"],
}

INDUSTRY_DEFAULT_PEERS: dict[str, list[str]] = {
    "tobacco": ["PM", "BTI", "MO", "IMBBY", "2914.T"],
    "semiconductors": ["NVDA", "TSM", "AVGO", "AMD", "INTC", "QCOM", "005930.KS", "000660.KS"],
    "semiconductor equipment & materials": ["ASML", "AMAT", "LRCX", "KLAC", "8035.T"],
    "software - infrastructure": ["MSFT", "ORCL", "PLTR", "CRWD", "PANW", "NOW"],
    "software - application": ["CRM", "ADBE", "INTU", "SAP", "NOW"],
    "consumer electronics": ["AAPL", "005930.KS", "SONY", "066570.KS"],
    "internet content & information": ["GOOGL", "META", "NFLX", "035420.KS", "0700.HK"],
    "internet retail": ["AMZN", "BABA", "MELI", "CPNG", "JD"],
    "auto manufacturers": ["7203.T", "TSLA", "005380.KS", "000270.KS", "GM", "F"],
    "beverages - non-alcoholic": ["KO", "PEP", "KDP", "MNST"],
    "household & personal products": ["PG", "CL", "KMB", "UL"],
    "drug manufacturers - general": ["LLY", "NVO", "JNJ", "MRK", "PFE", "ABBV"],
    "biotechnology": ["AMGN", "GILD", "VRTX", "REGN", "068270.KS"],
    "credit services": ["V", "MA", "AXP", "PYPL"],
    "banks - diversified": ["JPM", "BAC", "WFC", "C", "105560.KS", "055550.KS"],
    "banks - regional": ["105560.KS", "055550.KS", "086790.KS", "316140.KS"],
    "oil & gas integrated": ["XOM", "CVX", "SHEL", "TTE", "BP"],
    "discount stores": ["WMT", "COST", "TGT", "DG"],
    "restaurants": ["MCD", "SBUX", "CMG", "YUM", "DPZ"],
    "reit - retail": ["O", "SPG", "NNN", "ADC", "KIM"],
    "entertainment": ["NFLX", "DIS", "WBD", "SPOT"],
    "aerospace & defense": ["LMT", "RTX", "NOC", "GD", "012450.KS"],
    "telecom services": ["T", "VZ", "TMUS", "017670.KS", "030200.KS"],
    "electrical equipment & parts": ["ETN", "VRT", "267260.KS", "298040.KS", "010120.KS"],
    "travel services": ["BKNG", "ABNB", "EXPE", "TRIP"],
}


def get_default_peers(ticker: str, industry: str = "") -> list[str]:
    tk = (ticker or "").upper()
    if tk in DEFAULT_PEERS_MAP:
        return [p for p in DEFAULT_PEERS_MAP[tk] if p.upper() != tk]
    ind_norm = (industry or "").strip().lower().replace("—", "-").replace("–", "-")
    for key, peers in INDUSTRY_DEFAULT_PEERS.items():
        if key in ind_norm or ind_norm in key and ind_norm:
            return [p for p in peers if p.upper() != tk][:5]
    return []


def _fetch_single_peer_rev(tk: str, kr_nm: str | None) -> dict | None:
    # 1순위: Yahoo Finance
    try:
        info = yf.Ticker(tk).info or {}
        rev = info.get("totalRevenue")
        if rev is not None and pd.notna(rev) and float(rev) > 0:
            fin_ccy = (info.get("financialCurrency") or info.get("currency") or "USD").strip()
            opm = info.get("operatingMargins")
            gm = info.get("grossMargins")
            mcap = info.get("marketCap")
            trade_ccy = (info.get("currency") or "USD").strip()
            disp_name = kr_nm or info.get("shortName") or info.get("longName") or tk
            return {
                "ticker": tk,
                "name": disp_name,
                "rev_raw": float(rev),
                "fin_ccy": fin_ccy,
                "mcap_raw": float(mcap) if (mcap is not None and pd.notna(mcap)) else None,
                "trade_ccy": trade_ccy,
                "opm": float(opm) * 100.0 if (opm is not None and pd.notna(opm)) else None,
                "gm": float(gm) * 100.0 if (gm is not None and pd.notna(gm)) else None,
            }
    except Exception:
        pass

    # 2순위 폴백: 네이버 금융 국내/해외 공식 API (클라우드 IP 차단 없음)
    try:
        m_kr = re.fullmatch(r"(\d{6})\.(KS|KQ)", tk.upper())
        fb = fetch_naver_kr_full_fallback(m_kr.group(1)) if m_kr else fetch_naver_world_fallback(tk)
        finfo = fb.get("info") or {}
        rev = finfo.get("totalRevenue")
        if rev is not None and pd.notna(rev) and float(rev) > 0:
            fin_ccy = (finfo.get("financialCurrency") or finfo.get("currency") or ("KRW" if m_kr else "USD")).strip()
            opm = finfo.get("operatingMargins")
            mcap = finfo.get("marketCap")
            disp_name = kr_nm or finfo.get("krName") or finfo.get("shortName") or tk
            return {
                "ticker": tk,
                "name": disp_name,
                "rev_raw": float(rev),
                "fin_ccy": fin_ccy,
                "mcap_raw": float(mcap) if (mcap is not None and pd.notna(mcap)) else None,
                "trade_ccy": fin_ccy,
                "opm": float(opm) * 100.0 if (opm is not None and pd.notna(opm)) else None,
                "gm": None,
            }
    except Exception:
        pass
    return None


def compute_peer_market_share(
    target_ticker: str,
    target_name: str,
    target_rev: float | None,
    target_fin_ccy: str,
    target_opm: float | None,
    target_gm: float | None,
    target_mcap: float | None,
    target_trade_ccy: str,
    peer_queries: list[str],
    resolve_fn,
    fx_map: dict[str, float],
) -> dict:
    """대상 기업 + 글로벌 핵심 경쟁사들의 USD 환산 매출 점유율(%) 및 격차(%p) 자동 산출"""
    target_tk = (target_ticker or "").upper()
    records: list[dict] = []

    if target_rev is not None and pd.notna(target_rev) and float(target_rev) > 0:
        records.append({
            "ticker": target_tk,
            "name": target_name,
            "rev_raw": float(target_rev),
            "fin_ccy": target_fin_ccy or "USD",
            "mcap_raw": float(target_mcap) if (target_mcap is not None and pd.notna(target_mcap)) else None,
            "trade_ccy": target_trade_ccy or "USD",
            "opm": float(target_opm) if (target_opm is not None and pd.notna(target_opm)) else None,
            "gm": float(target_gm) if (target_gm is not None and pd.notna(target_gm)) else None,
            "is_target": True,
        })

    resolved_peers: list[tuple[str, str | None]] = []
    seen = {target_tk}
    for q in peer_queries:
        ptk, pkr = resolve_fn(q)
        if ptk and ptk.upper() not in seen:
            seen.add(ptk.upper())
            resolved_peers.append((ptk.upper(), pkr))

    if resolved_peers:
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(_fetch_single_peer_rev, ptk, pkr) for ptk, pkr in resolved_peers[:6]]
            for fut in as_completed(futs):
                rec = fut.result()
                if rec:
                    rec["is_target"] = False
                    records.append(rec)

    valid_usd = []
    for r in records:
        rev_usd = to_usd(r["rev_raw"], r["fin_ccy"], fx_map)
        mcap_usd = to_usd(r["mcap_raw"], r["trade_ccy"], fx_map) if r["mcap_raw"] else None
        if rev_usd and rev_usd > 0:
            item = dict(r)
            item["rev_usd"] = rev_usd
            item["mcap_usd"] = mcap_usd
            valid_usd.append(item)

    if len(valid_usd) < 2 or not any(x["is_target"] for x in valid_usd):
        return {"ok": False, "df": pd.DataFrame()}

    total_rev_usd = sum(x["rev_usd"] for x in valid_usd)
    valid_usd.sort(key=lambda x: x["rev_usd"], reverse=True)

    target_row = next(x for x in valid_usd if x["is_target"])
    target_share = (target_row["rev_usd"] / total_rev_usd) * 100.0
    target_rank = next(i + 1 for i, x in enumerate(valid_usd) if x["is_target"])

    rivals = [x for x in valid_usd if not x["is_target"]]
    top_rival = rivals[0]
    top_rival_share = (top_rival["rev_usd"] / total_rev_usd) * 100.0
    gap_vs_top_rival = target_share - top_rival_share

    table_rows = []
    for idx, x in enumerate(valid_usd, start=1):
        share = (x["rev_usd"] / total_rev_usd) * 100.0
        gap_from_target = share - target_share
        table_rows.append({
            "순위": f"{idx}위",
            "티커": x["ticker"],
            "기업명": f"★ {x['name']}" if x["is_target"] else x["name"],
            "원본기업명": x["name"],
            "대상여부": "대상 기업" if x["is_target"] else "경쟁사",
            "점유율_숫자": round(share, 1),
            "경쟁군 점유율": f"{share:.1f}%",
            "대상 대비 격차": "기준" if x["is_target"] else f"{gap_from_target:+.1f}%p",
            "연매출(USD)": f"${x['rev_usd']/1e9:,.1f}B",
            "영업이익률": f"{x['opm']:.1f}%" if x["opm"] is not None else "-",
            "매출총이익률": f"{x['gm']:.1f}%" if x["gm"] is not None else "-",
        })

    return {
        "ok": True,
        "peer_count": len(valid_usd),
        "target_share": round(target_share, 1),
        "target_rank": target_rank,
        "top_rival_name": top_rival["name"],
        "top_rival_share": round(top_rival_share, 1),
        "gap_vs_top_rival": round(gap_vs_top_rival, 1),
        "df": pd.DataFrame(table_rows),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. 향후 3년 매출액 · 영업이익 전망 및 추세 판정 엔진
# ─────────────────────────────────────────────────────────────────────────────
def _parse_kr_eok_num(val_str) -> float | None:
    if val_str is None:
        return None
    s = str(val_str).replace(",", "").strip()
    if not s or s in ("-", "N/A", "nan", "None"):
        return None
    try:
        return float(s) * 1e8  # 네이버 연간 실적 단위: 억원 -> 원
    except Exception:
        return None


def _judge_3y_trend(base_val: float | None, future_vals: list[float | None]) -> dict:
    valid = [float(v) for v in future_vals if v is not None and pd.notna(v)]
    if len(valid) < 2:
        return {"label": "⚪ 전망 데이터 부족", "cagr": None, "direction": "unknown", "desc": "향후 3년 전망을 산출할 데이터가 부족합니다."}

    series = ([float(base_val)] if (base_val is not None and pd.notna(base_val)) else []) + valid
    diffs = [series[i] - series[i - 1] for i in range(1, len(series))]
    up_cnt = sum(1 for d in diffs if d > 0)
    down_cnt = sum(1 for d in diffs if d < 0)

    first_v, last_v = series[0], series[-1]
    n_steps = max(len(series) - 1, 1)
    cagr = None
    if first_v > 0 and last_v > 0:
        cagr = ((last_v / first_v) ** (1.0 / n_steps) - 1.0) * 100.0
    elif first_v < 0 and last_v > 0:
        return {"label": "🔄 흑자전환 · 상승 추세", "cagr": None, "direction": "up", "desc": "적자에서 흑자로 전환되며 개선되는 흐름입니다."}
    elif first_v > 0 and last_v < 0:
        return {"label": "🔻 적자전환 · 하락 추세", "cagr": None, "direction": "down", "desc": "이익이 적자로 전환될 우려가 있는 하락 추세입니다."}

    if cagr is not None:
        if up_cnt == len(diffs) and cagr >= 8.0:
            return {"label": f"📈 강한 우상향 추세 (연평균 {cagr:+.1f}%)", "cagr": round(cagr, 1), "direction": "strong_up", "desc": f"향후 3년간 매년 꾸준히 증가하며 연평균 {cagr:+.1f}% 성장이 예상됩니다."}
        if cagr >= 3.0 and up_cnt >= down_cnt:
            return {"label": f"↗️ 완만한 상승 추세 (연평균 {cagr:+.1f}%)", "cagr": round(cagr, 1), "direction": "up", "desc": f"향후 3년간 연평균 {cagr:+.1f}%의 점진적인 우상향 흐름이 예상됩니다."}
        if cagr > -2.0:
            return {"label": f"➡️ 보합 · 횡보 추세 (연평균 {cagr:+.1f}%)", "cagr": round(cagr, 1), "direction": "flat", "desc": f"향후 3년간 큰 성장이나 급감 없이 연평균 {cagr:+.1f}%의 완만한 보합 흐름입니다."}
        return {"label": f"📉 둔화 · 하락 추세 (연평균 {cagr:+.1f}%)", "cagr": round(cagr, 1), "direction": "down", "desc": f"향후 3년간 연평균 {cagr:+.1f}%로 점차 감소하는 하락 추세가 예상됩니다."}

    if up_cnt > down_cnt:
        return {"label": "↗️ 개선 · 상승 추세", "cagr": None, "direction": "up", "desc": "향후 3년간 점진적 개선 흐름입니다."}
    return {"label": "📉 둔화 · 하락 추세", "cagr": None, "direction": "down", "desc": "향후 3년간 실적 둔화가 예상됩니다."}


def build_3y_forecast(
    metrics: dict,
    trend_df: pd.DataFrame,
    rev_est_df: pd.DataFrame | None,
    earn_est_df: pd.DataFrame | None,
    naver_finance_df: pd.DataFrame | None = None,
) -> dict:
    """실적(기준) + 향후 3년 매출액·영업이익 전망 테이블 & 추세 판정 생성"""
    fin_ccy = metrics.get("fin_currency") or metrics.get("currency") or "USD"
    curr_year = datetime.now().year

    # 기준(최근 연간/TTM) 값 확보
    base_label = "최근 실적"
    base_rev = metrics.get("ttm_rev")
    base_op = metrics.get("ttm_op")
    if trend_df is not None and not trend_df.empty:
        last_row = trend_df.iloc[-1]
        base_label = f"실적({last_row['기간']})"
        if pd.notna(last_row.get("매출액")):
            base_rev = float(last_row["매출액"])
        if pd.notna(last_row.get("영업이익")):
            base_op = float(last_row["영업이익"])

    base_opm = None
    if base_rev and base_rev > 0 and base_op is not None:
        base_opm = base_op / base_rev
    elif metrics.get("ttm_opm") is not None:
        base_opm = float(metrics["ttm_opm"]) / 100.0
    elif metrics.get("avg_opm") is not None:
        base_opm = float(metrics["avg_opm"]) / 100.0

    future_rows: list[dict] = []
    source_summary = ""

    # ── 1순위: 국내 종목 네이버 금융 공식 증권사 컨센서스(매출·영업이익 직접 제공) ──
    if fin_ccy == "KRW" and naver_finance_df is not None and not naver_finance_df.empty and "결산기간" in naver_finance_df.columns:
        # 은행/금융주는 Yahoo 손익계산서에 Operating Income이 없어 base_op가 비어있을 수 있으므로 네이버 최근 실적 행에서 보완
        if base_op is None:
            act_rows = naver_finance_df[~naver_finance_df["결산기간"].astype(str).str.contains("예상", na=False)]
            for _, ar in act_rows.iloc[::-1].iterrows():
                ov_act = _parse_kr_eok_num(ar.get("영업이익"))
                if ov_act is not None:
                    base_op = ov_act
                    break

        cns_rows = naver_finance_df[naver_finance_df["결산기간"].astype(str).str.contains("예상", na=False)]
        parsed_cns = []
        for _, r in cns_rows.iterrows():
            period_str = str(r["결산기간"]).replace("(예상)", "").strip()
            rv = _parse_kr_eok_num(r.get("매출액"))
            ov = _parse_kr_eok_num(r.get("영업이익"))
            if rv is not None or ov is not None:
                parsed_cns.append((period_str, rv, ov))

        if parsed_cns:
            for p_str, rv, ov in parsed_cns[:3]:
                future_rows.append({
                    "기간": f"{p_str}(E)",
                    "구분": "컨센서스(예상)",
                    "매출액": rv,
                    "영업이익": ov,
                })
            # 네이버 컨센서스가 1~2개년뿐이면 3개년까지 보수적 추세 연장
            while len(future_rows) < 3 and future_rows:
                prev = future_rows[-1]
                prev2_rev = future_rows[-2]["매출액"] if len(future_rows) >= 2 else base_rev
                prev2_op = future_rows[-2]["영업이익"] if len(future_rows) >= 2 else base_op

                g_rev = 0.05
                if prev["매출액"] and prev2_rev and prev2_rev > 0:
                    g_rev = max(min(((prev["매출액"] / prev2_rev) - 1.0) * 0.75, 0.30), -0.15)
                g_op = g_rev
                if prev["영업이익"] and prev2_op and prev2_op > 0 and prev["영업이익"] > 0:
                    g_op = max(min(((prev["영업이익"] / prev2_op) - 1.0) * 0.75, 0.35), -0.20)

                m_yr = re.search(r"(20\d{2})", prev["기간"])
                next_yr = int(m_yr.group(1)) + 1 if m_yr else (curr_year + len(future_rows))
                future_rows.append({
                    "기간": f"{next_yr}E(추정)",
                    "구분": "추세 연장 추정",
                    "매출액": prev["매출액"] * (1.0 + g_rev) if prev["매출액"] is not None else None,
                    "영업이익": prev["영업이익"] * (1.0 + g_op) if prev["영업이익"] is not None else None,
                })
            source_summary = "네이버 금융 국내 증권사 컨센서스(매출·영업이익 예상치) 기반"

    # ── 2순위: Yahoo Finance 애널리스트 컨센서스(revenue_estimate + earnings_estimate) ──
    if not future_rows and rev_est_df is not None and isinstance(rev_est_df, pd.DataFrame) and not rev_est_df.empty:
        est_map = {str(idx).strip().lower(): row for idx, row in rev_est_df.iterrows()}
        e_map = (
            {str(idx).strip().lower(): row for idx, row in earn_est_df.iterrows()}
            if (earn_est_df is not None and isinstance(earn_est_df, pd.DataFrame) and not earn_est_df.empty)
            else {}
        )

        r0 = est_map.get("0y")
        r1 = est_map.get("+1y")
        rev0 = pd.to_numeric(r0.get("avg"), errors="coerce") if r0 is not None else None
        rev1 = pd.to_numeric(r1.get("avg"), errors="coerce") if r1 is not None else None
        n_analysts = int(pd.to_numeric(r0.get("numberOfAnalysts"), errors="coerce") or 0) if r0 is not None else 0

        if rev0 is not None and pd.notna(rev0) and float(rev0) > 0:
            rev0_f = float(rev0)
            g_rev0 = pd.to_numeric(r0.get("growth"), errors="coerce") if r0 is not None else None
            g_eps0 = pd.to_numeric(e_map["0y"].get("growth"), errors="coerce") if "0y" in e_map else None

            # 마진 추세 보정 (EPS 성장률 > 매출 성장률이면 소폭 마진 개선, 반대면 소폭 축소, 연 ±2.5%p 캡)
            opm0 = base_opm
            if opm0 is not None and pd.notna(g_rev0) and pd.notna(g_eps0):
                spread = float(g_eps0) - float(g_rev0)
                delta_m = max(min(spread * 0.15, 0.025), -0.025)
                opm0 = max(min(opm0 + delta_m, 0.80), -0.50)

            op0_f = rev0_f * opm0 if opm0 is not None else None
            future_rows.append({
                "기간": f"{curr_year}E(올해)",
                "구분": "월가 컨센서스",
                "매출액": rev0_f,
                "영업이익": op0_f,
            })

            if rev1 is not None and pd.notna(rev1) and float(rev1) > 0:
                rev1_f = float(rev1)
                g_rev1 = (rev1_f / rev0_f) - 1.0
                g_eps1 = pd.to_numeric(e_map["+1y"].get("growth"), errors="coerce") if "+1y" in e_map else None
                opm1 = opm0
                if opm1 is not None and pd.notna(g_eps1):
                    spread1 = float(g_eps1) - g_rev1
                    delta_m1 = max(min(spread1 * 0.15, 0.025), -0.025)
                    opm1 = max(min(opm1 + delta_m1, 0.80), -0.50)
                op1_f = rev1_f * opm1 if opm1 is not None else None
                future_rows.append({
                    "기간": f"{curr_year+1}E(내년)",
                    "구분": "월가 컨센서스",
                    "매출액": rev1_f,
                    "영업이익": op1_f,
                })

                # 3년차(+2y): 2년차 성장률에 보수적 감속(0.75x) 적용
                g_rev2 = max(min(g_rev1 * 0.75, 0.35), -0.15)
                rev2_f = rev1_f * (1.0 + g_rev2)
                op2_f = rev2_f * opm1 if opm1 is not None else None
                future_rows.append({
                    "기간": f"{curr_year+2}E(추정)",
                    "구분": "추세 연장 추정",
                    "매출액": rev2_f,
                    "영업이익": op2_f,
                })
            else:
                g_base = float(g_rev0) if (g_rev0 is not None and pd.notna(g_rev0)) else 0.05
                g_base = max(min(g_base * 0.75, 0.30), -0.15)
                for step in (1, 2):
                    prev_r = future_rows[-1]["매출액"]
                    nr = prev_r * (1.0 + g_base * (0.85 ** (step - 1)))
                    no = nr * opm0 if opm0 is not None else None
                    future_rows.append({
                        "기간": f"{curr_year+step}E(추정)",
                        "구분": "추세 연장 추정",
                        "매출액": nr,
                        "영업이익": no,
                    })

            an_txt = f" ({n_analysts}명 참여)" if n_analysts > 0 else ""
            source_summary = f"Yahoo Finance 애널리스트 컨센서스{an_txt} + 3년차 추세 연장 추정"

    # ── 3순위 폴백: 과거 성장 추세 기반 3년 전망 ──────────────────────────────
    if not future_rows and base_rev is not None and base_rev > 0:
        hist_g = metrics.get("rev_cagr") if metrics.get("rev_cagr") is not None else metrics.get("rev_yoy")
        g_rate = max(min((float(hist_g) / 100.0) * 0.7, 0.25), -0.15) if (hist_g is not None and pd.notna(hist_g)) else 0.03
        cur_r = float(base_rev)
        for step in (1, 2, 3):
            cur_r = cur_r * (1.0 + g_rate)
            cur_o = cur_r * base_opm if base_opm is not None else None
            future_rows.append({
                "기간": f"{curr_year + step - 1}E(추정)",
                "구분": "과거 추세 추정",
                "매출액": cur_r,
                "영업이익": cur_o,
            })
        source_summary = "애널리스트 컨센서스 미제공으로 과거 성장 추세 기반 보수적 추정"

    if not future_rows:
        return {"ok": False, "df": pd.DataFrame()}

    all_rows = [{
        "기간": base_label,
        "구분": "최근 실적",
        "매출액": base_rev,
        "영업이익": base_op,
    }] + future_rows

    df = pd.DataFrame(all_rows)

    # YoY 성장률 계산
    rev_yoys, op_yoys, opms = [], [], []
    for i in range(len(df)):
        rv = df.loc[i, "매출액"]
        ov = df.loc[i, "영업이익"]
        opms.append(round((ov / rv) * 100.0, 1) if (pd.notna(rv) and pd.notna(ov) and rv > 0) else None)
        if i == 0:
            rev_yoys.append("-")
            op_yoys.append("-")
        else:
            pr, po = df.loc[i - 1, "매출액"], df.loc[i - 1, "영업이익"]
            if pd.notna(rv) and pd.notna(pr) and pr > 0:
                rev_yoys.append(f"{(rv - pr) / abs(pr) * 100.0:+.1f}%")
            else:
                rev_yoys.append("-")
            if pd.notna(ov) and pd.notna(po) and po > 0 and ov > 0:
                op_yoys.append(f"{(ov - po) / abs(po) * 100.0:+.1f}%")
            elif pd.notna(ov) and pd.notna(po) and po < 0 and ov > 0:
                op_yoys.append("흑자전환")
            elif pd.notna(ov) and pd.notna(po) and po > 0 and ov < 0:
                op_yoys.append("적자전환")
            else:
                op_yoys.append("-")

    df["매출YoY"] = rev_yoys
    df["영업이익YoY"] = op_yoys
    df["예상영업이익률(%)"] = opms

    rev_trend = _judge_3y_trend(base_rev, [r["매출액"] for r in future_rows])
    op_trend = _judge_3y_trend(base_op, [r["영업이익"] for r in future_rows])

    return {
        "ok": True,
        "fin_currency": fin_ccy,
        "source_summary": source_summary,
        "rev_trend": rev_trend,
        "op_trend": op_trend,
        "df": df,
    }
