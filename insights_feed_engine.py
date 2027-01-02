"""
투자 대가 최신 유튜브 영상 요약 & 해외 애널리스트 미래 산업 전망·Revision 실시간 엔진
- 100% 무료 공식 피드(YouTube Atom RSS + Google News Wall Street RSS + Yahoo Finance EPS/IB Revision)
- 매일 자동 갱신(KST 날짜 키 + 1시간 TTL) 및 한글 자동 요약·번역 지원
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import html as html_lib
import json
import math
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

import pandas as pd
import yfinance as yf

KST = timezone(timedelta(hours=9))

# ─────────────────────────────────────────────────────────────────────────────
# 1. 검증된 글로벌·국내 투자 대가 & 월가 유튜브 채널 (100% 공식 Atom RSS 동작 확인)
# ─────────────────────────────────────────────────────────────────────────────
GURU_YOUTUBE_CHANNELS: list[dict[str, Any]] = [
    {
        "channel_id": "UCqvaXJ1K3HheTPNjH-KpwXQ",
        "name": "Ray Dalio (레이 달리오)",
        "group": "글로벌 대가·매크로",
        "lang": "en",
        "filter_market": False,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCK-zlnUfoDHzUwXcbddtnkg",
        "name": "ARK Invest (캐시 우드)",
        "group": "글로벌 대가·미래산업",
        "lang": "en",
        "filter_market": False,
        "default_theme": "AI·반도체",
    },
    {
        "channel_id": "UCLvnJL8htRR1T9cbSccaoVw",
        "name": "Aswath Damodaran (다모다란)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCASM0cgfkJxQ1ICmRilfHLw",
        "name": "Patrick Boyle (헤지펀드)",
        "group": "글로벌 대가·매크로",
        "lang": "en",
        "filter_market": False,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCFCEuCsyWP0YkP3CZ3Mr01Q",
        "name": "The Plain Bagel (CFA)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCbta0n8i6Rljh0obO7HzG9A",
        "name": "Joseph Carlson (배당·빅테크)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCZ5V5HyAvkFrjsWkANqXscQ",
        "name": "Dividend Data (미국 배당·재무)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCDXTQ8nWmx_EhZ2v-kp7QxA",
        "name": "Ben Felix (팩터·자산배분)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UChub1tZZuWn9YYHJZZYTbMg",
        "name": "Morningstar (모닝스타 리서치)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCqoSrYgusd8ZddtMoWhjHYA",
        "name": "Schwab Network (슈왑 시황)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "AI·반도체",
    },
    {
        "channel_id": "UCBRpqrzuuqE8TZcWw75JSdw",
        "name": "The Compound (리톨츠 자산운용)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": False,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCKMeK-HGHfUFFArZ91rzv5A",
        "name": "Wealthion (월가 전략가 인터뷰)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": False,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCrp_UI8XtuYfpiqluWLD7Lw",
        "name": "CNBC Television (월가 인터뷰)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCIALMKvObZNtJ6AmdCLP7Lg",
        "name": "Bloomberg TV (글로벌 기관)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCEAZeUIeJs0IjQiqTCdVSIg",
        "name": "Yahoo Finance (애널리스트)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "AI·반도체",
    },
    {
        "channel_id": "UCoUxsWakJucWg46KW5RsvPw",
        "name": "Financial Times (FT 글로벌)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCK7tptUDHh-RYDsdxO1-5QQ",
        "name": "Wall Street Journal (WSJ)",
        "group": "월가·해외 애널리스트",
        "lang": "en",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UChlv4GSd7OQl3js-jkLOnFA",
        "name": "삼프로TV (국내 전문가)",
        "group": "국내 대표 전문가",
        "lang": "ko",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCC3yfxS5qC6PCwDzetUuEWg",
        "name": "소수몽키 (미국주식·배당)",
        "group": "국내 대표 전문가",
        "lang": "ko",
        "filter_market": False,
        "default_theme": "밸류에이션·배당",
    },
    {
        "channel_id": "UCF8AeLlUbEpKju6v1H6p8Eg",
        "name": "한국경제TV (국내 애널리스트)",
        "group": "국내 대표 전문가",
        "lang": "ko",
        "filter_market": True,
        "default_theme": "AI·반도체",
    },
    {
        "channel_id": "UClErHbdZKUnD1NyIUeQWvuQ",
        "name": "머니투데이방송 MTN (증시)",
        "group": "국내 대표 전문가",
        "lang": "ko",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
    {
        "channel_id": "UCsJ6RuBiTVWRX156FVbeaGg",
        "name": "슈카월드 (경제·산업)",
        "group": "국내 대표 전문가",
        "lang": "ko",
        "filter_market": True,
        "default_theme": "매크로·금리·환율",
    },
]

# 윤지호·오건영·월가 거장처럼 여러 방송에 출연하는 대가들의 최신 유튜브 출연 영상 자동 수집
GURU_SPOTLIGHT_YOUTUBE_FEEDS: list[dict[str, Any]] = [
    {
        "name": "윤지호 (국내 증시·반도체)",
        "group": "국내 대가 (윤지호·오건영)",
        "lang": "ko",
        "must_names": ("윤지호",),
        "query": "site:youtube.com 윤지호 when:30d",
        "hl": "ko", "gl": "KR", "ceid": "KR:ko",
        "default_theme": "AI·반도체",
    },
    {
        "name": "오건영 (금리·환율·매크로)",
        "group": "국내 대가 (윤지호·오건영)",
        "lang": "ko",
        "must_names": ("오건영",),
        "query": "site:youtube.com 오건영 when:30d",
        "hl": "ko", "gl": "KR", "ceid": "KR:ko",
        "default_theme": "매크로·금리·환율",
    },
    {
        "name": "박석중 · 김학균 (전략가)",
        "group": "국내 대가 (윤지호·오건영)",
        "lang": "ko",
        "must_names": ("박석중", "김학균"),
        "query": "site:youtube.com (박석중 OR 김학균) when:30d",
        "hl": "ko", "gl": "KR", "ceid": "KR:ko",
        "default_theme": "매크로·금리·환율",
    },
    {
        "name": "월가 전설 (버핏·막스·드러켄밀러)",
        "group": "글로벌 대가·가치투자",
        "lang": "en",
        "must_names": ("buffett", "howard marks", "druckenmiller", "jamie dimon"),
        "query": 'site:youtube.com ("Howard Marks" OR "Stanley Druckenmiller" OR "Warren Buffett" OR "Jamie Dimon") (market OR stock OR AI OR economy) when:30d',
        "hl": "en-US", "gl": "US", "ceid": "US:en",
        "default_theme": "밸류에이션·배당",
    },
]

_MARKET_KEYWORDS_EN = (
    "stock", "market", "ai", "semiconductor", "chip", "nvidia", "fed", "rate", "inflation",
    "earnings", "economy", "recession", "invest", "investor", "buffett", "dalio", "wood",
    "goldman", "morgan stanley", "jpmorgan", "analyst", "forecast", "outlook", "s&p", "nasdaq",
    "bond", "yield", "treasury", "dividend", "tech", "energy", "nuclear", "robot", "biotech",
    "tariffs", "oil", "gold", "bitcoin", "crypto", "valuation", "ipo", "spacex", "tesla",
    "apple", "microsoft", "amazon", "google", "meta", "china", "bank", "credit", "gdp",
)
_MARKET_KEYWORDS_KO = (
    "주식", "증시", "코스피", "나스닥", "미국", "연준", "금리", "환율", "인플레", "반도체",
    "엔비디아", "삼성", "하이닉스", "배당", "실적", "전망", "투자", "경제", "매크로", "채권",
    "AI", "로봇", "원전", "전력", "우주", "스페이스", "머스크", "트럼프", "관세", "유가",
    "금값", "비트코인", "월가", "애널리스트", "버핏", "부동산", "은행", "기업", "테슬라",
)

_THEME_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("AI·반도체", ("ai", "nvidia", "nvda", "semiconductor", "chip", "gpu", "hbm", "tsmc", "broadcom", "반도체", "인공지능", "엔비디아", "하이닉스")),
    ("전력·원전·에너지", ("power", "nuclear", "grid", "energy", "electricity", "oil", "solar", "전력", "원전", "에너지", "유가")),
    ("로보틱스·자율주행", ("robot", "humanoid", "tesla", "autonomous", "ev", "spacex", "로봇", "자율주행", "테슬라", "스페이스x")),
    ("바이오·헬스케어", ("biotech", "pharma", "glp-1", "obesity", "drug", "fda", "health", "바이오", "비만", "제약")),
    ("우주·방산", ("space", "defense", "aerospace", "missile", "satellite", "우주", "방산")),
    ("매크로·금리·환율", ("fed", "rate", "inflation", "recession", "treasury", "yield", "bond", "gdp", "tariff", "금리", "연준", "환율", "인플레", "경기", "채권", "관세")),
    ("밸류에이션·배당", ("valuation", "dividend", "buffett", "value", "earnings", "fcf", "배당", "가치", "실적", "버핏")),
]

_BULL_WORDS = ("upgrade", "outperform", "overweight", "buy", "bull", "surge", "rally", "boom", "beat", "raise", "upside", "상향", "강세", "돌파", "호실적", "기회", "성장")
_BEAR_WORDS = ("downgrade", "underperform", "underweight", "sell", "bear", "crash", "bubble", "warning", "risk", "recession", "cut", "slump", "하향", "약세", "위기", "버블", "경고", "하락", "침체", "리스크")


# ─────────────────────────────────────────────────────────────────────────────
# 2. 8대 미래 산업 섹터 · ETF · 대장주 (해외 애널리스트 EPS/IB Revision 추적용)
# ─────────────────────────────────────────────────────────────────────────────
FUTURE_INDUSTRIES: list[dict[str, Any]] = [
    {
        "sector": "🤖 AI · 반도체",
        "etf": "SMH",
        "leaders": ["NVDA", "AVGO", "TSM"],
        "kr_leaders": [("000660.KS", "SK하이닉스"), ("005930.KS", "삼성전자"), ("042700.KS", "한미반도체")],
        "thesis": "AI 데이터센터 학습·추론 수요 및 차세대 패키징/HBM 증설 사이클",
    },
    {
        "sector": "⚡ 전력인프라 · 원전",
        "etf": "GRID",
        "leaders": ["CEG", "VST", "ETN"],
        "kr_leaders": [("267260.KS", "HD현대일렉트릭"), ("298040.KS", "효성중공업"), ("034020.KS", "두산에너빌리티")],
        "thesis": "AI 데이터센터 전력 폭증에 따른 변압기·송배전망·SMR 원전 장기 슈퍼사이클",
    },
    {
        "sector": "🦾 로보틱스 · 자율주행",
        "etf": "BOTZ",
        "leaders": ["TSLA", "ISRG", "SYK"],
        "kr_leaders": [("005380.KS", "현대차"), ("012330.KS", "현대모비스")],
        "thesis": "피지컬 AI·휴머노이드·수술로봇·로보택시 상용화 가속",
    },
    {
        "sector": "☁️ 클라우드 · 사이버보안",
        "etf": "IGV",
        "leaders": ["MSFT", "CRWD", "PANW"],
        "kr_leaders": [("035420.KS", "NAVER"), ("018260.KS", "삼성에스디에스")],
        "thesis": "기업 AI 에이전트 도입과 제로트러스트 보안 지출 확대",
    },
    {
        "sector": "🧬 비만치료제 · AI 바이오",
        "etf": "XBI",
        "leaders": ["LLY", "NVO", "VRTX"],
        "kr_leaders": [("207940.KS", "삼성바이오로직스"), ("068270.KS", "셀트리온")],
        "thesis": "GLP-1 차세대 대사질환 치료제 및 AI 신약개발 플랫폼 확산",
    },
    {
        "sector": "🚀 우주항공 · 방산",
        "etf": "ITA",
        "leaders": ["LMT", "RTX", "RKLB"],
        "kr_leaders": [("012450.KS", "한화에어로스페이스"), ("064350.KS", "현대로템")],
        "thesis": "저궤도 위성통신·재사용 발사체 및 글로벌 방위비 구조적 증가",
    },
    {
        "sector": "🔋 차세대 에너지 · 가스터빈",
        "etf": "ICLN",
        "leaders": ["NEE", "GEV", "FSLR"],
        "kr_leaders": [("373220.KS", "LG에너지솔루션"), ("009830.KS", "한화솔루션")],
        "thesis": "청정에너지·ESS·대형 가스터빈 중심의 전력 믹스 전환",
    },
    {
        "sector": "🏦 디지털 금융 · 글로벌 결제",
        "etf": "FINX",
        "leaders": ["V", "MA", "COIN"],
        "kr_leaders": [("105560.KS", "KB금융"), ("323410.KS", "카카오뱅크")],
        "thesis": "스테이블코인·크로스보더 디지털 결제 및 자본시장 토큰화",
    },
]

# 해외 애널리스트 미래 산업 뉴스·리포트 RSS 쿼리 (매일 실시간 갱신)
ANALYST_REPORT_TOPICS: dict[str, str] = {
    "🌐 월가 전략가 · 시장 전망": '("Goldman Sachs" OR "Morgan Stanley" OR "JPMorgan" OR "Bank of America") (outlook OR forecast OR "S&P 500" OR target) when:7d',
    "🤖 AI · 반도체 전망": '(analyst OR "Goldman Sachs" OR "Morgan Stanley" OR Bernstein OR UBS) ("AI chips" OR semiconductor OR Nvidia OR "data center") (upgrade OR target OR outlook) when:10d',
    "⚡ 전력 · 원전 · 데이터센터": '(analyst OR "Morgan Stanley" OR "Goldman Sachs" OR JPMorgan) ("nuclear power" OR "data center power" OR "electric grid" OR SMR) outlook when:14d',
    "🦾 로보틱스 · 자율주행": '(analyst OR "Morgan Stanley" OR "Goldman Sachs" OR ARK) (humanoid OR robotics OR robotaxi OR "physical AI") outlook when:14d',
    "🧬 바이오 · 비만치료제": '(analyst OR "Goldman Sachs" OR JPMorgan OR BofA) (GLP-1 OR "weight loss drug" OR biotech OR "AI drug") (upgrade OR outlook OR forecast) when:14d',
    "🚀 우주 · 방산 산업": '(analyst OR "Morgan Stanley" OR BofA OR JPMorgan) (space OR satellite OR defense OR aerospace) (upgrade OR outlook OR forecast) when:14d',
}


def _http_get_bytes(url: str, timeout: int = 8) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _translate_en_to_ko_single(text: str) -> str:
    txt = (text or "").strip()
    if not txt or re.search(r"[가-힣]", txt):
        return txt
    # 1) Google Translate 단건
    try:
        q = urllib.parse.quote(txt[:460])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=ko&dt=t&q={q}"
        raw = _http_get_bytes(url, timeout=5).decode("utf-8", errors="ignore")
        data = json.loads(raw)
        if isinstance(data, list) and data and isinstance(data[0], list):
            joined = "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0])
            if joined.strip():
                return joined.strip()
    except Exception:
        pass
    # 2) MyMemory 무료 번역 폴백 (Google 429 제한 시 자동 전환)
    try:
        q = urllib.parse.quote(txt[:460])
        url = f"https://api.mymemory.translated.net/get?q={q}&langpair=en|ko"
        raw = _http_get_bytes(url, timeout=6).decode("utf-8", errors="ignore")
        d = json.loads(raw)
        tr = str((d.get("responseData") or {}).get("translatedText") or "").strip()
        if tr and "MYMEMORY WARNING" not in tr.upper():
            return tr
    except Exception:
        pass
    return txt


def _batch_translate_en_to_ko(texts: list[str]) -> list[str]:
    """여러 영문 문장을 묶음(Batch)으로 번역해 429 차단을 방지하고 MyMemory 폴백까지 지원"""
    out = list(texts)
    en_indices = [i for i, t in enumerate(texts) if (t or "").strip() and not re.search(r"[가-힣]", t)]
    if not en_indices:
        return out

    # 8개씩 묶어 Google Translate 호출 (동시 폭주 차단)
    sep = "\n"
    remaining: list[int] = []
    for start in range(0, len(en_indices), 8):
        chunk_idx = en_indices[start : start + 8]
        chunk_txts = [re.sub(r"\s+", " ", texts[i]).strip()[:260] for i in chunk_idx]
        payload = sep.join(chunk_txts)
        ok_chunk = False
        try:
            q = urllib.parse.quote(payload)
            url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=ko&dt=t&q={q}"
            raw = _http_get_bytes(url, timeout=6).decode("utf-8", errors="ignore")
            data = json.loads(raw)
            if isinstance(data, list) and data and isinstance(data[0], list):
                joined = "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0])
                lines = [ln.strip() for ln in joined.splitlines() if ln.strip()]
                if len(lines) == len(chunk_idx):
                    for ci, tr_ln in zip(chunk_idx, lines):
                        out[ci] = tr_ln
                    ok_chunk = True
        except Exception:
            pass
        if not ok_chunk:
            remaining.extend(chunk_idx)

    # Google 429 등으로 남은 항목만 MyMemory로 안전 폴백 (최대 16개 병렬 4스레드)
    if remaining:
        def _mm_one(idx_i: int) -> tuple[int, str]:
            txt = re.sub(r"\s+", " ", texts[idx_i]).strip()[:420]
            try:
                q = urllib.parse.quote(txt)
                url = f"https://api.mymemory.translated.net/get?q={q}&langpair=en|ko"
                raw = _http_get_bytes(url, timeout=6).decode("utf-8", errors="ignore")
                d = json.loads(raw)
                tr = str((d.get("responseData") or {}).get("translatedText") or "").strip()
                if tr and "MYMEMORY WARNING" not in tr.upper():
                    return idx_i, tr
            except Exception:
                pass
            return idx_i, texts[idx_i]

        with ThreadPoolExecutor(max_workers=4) as ex:
            for idx_i, tr_txt in ex.map(_mm_one, remaining[:24]):
                out[idx_i] = tr_txt
    return out


def _detect_theme(text: str, default_theme: str = "시장·투자") -> str:
    lo = (text or "").lower()
    for theme, kws in _THEME_RULES:
        if any(k in lo for k in kws):
            return theme
    return default_theme


def _detect_tone(text: str) -> str:
    lo = (text or "").lower()
    b_cnt = sum(1 for w in _BULL_WORDS if w in lo)
    r_cnt = sum(1 for w in _BEAR_WORDS if w in lo)
    if b_cnt > r_cnt:
        return "🟢 강세·상향"
    if r_cnt > b_cnt:
        return "🔴 주의·하향"
    return "⚪ 중립·전망"


def _fmt_rel_time_kst(dt_utc: datetime | None) -> tuple[str, str]:
    if dt_utc is None:
        return "-", "-"
    dt_kst = dt_utc.astimezone(KST)
    now_kst = datetime.now(KST)
    diff_sec = max((now_kst - dt_kst).total_seconds(), 0.0)
    if diff_sec < 3600:
        rel = f"{max(int(diff_sec // 60), 1)}분 전"
    elif diff_sec < 86400:
        rel = f"{int(diff_sec // 3600)}시간 전"
    else:
        rel = f"{int(diff_sec // 86400)}일 전"
    return dt_kst.strftime("%Y-%m-%d %H:%M"), rel


def _summarize_yt_description(desc: str, title: str, lang: str) -> tuple[str, str]:
    """유튜브 영상 설명에서 광고/링크를 걷어내고 (핵심 요약, 출처 배지) 반환"""
    raw = (desc or "").strip()
    if not raw:
        return title, "🎬 제목 기반"

    # 1) 타임스탬프 챕터가 있으면 핵심 목차 3~4개 추출
    chapter_lines: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if re.match(r"^\d{1,2}:\d{2}(:\d{2})?\s+\S+", s):
            cleaned_ch = re.sub(r"https?://\S+", "", s).strip()
            if len(cleaned_ch) >= 6:
                chapter_lines.append(cleaned_ch)
    if len(chapter_lines) >= 2:
        joined = " · ".join(chapter_lines[:4])
        return joined[:260], "📑 목차 요약"

    # 2) 일반 설명문: 광고/구독/링크 줄 제거 후 앞 2~3문장 추출
    skip_pat = re.compile(
        r"(https?://|subscribe|follow us|twitter|instagram|facebook|discord|patreon|sponsor|promo code|"
        r"download the free|turn on notifications|sign up|disclaimer|not financial advice|구독|좋아요|알림|문의|제휴|협찬)",
        re.IGNORECASE,
    )
    good_lines: list[str] = []
    for line in raw.splitlines():
        s = re.sub(r"https?://\S+", "", line).strip()
        if len(s) < 18:
            continue
        if skip_pat.search(s):
            continue
        good_lines.append(s)
        if sum(len(x) for x in good_lines) >= 240 or len(good_lines) >= 3:
            break

    summary_raw = " ".join(good_lines).strip()
    if not summary_raw:
        return title, "🎬 제목 기반"
    summary_raw = re.sub(r"\s+", " ", summary_raw)[:260]
    return summary_raw, "📝 설명 요약"


def _fetch_one_yt_channel(ch: dict[str, Any], max_per_ch: int = 5) -> list[dict[str, Any]]:
    cid = ch["channel_id"]
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    try:
        xml_bytes = _http_get_bytes(url, timeout=8)
        root = ET.fromstring(xml_bytes)
    except Exception:
        return []

    ns = {
        "a": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "m": "http://search.yahoo.com/mrss/",
    }
    out: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ns):
        title_orig = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
        vid_id = (entry.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        pub_s = (entry.findtext("a:published", default="", namespaces=ns) or "").strip()
        desc = (entry.findtext("m:group/m:description", default="", namespaces=ns) or "").strip()
        views_el = entry.find("m:group/m:community/m:statistics", ns)
        views_n = int(views_el.attrib.get("views", "0")) if (views_el is not None and views_el.attrib.get("views", "").isdigit()) else 0
        thumb_el = entry.find("m:group/m:thumbnail", ns)
        thumb_url = thumb_el.attrib.get("url", "") if thumb_el is not None else (f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg" if vid_id else "")

        if not title_orig or not vid_id:
            continue

        # 종합 뉴스 채널은 투자/시장/산업 관련 영상만 선별
        if ch.get("filter_market"):
            hay = f"{title_orig} {desc[:250]}".lower()
            kws = _MARKET_KEYWORDS_KO if ch["lang"] == "ko" else _MARKET_KEYWORDS_EN
            if not any(k in hay for k in kws):
                continue

        dt_utc = None
        try:
            dt_utc = datetime.fromisoformat(pub_s.replace("Z", "+00:00"))
        except Exception:
            pass

        date_kst, rel_str = _fmt_rel_time_kst(dt_utc)
        summary_raw, sum_badge = _summarize_yt_description(desc, title_orig, ch["lang"])
        theme = _detect_theme(f"{title_orig} {desc[:200]}", ch["default_theme"])
        tone = _detect_tone(title_orig)

        out.append({
            "channel": ch["name"],
            "group": ch["group"],
            "title_ko": title_orig,
            "title_orig": title_orig,
            "summary_ko": summary_raw,
            "summary_badge": sum_badge,
            "theme": theme,
            "tone": tone,
            "published_kst": date_kst,
            "rel_time": rel_str,
            "published_ts": dt_utc.timestamp() if dt_utc else 0.0,
            "views": views_n,
            "url": f"https://www.youtube.com/watch?v={vid_id}",
            "thumb": thumb_url,
            "lang": ch["lang"],
        })
        if len(out) >= max_per_ch:
            break
    return out


def _fetch_one_spotlight_yt(sp: dict[str, Any], max_items: int = 5) -> list[dict[str, Any]]:
    """윤지호·오건영·버핏·하워드 막스 등 인물 기반 최신 유튜브 출연 영상 조회 (오탐 2차 필터 적용)"""
    url = (
        f"https://news.google.com/rss/search?q={urllib.parse.quote(sp['query'])}"
        f"&hl={sp['hl']}&gl={sp['gl']}&ceid={sp['ceid']}"
    )
    try:
        root = ET.fromstring(_http_get_bytes(url, timeout=8))
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    must_names = tuple(m.lower() for m in (sp.get("must_names") or ()))
    mkt_kws = _MARKET_KEYWORDS_KO if sp["lang"] == "ko" else _MARKET_KEYWORDS_EN
    for it in root.findall(".//item"):
        raw_t = html_lib.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        pub_s = (it.findtext("pubDate") or "").strip()
        if not raw_t or not link:
            continue
        clean_t = re.sub(r"\s*-\s*YouTube\s*$", "", raw_t, flags=re.IGNORECASE).strip()
        t_lo = clean_t.lower()
        # 2차 검증: 인물명 또는 투자/경제 키워드가 제목에 반드시 포함되어야 함 (동명이인·비투자 시사 영상 차단)
        has_name = (not must_names) or any(nm in t_lo for nm in must_names)
        has_mkt = any(k.lower() in t_lo for k in mkt_kws)
        if not (has_name and has_mkt):
            continue
        norm_k = t_lo[:55]
        if norm_k in seen:
            continue
        seen.add(norm_k)
        dt_utc = None
        try:
            dt_utc = parsedate_to_datetime(pub_s)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
        except Exception:
            pass
        date_kst, rel_str = _fmt_rel_time_kst(dt_utc)
        out.append({
            "channel": sp["name"],
            "group": sp["group"],
            "title_ko": clean_t,
            "title_orig": clean_t,
            "summary_ko": f"{sp['name']} 최신 출연·인터뷰 영상 ({date_kst[:10]})",
            "summary_badge": "🎬 제목 기반",
            "theme": _detect_theme(clean_t, sp["default_theme"]),
            "tone": _detect_tone(clean_t),
            "published_kst": date_kst,
            "rel_time": rel_str,
            "published_ts": dt_utc.timestamp() if dt_utc else 0.0,
            "views": 0,
            "url": link,
            "thumb": "",
            "lang": sp["lang"],
        })
        if len(out) >= max_items:
            break
    return out


def fetch_guru_youtube_briefings(max_per_channel: int = 3) -> dict[str, Any]:
    """글로벌·국내 투자 대가 22개 공식 채널 + 윤지호·오건영 등 스포트라이트 최신 영상 일괄 조회·요약"""
    all_items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=14) as ex:
        futs_ch = [ex.submit(_fetch_one_yt_channel, c, max_per_channel) for c in GURU_YOUTUBE_CHANNELS]
        futs_sp = [ex.submit(_fetch_one_spotlight_yt, sp, 5) for sp in GURU_SPOTLIGHT_YOUTUBE_FEEDS]
        for f in futs_ch + futs_sp:
            try:
                all_items.extend(f.result())
            except Exception:
                pass

    # 중복 제거 후 최신순 정렬
    all_items.sort(key=lambda x: x.get("published_ts", 0.0), reverse=True)
    dedup: list[dict[str, Any]] = []
    seen_k: set[str] = set()
    for it in all_items:
        k = re.sub(r"\s+", " ", it["title_orig"]).strip().lower()[:55]
        if k in seen_k:
            continue
        seen_k.add(k)
        dedup.append(it)

    # 상위 36개 영문 제목·요약을 묶음 번역 (429 방지 + MyMemory 폴백)
    top_slice = dedup[:36]
    tr_titles = _batch_translate_en_to_ko([it["title_orig"] for it in top_slice])
    tr_sums = _batch_translate_en_to_ko([it["summary_ko"] for it in top_slice])
    for it, tt, ts in zip(top_slice, tr_titles, tr_sums):
        it["title_ko"] = tt
        it["summary_ko"] = ts
        it["tone"] = _detect_tone(f"{it['title_orig']} {tt}")

    return {
        "updated_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "count": len(dedup),
        "items": dedup,
    }


def _finite(v: Any) -> float | None:
    if v is None:
        return None
    try:
        fv = float(v)
        return fv if math.isfinite(fv) else None
    except Exception:
        return None


def _fetch_one_industry_revision(item: dict[str, Any], spy_6m_ret: float | None = None) -> dict[str, Any]:
    """1개 미래 산업 섹터의 ETF 6개월 모멘텀·상대강도 + 대장주 균등가중 EPS/IB Revision·향후 12개월 성장전망 집계"""
    etf_tk = item["etf"]
    ret_1m = None
    ret_3m = None
    ret_6m = None
    dd_52w = None
    try:
        hist = yf.Ticker(etf_tk).history(period="1y")
        if isinstance(hist, pd.DataFrame) and not hist.empty and "Close" in hist.columns:
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if not closes.empty:
                last_c = float(closes.iloc[-1])
                hi_52 = float(closes.max())
                if hi_52 > 0:
                    dd_52w = round(((last_c / hi_52) - 1.0) * 100.0, 1)
                if len(closes) >= 22 and float(closes.iloc[-22]) > 0:
                    ret_1m = round(((last_c / float(closes.iloc[-22])) - 1.0) * 100.0, 1)
                if len(closes) >= 63 and float(closes.iloc[-63]) > 0:
                    ret_3m = round(((last_c / float(closes.iloc[-63])) - 1.0) * 100.0, 1)
                if len(closes) >= 126 and float(closes.iloc[-126]) > 0:
                    ret_6m = round(((last_c / float(closes.iloc[-126])) - 1.0) * 100.0, 1)
                elif len(closes) >= 40 and float(closes.iloc[0]) > 0:
                    ret_6m = round(((last_c / float(closes.iloc[0])) - 1.0) * 100.0, 1)
    except Exception:
        pass

    rs_6m = round(ret_6m - spy_6m_ret, 1) if (ret_6m is not None and spy_6m_ret is not None) else None

    eps_up_total = 0
    eps_dn_total = 0
    eps_valid_cnt = 0
    leader_up_ratios: list[float] = []
    upsides: list[float] = []
    f_pes: list[float] = []
    fwd_eps_g_list: list[float] = []
    fwd_rev_g_list: list[float] = []
    ib_up = 0
    ib_dn = 0
    recent_ib_notes: list[str] = []

    for ltk in item["leaders"]:
        try:
            st_obj = yf.Ticker(ltk)
            inf = st_obj.info or {}
            px = _finite(inf.get("currentPrice") or inf.get("regularMarketPrice"))
            tp = _finite(inf.get("targetMeanPrice"))
            if px and px > 0 and tp and tp > 0:
                upsides.append(((tp - px) / px) * 100.0)
            fpe = _finite(inf.get("forwardPE"))
            if fpe is not None and 2.0 <= fpe <= 150.0:
                f_pes.append(fpe)

            # 향후 12개월(+1y / 0y) 컨센서스 EPS 성장률 & 매출 성장률 (선행 핵심 지표)
            ee_df = getattr(st_obj, "earnings_estimate", None)
            if isinstance(ee_df, pd.DataFrame) and not ee_df.empty and "growth" in ee_df.columns:
                g_val = None
                for row_k in ("+1y", "0y"):
                    if row_k in ee_df.index:
                        gv = _finite(ee_df.loc[row_k, "growth"])
                        if gv is not None and -1.0 <= gv <= 3.0:
                            g_val = gv * 100.0
                            break
                if g_val is not None:
                    fwd_eps_g_list.append(g_val)

            re_df = getattr(st_obj, "revenue_estimate", None)
            if isinstance(re_df, pd.DataFrame) and not re_df.empty and "growth" in re_df.columns:
                rg_val = None
                for row_k in ("+1y", "0y"):
                    if row_k in re_df.index:
                        gv = _finite(re_df.loc[row_k, "growth"])
                        if gv is not None and -0.8 <= gv <= 2.5:
                            rg_val = gv * 100.0
                            break
                if rg_val is not None:
                    fwd_rev_g_list.append(rg_val)

            # EPS Revision (최근 30일 상향 vs 하향 — 종목별 균등가중 + 결측 구분)
            rev_df = getattr(st_obj, "eps_revisions", None)
            if isinstance(rev_df, pd.DataFrame) and not rev_df.empty:
                col_up = next((c for c in rev_df.columns if "upLast30days" in str(c)), None)
                col_dn = next((c for c in rev_df.columns if "downLast30days" in str(c)), None)
                u_s = pd.to_numeric(rev_df[col_up], errors="coerce").dropna() if col_up is not None else pd.Series(dtype=float)
                d_s = pd.to_numeric(rev_df[col_dn], errors="coerce").dropna() if col_dn is not None else pd.Series(dtype=float)
                if not u_s.empty or not d_s.empty:
                    u_i = int(u_s.sum())
                    d_i = int(d_s.sum())
                    eps_up_total += u_i
                    eps_dn_total += d_i
                    eps_valid_cnt += 1
                    if (u_i + d_i) > 0:
                        leader_up_ratios.append((u_i / (u_i + d_i)) * 100.0)

            # 최근 45일 글로벌 IB 목표가·투자의견 변경
            ud = getattr(st_obj, "upgrades_downgrades", None)
            if isinstance(ud, pd.DataFrame) and not ud.empty:
                ud_r = ud.reset_index()
                dt_col = ud_r.columns[0]
                ud_r[dt_col] = pd.to_datetime(ud_r[dt_col], errors="coerce")
                cutoff = pd.Timestamp.now(tz=ud_r[dt_col].dt.tz) - pd.Timedelta(days=45)
                recent_ud = ud_r[ud_r[dt_col] >= cutoff].head(6)
                for _, ur in recent_ud.iterrows():
                    act = str(ur.get("Action") or "").lower()
                    pt_act = str(ur.get("priceTargetAction") or "").lower()
                    firm = str(ur.get("Firm") or "").strip()
                    if act in ("up", "upgrade") or pt_act == "raises":
                        ib_up += 1
                        if firm and len(recent_ib_notes) < 2:
                            recent_ib_notes.append(f"{ltk}↑({firm})")
                    elif act in ("down", "downgrade") or pt_act == "lowers":
                        ib_dn += 1
                        if firm and len(recent_ib_notes) < 2:
                            recent_ib_notes.append(f"{ltk}↓({firm})")
        except Exception:
            continue

    avg_upside = round(sum(upsides) / len(upsides), 1) if upsides else None
    avg_fpe = round(sum(f_pes) / len(f_pes), 1) if f_pes else None
    avg_fwd_eps_g = round(sum(fwd_eps_g_list) / len(fwd_eps_g_list), 1) if fwd_eps_g_list else None
    avg_fwd_rev_g = round(sum(fwd_rev_g_list) / len(fwd_rev_g_list), 1) if fwd_rev_g_list else None
    eq_up_ratio = round(sum(leader_up_ratios) / len(leader_up_ratios), 1) if leader_up_ratios else None
    eps_up_out = eps_up_total if eps_valid_cnt > 0 else None
    eps_dn_out = eps_dn_total if eps_valid_cnt > 0 else None

    if eq_up_ratio is None and ib_up == 0 and ib_dn == 0:
        rev_sig = "⚪ 데이터 부족"
    elif (eq_up_ratio is not None and eq_up_ratio >= 60.0) or (eq_up_ratio is None and ib_up > ib_dn and (avg_upside or 0) >= 8):
        rev_sig = "🟢 상향 우세"
    elif (eq_up_ratio is not None and eq_up_ratio <= 40.0) or (ib_dn > ib_up + 1):
        rev_sig = "🔴 하향 주의"
    else:
        rev_sig = "🟡 혼조·관망"

    if avg_fpe is None:
        val_sig = "⚪ 미확인"
    elif avg_fpe >= 45.0:
        val_sig = "🔴 고평가 주의"
    elif avg_fpe >= 28.0:
        val_sig = "🟡 다소 높음"
    else:
        val_sig = "🟢 적정·합리"

    # ── 향후 6~12개월 선행 예측 스코어 (기본 정량 85점 + 유튜브·리포트 15점 = 100점) ──
    # 1) 향후 12개월 EPS·매출 성장 전망 (25점)
    sc_growth = 12.5
    if avg_fwd_eps_g is not None or avg_fwd_rev_g is not None:
        eg = avg_fwd_eps_g if avg_fwd_eps_g is not None else 10.0
        rg = avg_fwd_rev_g if avg_fwd_rev_g is not None else 8.0
        sc_g_e = min(max((eg + 5.0) / 35.0, 0.0), 1.0) * 15.0
        sc_g_r = min(max((rg + 2.0) / 22.0, 0.0), 1.0) * 10.0
        sc_growth = sc_g_e + sc_g_r

    # 2) 애널리스트 30일 균등가중 EPS Revision & IB 상향 모멘텀 (25점)
    sc_rev = 12.5
    if eq_up_ratio is not None:
        sc_rev = (eq_up_ratio / 100.0) * 20.0
        ib_net = ib_up - ib_dn
        sc_rev += min(max((ib_net + 3.0) / 6.0, 0.0), 1.0) * 5.0

    # 3) 월가 12개월 목표가 상승여력 + Forward PER 안전마진 (20점)
    sc_val = 10.0
    if avg_upside is not None:
        sc_tp = min(max((avg_upside + 5.0) / 40.0, 0.0), 1.0) * 14.0
        if avg_fpe is None:
            sc_pe = 3.0
        elif avg_fpe <= 22.0:
            sc_pe = 6.0
        elif avg_fpe <= 35.0:
            sc_pe = 4.0
        elif avg_fpe <= 50.0:
            sc_pe = 2.0
        else:
            sc_pe = 0.0
        sc_val = sc_tp + sc_pe

    # 4) 6개월 S&P 500 대비 상대강도(RS) 선행 추세 (15점)
    sc_rs = 7.5
    if rs_6m is not None:
        sc_rs = min(max((rs_6m + 15.0) / 35.0, 0.0), 1.0) * 15.0

    # 5) 대가 유튜브 + 해외 리포트 선행 신호 (15점 — 기본 7.5점, analyze_mentions_and_3m_trend에서 실측 통합)
    sc_media = 7.5
    lead_score = round(min(max(sc_growth + sc_rev + sc_val + sc_rs + sc_media, 0.0), 100.0), 1)
    if lead_score >= 74.0:
        lead_grade = "🚀 강력 선행 주도"
    elif lead_score >= 60.0:
        lead_grade = "🟢 유망 선행"
    elif lead_score >= 46.0:
        lead_grade = "🟡 선별·중립"
    else:
        lead_grade = "🔴 둔화·경계"

    # 6개월 선행 국면 판정 (실적 상향 + 상대강도 + 고점 대비 낙폭 조합)
    if (eq_up_ratio or 50) >= 60.0 and (avg_fwd_eps_g or 0) >= 12.0:
        if dd_52w is not None and dd_52w <= -12.0:
            cycle_phase = "🌱 눌림목 선행 기회"
        elif avg_fpe is not None and avg_fpe >= 45.0:
            cycle_phase = "⚠️ 실적좋으나 고평가"
        else:
            cycle_phase = "🔥 주도 확장 국면"
    elif (eq_up_ratio or 50) <= 42.0:
        cycle_phase = "❄️ 실적 둔화·조정"
    else:
        cycle_phase = "⚖️ 탐색·선별 국면"

    score_breakdown = f"성장 {sc_growth:.0f}/25 · Rev {sc_rev:.0f}/25 · 밸류 {sc_val:.0f}/20 · RS {sc_rs:.0f}/15 · 유튜브·리포트 {sc_media:.0f}/15"
    if avg_fpe is not None and avg_fpe >= 40.0:
        risk_line = f"평균 Fwd PER {avg_fpe:.1f}배 고평가 부담 — 금리 상승 시 조정 폭 주의"
    elif eq_up_ratio is not None and eq_up_ratio < 50.0:
        risk_line = f"최근 30일 EPS 하향 비중 {100.0 - eq_up_ratio:.0f}% — 실적 바닥 확인 필요"
    elif dd_52w is not None and dd_52w <= -20.0:
        risk_line = f"52주 고점 대비 {dd_52w:.1f}% 하락 구간 — 추세 확인 후 분할 진입 권장"
    elif rs_6m is not None and rs_6m < -5.0:
        risk_line = f"6개월 S&P 대비 {rs_6m:+.1f}%p 부진 — 시장 주도력 회복 점검 필요"
    else:
        risk_line = "단기 실적 가이던스 변화 및 거시 금리 변동성 주기적 점검 권장"

    kr_names_str = ", ".join(nm for _, nm in (item.get("kr_leaders") or [])) or "-"

    return {
        "미래 산업": item["sector"],
        "선행 예측 점수": lead_score,
        "향후 6~12개월 전망": lead_grade,
        "선행 국면": cycle_phase,
        "점수 분해": score_breakdown,
        "핵심 리스크": risk_line,
        "향후 EPS 성장": avg_fwd_eps_g,
        "향후 매출 성장": avg_fwd_rev_g,
        "Revision 판정": rev_sig,
        "상향 비중(균등)": eq_up_ratio,
        "평균 Fwd PER": avg_fpe,
        "가격 부담": val_sig,
        "52주 고점대비": dd_52w,
        "1개월 수익률": ret_1m,
        "3개월 수익률": ret_3m,
        "6개월 수익률": ret_6m,
        "S&P대비 6M RS": rs_6m,
        "EPS 상향(30일)": eps_up_out,
        "EPS 하향(30일)": eps_dn_out,
        "확인 종목": f"{eps_valid_cnt}/{len(item['leaders'])}개사",
        "월가 목표가 여력": avg_upside,
        "IB 상향/하향": f"↑{ib_up} / ↓{ib_dn}",
        "최근 IB 동향": ", ".join(recent_ib_notes) if recent_ib_notes else "-",
        "대표 ETF": etf_tk,
        "대장주": ", ".join(item["leaders"]),
        "국내 수혜주": kr_names_str,
        "핵심 투자 포인트": item["thesis"],
        "_sc_growth": round(sc_growth, 1),
        "_sc_rev": round(sc_rev, 1),
        "_sc_val": round(sc_val, 1),
        "_sc_rs": round(sc_rs, 1),
        "_leaders": item["leaders"],
        "_kr_leaders": item.get("kr_leaders") or [],
    }


def fetch_future_industry_revisions() -> dict[str, Any]:
    """8대 미래 산업 섹터의 향후 6~12개월 선행 예측 스코어 & EPS/IB Revision 일괄 조회"""
    spy_6m = None
    try:
        sh = yf.Ticker("SPY").history(period="1y")
        if isinstance(sh, pd.DataFrame) and not sh.empty and "Close" in sh.columns:
            sc = pd.to_numeric(sh["Close"], errors="coerce").dropna()
            if len(sc) >= 126 and float(sc.iloc[-126]) > 0:
                spy_6m = round(((float(sc.iloc[-1]) / float(sc.iloc[-126])) - 1.0) * 100.0, 1)
    except Exception:
        pass
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(lambda it: _fetch_one_industry_revision(it, spy_6m), FUTURE_INDUSTRIES))
    df = pd.DataFrame(rows)
    if not df.empty and "선행 예측 점수" in df.columns:
        df = df.sort_values("선행 예측 점수", ascending=False).reset_index(drop=True)
    return {
        "updated_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "spy_6m": spy_6m,
        "df": df,
    }


def _fetch_one_analyst_topic(topic_name: str, query: str, max_items: int = 8) -> list[dict[str, Any]]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-US&gl=US&ceid=US:en"
    try:
        xml_bytes = _http_get_bytes(url, timeout=8)
        root = ET.fromstring(xml_bytes)
    except Exception:
        return []

    items_out: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for it in root.findall(".//item"):
        raw_title = html_lib.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        pub_s = (it.findtext("pubDate") or "").strip()
        source = (it.findtext("source") or "").strip()

        if not raw_title or not link:
            continue
        # 제목 끝 " - Source" 분리
        if " - " in raw_title and not source:
            parts = raw_title.rsplit(" - ", 1)
            raw_title, source = parts[0].strip(), parts[1].strip()
        elif source and raw_title.endswith(f" - {source}"):
            raw_title = raw_title[: -(len(source) + 3)].strip()

        norm_k = raw_title.lower()[:60]
        if norm_k in seen_titles:
            continue
        seen_titles.add(norm_k)

        dt_utc = None
        try:
            dt_utc = parsedate_to_datetime(pub_s)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
        except Exception:
            pass

        date_kst, rel_str = _fmt_rel_time_kst(dt_utc)
        tone = _detect_tone(raw_title)

        items_out.append({
            "topic": topic_name,
            "title_ko": raw_title,
            "title_orig": raw_title,
            "source": source or "Wall Street / Global News",
            "tone": tone,
            "published_kst": date_kst,
            "rel_time": rel_str,
            "published_ts": dt_utc.timestamp() if dt_utc else 0.0,
            "url": link,
        })
        if len(items_out) >= max_items:
            break
    return items_out


def fetch_global_analyst_reports(topic: str | None = None) -> dict[str, Any]:
    """해외 IB·애널리스트 미래 산업 전망 및 투자의견 변경 리포트 실시간 조회"""
    targets = (
        [(topic, ANALYST_REPORT_TOPICS[topic])]
        if (topic and topic in ANALYST_REPORT_TOPICS)
        else list(ANALYST_REPORT_TOPICS.items())
    )
    all_items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_fetch_one_analyst_topic, k, q, 8 if topic else 4) for k, q in targets]
        for f in futs:
            try:
                all_items.extend(f.result())
            except Exception:
                pass
    all_items.sort(key=lambda x: x.get("published_ts", 0.0), reverse=True)
    top_slice = all_items[:24]
    tr_titles = _batch_translate_en_to_ko([it["title_orig"] for it in top_slice])
    for it, tt in zip(top_slice, tr_titles):
        it["title_ko"] = tt
        it["tone"] = _detect_tone(f"{it['title_orig']} {tt}")
    return {
        "updated_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "count": len(all_items),
        "items": all_items,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. 대가 유튜브 + 해외 애널리스트 리포트 언급 산업군·종목 비중(%) & 3개월 변동 분석
# ─────────────────────────────────────────────────────────────────────────────
_MENTION_INDUSTRY_RULES: list[dict[str, Any]] = [
    {"name": "🤖 AI · 반도체", "etf": "SMH", "kws": ("ai", "nvidia", "nvda", "semiconductor", "chip", "gpu", "hbm", "tsmc", "broadcom", "amd", "반도체", "인공지능", "엔비디아", "하이닉스")},
    {"name": "⚡ 전력인프라 · 원전", "etf": "GRID", "kws": ("nuclear", "power", "grid", "smr", "electricity", "utility", "data center power", "전력", "원전", "송전", "변압기")},
    {"name": "🦾 로보틱스 · 자율주행", "etf": "BOTZ", "kws": ("robot", "humanoid", "robotaxi", "autonomous", "tesla", "physical ai", "로봇", "휴머노이드", "자율주행", "테슬라")},
    {"name": "☁️ 클라우드 · 사이버보안", "etf": "IGV", "kws": ("cloud", "saas", "software", "cybersecurity", "microsoft", "azure", "aws", "클라우드", "소프트웨어", "보안")},
    {"name": "🧬 비만치료제 · AI 바이오", "etf": "XBI", "kws": ("biotech", "pharma", "glp-1", "obesity", "weight loss", "lilly", "novo", "fda", "drug", "바이오", "비만", "제약")},
    {"name": "🚀 우주항공 · 방산", "etf": "ITA", "kws": ("space", "spacex", "satellite", "defense", "aerospace", "missile", "rocket", "우주", "스페이스", "방산", "위성")},
    {"name": "🔋 차세대 에너지 · ESS", "etf": "ICLN", "kws": ("clean energy", "solar", "battery", "ess", "renewable", "turbine", "vernova", "친환경", "배터리", "태양광")},
    {"name": "🏦 디지털 금융 · 크립토", "etf": "FINX", "kws": ("bitcoin", "crypto", "fintech", "stablecoin", "coinbase", "visa", "mastercard", "payment", "비트코인", "크립토", "핀테크", "스테이블코인", "결제")},
    {"name": "🌐 매크로 · 지수 · 금리", "etf": "SPY", "kws": ("s&p 500", "nasdaq", "fed", "inflation", "recession", "treasury", "rate cut", "tariff", "금리", "연준", "인플레", "환율", "관세", "경기")},
]

_MENTION_STOCK_PATTERNS: list[dict[str, Any]] = [
    {"ticker": "NVDA", "name": "엔비디아 (NVDA)", "sector": "AI·반도체", "pat": r"\b(nvda|nvidia)\b|엔비디아"},
    {"ticker": "MSFT", "name": "마이크로소프트 (MSFT)", "sector": "클라우드·AI", "pat": r"\b(msft|microsoft)\b|마이크로소프트"},
    {"ticker": "AAPL", "name": "애플 (AAPL)", "sector": "빅테크", "pat": r"\b(aapl|apple)\b|애플"},
    {"ticker": "TSLA", "name": "테슬라 (TSLA)", "sector": "로보틱스·EV", "pat": r"\b(tsla|tesla)\b|테슬라"},
    {"ticker": "AVGO", "name": "브로드컴 (AVGO)", "sector": "AI·반도체", "pat": r"\b(avgo|broadcom)\b|브로드컴"},
    {"ticker": "AMD", "name": "AMD", "sector": "AI·반도체", "pat": r"\bamd\b"},
    {"ticker": "TSM", "name": "TSMC (TSM)", "sector": "AI·반도체", "pat": r"\b(tsm|tsmc)\b"},
    {"ticker": "AMZN", "name": "아마존 (AMZN)", "sector": "클라우드·커머스", "pat": r"\b(amzn|amazon)\b|아마존"},
    {"ticker": "GOOGL", "name": "알파벳·구글 (GOOGL)", "sector": "AI·검색", "pat": r"\b(googl|goog|alphabet|google)\b|구글|알파벳"},
    {"ticker": "META", "name": "메타 (META)", "sector": "AI·플랫폼", "pat": r"\bmeta\b|메타 플랫폼"},
    {"ticker": "PLTR", "name": "팔란티어 (PLTR)", "sector": "AI·방산", "pat": r"\b(pltr|palantir)\b|팔란티어"},
    {"ticker": "ORCL", "name": "오라클 (ORCL)", "sector": "클라우드·AI", "pat": r"\b(orcl|oracle)\b|오라클"},
    {"ticker": "MU", "name": "마이크론 (MU)", "sector": "AI·메모리", "pat": r"\bmicron\b|마이크론"},
    {"ticker": "INTC", "name": "인텔 (INTC)", "sector": "반도체", "pat": r"\b(intc|intel)\b|인텔"},
    {"ticker": "ON", "name": "온세미컨덕터 (ON)", "sector": "전력반도체", "pat": r"on semiconductor|온세미"},
    {"ticker": "LLY", "name": "일라이 릴리 (LLY)", "sector": "비만치료제", "pat": r"\b(lly|eli lilly|lilly)\b|일라이\s*릴리"},
    {"ticker": "NVO", "name": "노보 노디스크 (NVO)", "sector": "비만치료제", "pat": r"\b(nvo|novo nordisk)\b|노보\s*노디스크"},
    {"ticker": "CEG", "name": "컨스텔레이션 에너지 (CEG)", "sector": "원전·전력", "pat": r"\b(ceg|constellation energy)\b|컨스텔레이션"},
    {"ticker": "VST", "name": "비스트라 (VST)", "sector": "전력·원전", "pat": r"\b(vst|vistra)\b|비스트라"},
    {"ticker": "GEV", "name": "GE 버노바 (GEV)", "sector": "전력인프라", "pat": r"\b(gev|ge vernova)\b|버노바"},
    {"ticker": "ETN", "name": "이튼 (ETN)", "sector": "전력인프라", "pat": r"\b(etn|eaton)\b"},
    {"ticker": "CRWD", "name": "크라우드스트라이크 (CRWD)", "sector": "사이버보안", "pat": r"\b(crwd|crowdstrike)\b|크라우드스트라이크"},
    {"ticker": "PANW", "name": "팔로알토 (PANW)", "sector": "사이버보안", "pat": r"\b(panw|palo alto)\b|팔로알토"},
    {"ticker": "LMT", "name": "록히드마틴 (LMT)", "sector": "우주·방산", "pat": r"\b(lmt|lockheed)\b|록히드"},
    {"ticker": "RTX", "name": "RTX (방산)", "sector": "우주·방산", "pat": r"\b(rtx|raytheon)\b|레이시온"},
    {"ticker": "RKLB", "name": "로켓랩 (RKLB)", "sector": "우주항공", "pat": r"\b(rklb|rocket lab)\b|로켓랩"},
    {"ticker": "COIN", "name": "코인베이스 (COIN)", "sector": "디지털 금융", "pat": r"\b(coin|coinbase)\b|코인베이스"},
    {"ticker": "JPM", "name": "JP모건 (JPM)", "sector": "금융", "pat": r"\b(jpm stock|jpmorgan stock|jpmorgan earnings|jpmorgan chase)\b"},
    {"ticker": "V", "name": "비자 (V)", "sector": "글로벌 결제", "pat": r"\bvisa\b"},
    {"ticker": "BRK-B", "name": "버크셔 해서웨이 (BRK-B)", "sector": "가치투자", "pat": r"\b(berkshire|buffett)\b|버크셔|버핏"},
    {"ticker": "005930.KS", "name": "삼성전자", "sector": "국내 반도체", "pat": r"삼성전자|\bsamsung electronics\b"},
    {"ticker": "000660.KS", "name": "SK하이닉스", "sector": "국내 반도체", "pat": r"하이닉스|\bsk hynix\b|\bhynix\b"},
    {"ticker": "005380.KS", "name": "현대차", "sector": "국내 자동차", "pat": r"현대차|현대자동차|\bhyundai motor\b"},
]


def _fetch_price_change_1m_3m(ticker: str) -> dict[str, Any]:
    ret_1m = None
    ret_3m = None
    dd_52w = None
    price = None
    tp_upside = None
    f_pe = None
    eps_up_pct = None
    try:
        tk = yf.Ticker(ticker)
        hist = tk.history(period="1y")
        if isinstance(hist, pd.DataFrame) and not hist.empty and "Close" in hist.columns:
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if not closes.empty:
                price = round(float(closes.iloc[-1]), 2)
                hi_52 = float(closes.max())
                if hi_52 > 0:
                    dd_52w = round(((price / hi_52) - 1.0) * 100.0, 1)
                if len(closes) >= 22 and float(closes.iloc[-22]) > 0:
                    ret_1m = round(((price / float(closes.iloc[-22])) - 1.0) * 100.0, 1)
                if len(closes) >= 63 and float(closes.iloc[-63]) > 0:
                    ret_3m = round(((price / float(closes.iloc[-63])) - 1.0) * 100.0, 1)
                elif len(closes) >= 25 and float(closes.iloc[0]) > 0:
                    ret_3m = round(((price / float(closes.iloc[0])) - 1.0) * 100.0, 1)
        inf = tk.info or {}
        tp = _finite(inf.get("targetMeanPrice"))
        if price and price > 0 and tp and tp > 0:
            tp_upside = round(((tp - price) / price) * 100.0, 1)
        fpe = _finite(inf.get("forwardPE"))
        if fpe is not None and 2.0 <= fpe <= 150.0:
            f_pe = round(fpe, 1)
        rev_df = getattr(tk, "eps_revisions", None)
        if isinstance(rev_df, pd.DataFrame) and not rev_df.empty:
            cu = next((c for c in rev_df.columns if "upLast30days" in str(c)), None)
            cd = next((c for c in rev_df.columns if "downLast30days" in str(c)), None)
            u_i = int(pd.to_numeric(rev_df[cu], errors="coerce").dropna().sum()) if cu else 0
            d_i = int(pd.to_numeric(rev_df[cd], errors="coerce").dropna().sum()) if cd else 0
            if (u_i + d_i) > 0:
                eps_up_pct = round((u_i / (u_i + d_i)) * 100.0, 1)
    except Exception:
        pass
    return {
        "price": price,
        "ret_1m": ret_1m,
        "ret_3m": ret_3m,
        "dd_52w": dd_52w,
        "tp_upside": tp_upside,
        "f_pe": f_pe,
        "eps_up_pct": eps_up_pct,
    }


def _recent_n_months_ranges(n_months: int = 6) -> list[tuple[str, str, str, str]]:
    """현재 KST 기준 최근 n개 달력월 (ym, 라벨, 시작일, 다음달 1일) 반환 (월초 1~9일은 진행중 표기)"""
    now = datetime.now(KST)
    y, m = now.year, now.month
    months: list[tuple[int, int]] = []
    for _ in range(n_months):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()
    out: list[tuple[str, str, str, str]] = []
    for idx_m, (yy, mm) in enumerate(months):
        ny, nm = (yy + 1, 1) if mm == 12 else (yy, mm + 1)
        is_cur_early = (idx_m == len(months) - 1) and (now.day < 10)
        lbl = f"{mm}월(진행중)" if is_cur_early else f"{mm}월"
        out.append((f"{yy:04d}-{mm:02d}", lbl, f"{yy:04d}-{mm:02d}-01", f"{ny:04d}-{nm:02d}-01"))
    return out


def _fetch_monthly_analyst_docs(ym: str, start_d: str, end_d: str) -> list[dict[str, str]]:
    """특정 1개월치 해외 애널리스트·월가 리포트 헤드라인 조회 (실제 발행월 엄격 검증)"""
    q = f"analyst outlook (AI OR semiconductor OR nuclear OR robotics OR biotech OR space OR defense OR cloud OR crypto) after:{start_d} before:{end_d}"
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-US&gl=US&ceid=US:en"
    try:
        root = ET.fromstring(_http_get_bytes(url, timeout=8))
    except Exception:
        return []
    docs: list[dict[str, str]] = []
    seen: set[str] = set()
    for it in root.findall(".//item"):
        t = html_lib.unescape((it.findtext("title") or "").strip())
        pub_s = (it.findtext("pubDate") or "").strip()
        if not t:
            continue
        if pub_s:
            try:
                dt = parsedate_to_datetime(pub_s)
                if dt.strftime("%Y-%m") != ym:
                    continue
            except Exception:
                pass
        k = t.lower()[:65]
        if k in seen:
            continue
        seen.add(k)
        docs.append({"ym": ym, "src": "analyst", "text": t.lower(), "tone": _detect_tone(t)})
    return docs


def _divergence_alert_badge(d_mom: float, d_3m: float, eps_up_pct: float | None, ret_3m: float | None) -> str:
    """언급량 변화(소문) vs 실제 EPS 상향 비중(실적) 교차 검증 경보"""
    if eps_up_pct is None:
        return "⚪ 실적 미제공"
    hype_up = (d_mom >= 2.0) or (d_3m >= 2.0)
    hype_dn = (d_mom <= -1.5) or (d_3m <= -1.5)
    if hype_up and eps_up_pct < 50.0:
        return "⚠️ 언급 과열 주의"
    if hype_up and eps_up_pct >= 60.0:
        return "💎 실적 동반 상승"
    if hype_dn and eps_up_pct >= 60.0:
        return "🔎 조용한 실적 개선"
    if eps_up_pct >= 60.0:
        return "🟢 실적 상향 양호"
    if eps_up_pct <= 40.0:
        return "🔴 실적 하향 주의"
    if ret_3m is not None and ret_3m >= 35.0 and eps_up_pct < 55.0:
        return "⚠️ 단기 급등 주의"
    return "🟡 실적 혼조"


def analyze_mentions_and_3m_trend(
    yt_items: list[dict[str, Any]],
    rep_items: list[dict[str, Any]],
    rev_df: pd.DataFrame | None = None,
    n_months: int = 6,
) -> dict[str, Any]:
    """
    최근 6개월(월별: M-5 ~ M0) 대가 유튜브 + 해외 애널리스트 리포트에서
    월별 산업군·종목 언급 비중(%), 6개월 가속도(후반3M - 전반3M), 전월 대비(%p),
    향후 6~12개월 선행 예측 점수 및 실적·과열 괴리 경보를 통합 산출
    """
    m_ranges = _recent_n_months_ranges(n_months)
    ym_keys = [x[0] for x in m_ranges]
    m_labels = [x[1] for x in m_ranges]

    docs_by_month: dict[str, list[dict[str, str]]] = {ym: [] for ym in ym_keys}

    # 1) 월별 해외 애널리스트 리포트 병렬 조회 (월당 최대 100건 x 6개월)
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_fetch_monthly_analyst_docs, ym, sd, ed) for ym, _, sd, ed in m_ranges]
        for (ym, _, _, _), f in zip(m_ranges, futs):
            try:
                docs_by_month[ym].extend(f.result())
            except Exception:
                pass

    # 2) 유튜브 영상 & 최신 리포트를 게시월(YYYY-MM) 버킷에 합산
    yt_matched = 0
    for it in (yt_items or []):
        pub_ym = str(it.get("published_kst") or "")[:7]
        if pub_ym in docs_by_month:
            docs_by_month[pub_ym].append({
                "ym": pub_ym,
                "src": "youtube",
                "text": f"{it.get('title_orig', '')} {it.get('title_ko', '')} {it.get('summary_ko', '')}".lower(),
                "tone": str(it.get("tone") or ""),
            })
            yt_matched += 1
    for it in (rep_items or []):
        pub_ym = str(it.get("published_kst") or "")[:7]
        if pub_ym in docs_by_month:
            docs_by_month[pub_ym].append({
                "ym": pub_ym,
                "src": "analyst",
                "text": f"{it.get('title_orig', '')} {it.get('title_ko', '')} {it.get('topic', '')}".lower(),
                "tone": str(it.get("tone") or ""),
            })

    def _trend_badge(d_6m: float, d_accel: float) -> str:
        if d_accel >= 3.0 or d_6m >= 4.0:
            return "🔥 6개월 급증"
        if d_accel >= 1.0 or d_6m >= 1.2:
            return "↗ 선행 상승"
        if d_accel <= -3.0 or d_6m <= -3.5:
            return "↘ 관심 둔화"
        return "→ 비중 유지"

    # 월초(진행중) 표본이 25건 미만이면 직전 완료월까지로 가속도·전월대비를 계산해 월초 왜곡 차단
    cur_m_docs = len(docs_by_month[ym_keys[-1]])
    exclude_partial_last = ("진행중" in m_labels[-1]) and (cur_m_docs < 25) and (len(ym_keys) >= 4)
    early_month_note = (
        f"※ {m_labels[-1]}은 월초 표본 부족({cur_m_docs}건)으로 왜곡을 막기 위해 `6개월 가속도`·`전월 대비`는 직전 완료월({m_labels[-2]}) 기준으로 산출했습니다."
        if exclude_partial_last
        else (f"※ {m_labels[-1]}은 현재 진행 중인 달({cur_m_docs}건)입니다." if "진행중" in m_labels[-1] else "")
    )

    def _half_accel(pcts: list[float]) -> float:
        eff = pcts[:-1] if exclude_partial_last else pcts
        half = max(len(eff) // 2, 1)
        first_avg = sum(eff[:half]) / half
        second_avg = sum(eff[-half:]) / half
        return round(second_avg - first_avg, 1)

    def _eff_mom(pcts: list[float]) -> float:
        eff = pcts[:-1] if exclude_partial_last else pcts
        return round(eff[-1] - eff[-2], 1) if len(eff) >= 2 else 0.0

    def _eff_span(pcts: list[float]) -> float:
        eff = pcts[:-1] if exclude_partial_last else pcts
        return round(eff[-1] - eff[0], 1) if len(eff) >= 2 else 0.0

    # 3) 월별 산업군 언급 비중(%) + 강세/약세 톤 집계
    ind_raw_by_m: dict[str, dict[str, int]] = {ym: {} for ym in ym_keys}
    ind_bull_tot: dict[str, int] = {}
    ind_bear_tot: dict[str, int] = {}
    for ym in ym_keys:
        for rule in _MENTION_INDUSTRY_RULES:
            nm = rule["name"]
            c = 0
            for d in docs_by_month[ym]:
                if any(kw in d["text"] for kw in rule["kws"]):
                    c += 1
                    if "강세" in d["tone"]:
                        ind_bull_tot[nm] = ind_bull_tot.get(nm, 0) + 1
                    elif "주의" in d["tone"]:
                        ind_bear_tot[nm] = ind_bear_tot.get(nm, 0) + 1
            ind_raw_by_m[ym][nm] = c

    ind_tot_by_m = {ym: (sum(ind_raw_by_m[ym].values()) or 1) for ym in ym_keys}
    ind_summary: list[dict[str, Any]] = []
    for rule in _MENTION_INDUSTRY_RULES:
        nm = rule["name"]
        pcts = [round((ind_raw_by_m[ym][nm] / ind_tot_by_m[ym]) * 100.0, 1) for ym in ym_keys]
        tot_c = sum(ind_raw_by_m[ym][nm] for ym in ym_keys)
        if tot_c > 0:
            b_c = ind_bull_tot.get(nm, 0)
            r_c = ind_bear_tot.get(nm, 0)
            net_tone_pct = round(((b_c - r_c) / max(b_c + r_c, 1)) * 100.0, 1) if (b_c + r_c) > 0 else 0.0
            ind_summary.append({
                "name": nm,
                "etf": rule["etf"],
                "pcts": pcts,
                "tot_c": tot_c,
                "cur_c": ind_raw_by_m[ym_keys[-1]][nm],
                "d_mom": _eff_mom(pcts),
                "d_6m": _eff_span(pcts),
                "d_accel": _half_accel(pcts),
                "net_tone_pct": net_tone_pct,
            })
    sort_m_idx = -2 if exclude_partial_last else -1
    ind_summary.sort(key=lambda x: (x["pcts"][sort_m_idx], x["tot_c"]), reverse=True)

    # 4) 월별 종목 언급 비중(%) 계산
    stk_raw_by_m: dict[str, dict[str, int]] = {ym: {} for ym in ym_keys}
    compiled_stks = [(sp, re.compile(sp["pat"], re.IGNORECASE)) for sp in _MENTION_STOCK_PATTERNS]
    for ym in ym_keys:
        for sp, rx in compiled_stks:
            c = sum(1 for d in docs_by_month[ym] if rx.search(d["text"]))
            stk_raw_by_m[ym][sp["ticker"]] = c

    stk_tot_by_m = {ym: (sum(stk_raw_by_m[ym].values()) or 1) for ym in ym_keys}
    stk_summary: list[dict[str, Any]] = []
    for sp, _ in compiled_stks:
        tk = sp["ticker"]
        pcts = [round((stk_raw_by_m[ym][tk] / stk_tot_by_m[ym]) * 100.0, 1) for ym in ym_keys]
        tot_c = sum(stk_raw_by_m[ym][tk] for ym in ym_keys)
        if tot_c > 0:
            stk_summary.append({
                "ticker": tk,
                "name": sp["name"],
                "sector": sp["sector"],
                "pcts": pcts,
                "tot_c": tot_c,
                "cur_c": stk_raw_by_m[ym_keys[-1]][tk],
                "d_mom": _eff_mom(pcts),
                "d_6m": _eff_span(pcts),
                "d_accel": _half_accel(pcts),
            })
    stk_summary.sort(key=lambda x: (x["pcts"][sort_m_idx], x["tot_c"]), reverse=True)
    top_stks = stk_summary[:12]

    # 5) ETF 및 언급 상위 종목 실제 주가·실적 변동률 병렬 조회
    all_tickers = list({x["etf"] for x in ind_summary} | {x["ticker"] for x in top_stks})
    perf_map: dict[str, dict[str, Any]] = {}
    if all_tickers:
        with ThreadPoolExecutor(max_workers=12) as ex:
            res_list = list(ex.map(_fetch_price_change_1m_3m, all_tickers))
            for tk_k, res_v in zip(all_tickers, res_list):
                perf_map[tk_k] = res_v

    m_cols = [f"{ml} 비중" for ml in m_labels]

    # ── 유튜브·리포트 6개월 가속도 & 톤(15점)을 rev_df 선행 예측 100점에 안전 통합 ──
    # 안전장치: 실적(EPS 상향 비중 < 50%)이 뒷받침되지 않은 언급 급증은 가산 금지·감점(고점 과열 차단!)
    media_by_etf = {x["etf"]: x for x in ind_summary}
    integrated_rev_df = rev_df.copy() if (isinstance(rev_df, pd.DataFrame) and not rev_df.empty) else pd.DataFrame()
    if not integrated_rev_df.empty and "_sc_growth" in integrated_rev_df.columns:
        new_scores = []
        new_grades = []
        new_breakdowns = []
        new_media_notes = []
        for _, rr in integrated_rev_df.iterrows():
            etf_k = str(rr.get("대표 ETF") or "")
            m_inf = media_by_etf.get(etf_k)
            eps_up_v = _finite(rr.get("상향 비중(균등)"))
            if m_inf is not None:
                d_acc = float(m_inf["d_accel"])
                tone_v = float(m_inf["net_tone_pct"])  # -100 ~ +100
                # 1) 톤 점수 (0~8점): 강세 우세일수록 높음
                sc_tone = min(max((tone_v + 100.0) / 200.0, 0.0), 1.0) * 8.0
                # 2) 6개월 가속도 점수 (0~7점): 단, 실적 하향(<50%)인데 언급만 급증하면 과열 페널티!
                if eps_up_v is not None and eps_up_v < 50.0 and d_acc > 1.0:
                    sc_acc = max(2.0 - d_acc * 0.5, 0.0)
                    m_note = f"⚠️ 언급 과열 감점 (가속 {d_acc:+.1f}%p vs EPS {eps_up_v:.0f}%)"
                else:
                    sc_acc = min(max((d_acc + 4.0) / 8.0, 0.0), 1.0) * 7.0
                    m_note = f"6M 가속 {d_acc:+.1f}%p · 톤 {tone_v:+.0f}%"
                sc_med = round(min(max(sc_tone + sc_acc, 0.0), 15.0), 1)
            else:
                sc_med = 7.5
                m_note = "언급 표본 적음(중립 7.5)"

            sg = float(rr["_sc_growth"])
            sr = float(rr["_sc_rev"])
            sv = float(rr["_sc_val"])
            srs = float(rr["_sc_rs"])
            tot_sc = round(min(max(sg + sr + sv + srs + sc_med, 0.0), 100.0), 1)
            grd = (
                "🚀 강력 선행 주도" if tot_sc >= 74.0
                else ("🟢 유망 선행" if tot_sc >= 60.0
                      else ("🟡 선별·중립" if tot_sc >= 46.0 else "🔴 둔화·경계"))
            )
            new_scores.append(tot_sc)
            new_grades.append(grd)
            new_breakdowns.append(f"성장 {sg:.0f}/25 · Rev {sr:.0f}/25 · 밸류 {sv:.0f}/20 · RS {srs:.0f}/15 · 유튜브·리포트 {sc_med:.0f}/15")
            new_media_notes.append(m_note)

        integrated_rev_df["선행 예측 점수"] = new_scores
        integrated_rev_df["향후 6~12개월 전망"] = new_grades
        integrated_rev_df["점수 분해"] = new_breakdowns
        integrated_rev_df["유튜브·리포트 신호"] = new_media_notes
        integrated_rev_df = integrated_rev_df.sort_values("선행 예측 점수", ascending=False).reset_index(drop=True)

    # 산업별 실제 EPS 상향 비중·통합 선행 예측 점수·향후 성장률 매핑
    rev_by_etf: dict[str, dict[str, Any]] = {}
    if not integrated_rev_df.empty and "대표 ETF" in integrated_rev_df.columns:
        for _, rr in integrated_rev_df.iterrows():
            rev_by_etf[str(rr["대표 ETF"])] = {
                "eps_up": _finite(rr.get("상향 비중(균등)")),
                "f_pe": _finite(rr.get("평균 Fwd PER")),
                "lead_score": _finite(rr.get("선행 예측 점수")),
                "lead_grade": str(rr.get("향후 6~12개월 전망") or "-"),
                "fwd_eps_g": _finite(rr.get("향후 EPS 성장")),
            }

    ind_rows = []
    ind_long_rows = []
    for x in ind_summary:
        pf = perf_map.get(x["etf"], {})
        r_inf = rev_by_etf.get(x["etf"], {})
        eps_up_v = r_inf.get("eps_up")
        row_d: dict[str, Any] = {"산업군": x["name"]}
        for mc, pv in zip(m_cols, x["pcts"]):
            row_d[mc] = pv
        row_d.update({
            "6개월 가속도": x["d_accel"],
            "전월 대비": x["d_mom"],
            "선행 예측": r_inf.get("lead_score"),
            "향후 6~12M 전망": r_inf.get("lead_grade") or "⚪ 미산출",
            "실적·과열 검증": _divergence_alert_badge(x["d_accel"], x["d_6m"], eps_up_v, pf.get("ret_3m")),
            "관심 추세": _trend_badge(x["d_6m"], x["d_accel"]),
            "EPS 상향 비중": eps_up_v,
            "향후 EPS 성장": r_inf.get("fwd_eps_g"),
            "평균 Fwd PER": r_inf.get("f_pe"),
            "52주 고점대비": pf.get("dd_52w"),
            "누적 언급": x["tot_c"],
            "대표 ETF": x["etf"],
        })
        ind_rows.append(row_d)
        for ml, pv in zip(m_labels, x["pcts"]):
            ind_long_rows.append({"산업군": x["name"], "월": ml, "언급 비중(%)": pv})

    stk_rows = []
    stk_long_rows = []
    for x in top_stks:
        pf = perf_map.get(x["ticker"], {})
        stk_eps_up = pf.get("eps_up_pct")
        row_s: dict[str, Any] = {"종목": x["name"], "티커": x["ticker"]}
        for mc, pv in zip(m_cols, x["pcts"]):
            row_s[mc] = pv
        row_s.update({
            "6개월 가속도": x["d_accel"],
            "전월 대비": x["d_mom"],
            "실적·과열 검증": _divergence_alert_badge(x["d_accel"], x["d_6m"], stk_eps_up, pf.get("ret_3m")),
            "관심 추세": _trend_badge(x["d_6m"], x["d_accel"]),
            "EPS 상향 비중": stk_eps_up,
            "Fwd PER": pf.get("f_pe"),
            "3개월 주가": pf.get("ret_3m"),
            "52주 고점대비": pf.get("dd_52w"),
            "목표가 여력": pf.get("tp_upside"),
            "누적 언급": x["tot_c"],
            "산업": x["sector"],
        })
        stk_rows.append(row_s)
        for ml, pv in zip(m_labels, x["pcts"]):
            stk_long_rows.append({"종목": x["name"], "월": ml, "언급 비중(%)": pv})

    month_doc_counts = {ml: len(docs_by_month[ym]) for ym, ml in zip(ym_keys, m_labels)}
    return {
        "updated_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "month_labels": m_labels,
        "month_cols": m_cols,
        "month_doc_counts": month_doc_counts,
        "early_month_note": early_month_note,
        "total_docs": sum(month_doc_counts.values()),
        "yt_docs": yt_matched,
        "industry_df": pd.DataFrame(ind_rows),
        "industry_long_df": pd.DataFrame(ind_long_rows),
        "stock_df": pd.DataFrame(stk_rows),
        "stock_long_df": pd.DataFrame(stk_long_rows),
        "integrated_rev_df": integrated_rev_df,
    }
