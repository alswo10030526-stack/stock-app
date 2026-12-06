from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import math
import re

import pandas as pd
import yfinance as yf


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
# 2. 검증된 주요 기업 시장점유율 DB & 독점력·지속성·재산보호 핵심지표 평가 엔진
# ─────────────────────────────────────────────────────────────────────────────
# (segment, share_pct, rank, rival_name, rival_share_pct, structure, competition_intensity, key_rivals, moat_sources, note)
CURATED_MARKET_SHARES: dict[str, dict] = {
    "NVDA": {
        "segment": "글로벌 데이터센터 AI 가속기(GPU)",
        "share_pct": 85.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "AMD",
        "rival_share_pct": 10.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (CUDA 생태계 압도적 1강)",
        "key_rivals": "AMD · 빅테크 자체 AI 칩(TPU·ASIC)",
        "moat_sources": "CUDA 소프트웨어 전환비용 · 풀스택 AI 생태계",
        "note": "업계 시장조사(Omdia·IDC 등) 기준 데이터센터 AI GPU 출하·매출 추정치",
    },
    "AMD": {
        "segment": "글로벌 데이터센터 AI GPU / 서버 CPU",
        "share_pct": 10.0,
        "rank": "AI GPU 2위 (서버 CPU 약 33%)",
        "rival_name": "엔비디아 (NVIDIA)",
        "rival_share_pct": 85.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟠 높음 (1위 엔비디아 추격 · 인텔과 CPU 경쟁)",
        "key_rivals": "엔비디아 (AI GPU) · 인텔 (x86 CPU)",
        "moat_sources": "칩렛(Chiplet) 설계 기술 · x86 서버 점유율 확대",
        "note": "AI GPU 기준 2위, x86 서버 CPU 기준 인텔 대비 점유율 빠르게 확대 중",
    },
    "TSM": {
        "segment": "글로벌 반도체 파운드리 (위탁생산)",
        "share_pct": 64.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "삼성전자 파운드리",
        "rival_share_pct": 11.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (선단공정 3~5nm 90%+ 사실상 독점)",
        "key_rivals": "삼성전자 파운드리 · 인텔 파운드리",
        "moat_sources": "압도적 수율·초미세공정 노하우 · 빅테크 고객 신뢰",
        "note": "TrendForce 기준 글로벌 파운드리 매출 점유율 (선단 공정 3~5nm 기준 90% 이상)",
    },
    "ASML": {
        "segment": "글로벌 EUV(극자외선) 노광장비",
        "share_pct": 100.0,
        "rank": "글로벌 완전 독점 (1위)",
        "rival_name": "캐논·니콘 (DUV 부문)",
        "rival_share_pct": 0.0,
        "structure": "단독 독점",
        "competition_intensity": "🟢 극히 낮음 (대체 불가 단독 독점)",
        "key_rivals": "경쟁사 부재 (DUV 구형 공정만 니콘·캐논)",
        "moat_sources": "EUV 원천특허 독점 · 자이스(광학) 등 독점 공급망",
        "note": "첨단 반도체 필수 장비인 EUV 노광장비 전세계 유일 공급사",
    },
    "000660.KS": {
        "segment": "글로벌 HBM(고대역폭메모리) / 전체 DRAM",
        "share_pct": 53.0,
        "rank": "HBM 글로벌 1위 (전체 DRAM 약 35%)",
        "rival_name": "삼성전자",
        "rival_share_pct": 38.0,
        "structure": "3강 과점",
        "competition_intensity": "🟠 높음 (삼성전자·마이크론과 3강 과점 · 경기 변동 큼)",
        "key_rivals": "삼성전자 · 마이크론(MU) (메모리 3강 과점)",
        "moat_sources": "MR-MUF HBM 패키징 수율 우위 · 대규모 설비투자 장벽",
        "note": "TrendForce 기준 HBM 시장점유율 1위 (전체 DRAM은 삼성전자·마이크론과 3강 과점, 2023년 업황 적자 등 사이클 존재)",
    },
    "005930.KS": {
        "segment": "글로벌 메모리 반도체 (DRAM · NAND)",
        "share_pct": 41.0,
        "rank": "DRAM·NAND 합산 글로벌 1위",
        "rival_name": "SK하이닉스",
        "rival_share_pct": 35.0,
        "structure": "3강 과점",
        "competition_intensity": "🟠 높음 (메모리 3강 경쟁 · 스마트폰·파운드리 치열)",
        "key_rivals": "SK하이닉스·마이크론(메모리) / TSMC(파운드리) / 애플(폰)",
        "moat_sources": "규모의 경제 · 메모리 종합 생산능력(Capa)",
        "note": "TrendForce 기준 전체 DRAM 약 41%, NAND 약 34% (파운드리는 TSMC 대비 추격, 전사 마진 변동 큼)",
    },
    "MU": {
        "segment": "글로벌 DRAM 메모리 반도체",
        "share_pct": 22.0,
        "rank": "글로벌 3위 (3강 과점)",
        "rival_name": "삼성전자",
        "rival_share_pct": 41.0,
        "structure": "3강 과점",
        "competition_intensity": "🟠 높음 (삼성·하이닉스와 3강 치열 경쟁)",
        "key_rivals": "삼성전자 · SK하이닉스 (글로벌 3강 과점)",
        "moat_sources": "미국 유일 첨단 메모리 생산거점 · 대규모 설비 진입장벽",
        "note": "TrendForce 기준 DRAM 글로벌 3위 (HBM 점유율 확대 추세)",
    },
    "AVGO": {
        "segment": "글로벌 커스텀 AI 칩(ASIC) · 고속 네트워킹 칩",
        "share_pct": 65.0,
        "rank": "글로벌 커스텀 AI ASIC 1위",
        "rival_name": "마벨 (Marvell)",
        "rival_share_pct": 15.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (초고속 네트워킹·커스텀 ASIC 1강)",
        "key_rivals": "마벨 테크놀로지 (MRVL) · 엔비디아",
        "moat_sources": "고속 SerDes 핵심 IP · VMware 구독 전환비용",
        "note": "구글 TPU·메타 등 빅테크 맞춤형 AI ASIC 시장 추정 점유율",
    },
    "AAPL": {
        "segment": "글로벌 프리미엄 스마트폰 ($600 이상)",
        "share_pct": 68.0,
        "rank": "프리미엄 1위 (전체 스마트폰 약 20%)",
        "rival_name": "삼성전자",
        "rival_share_pct": 18.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (iOS 폐쇄형 생태계 충성도 극대화)",
        "key_rivals": "삼성전자 · 화웨이/샤오미(중국)",
        "moat_sources": "iOS 연동 락인(Lock-in) · 글로벌 브랜드 파워",
        "note": "Counterpoint 기준 글로벌 프리미엄 스마트폰 매출 점유율",
    },
    "MSFT": {
        "segment": "글로벌 PC OS(윈도우) / 클라우드(Azure)",
        "share_pct": 72.0,
        "rank": "PC OS 1위 · 클라우드 2위 (약 24%)",
        "rival_name": "아마존 AWS (클라우드 31%)",
        "rival_share_pct": 31.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (OS 독점 + 클라우드 AWS·구글과 과점)",
        "key_rivals": "아마존 AWS · 구글 클라우드",
        "moat_sources": "윈도우·오피스365 기업 표준 · 막대한 전환비용",
        "note": "데스크톱 OS·기업용 오피스 압도적 1위, 글로벌 퍼블릭 클라우드 2위",
    },
    "GOOGL": {
        "segment": "글로벌 검색엔진 시장",
        "share_pct": 90.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "마이크로소프트 Bing",
        "rival_share_pct": 4.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟡 낮음~보통 (검색 압도적 1위 · 생성형 AI 도전자 존재)",
        "key_rivals": "OpenAI(검색 대체) · 메타(광고) · AWS(클라우드)",
        "moat_sources": "검색·유튜브 네트워크 효과 · 방대한 데이터 해자",
        "note": "StatCounter 기준 글로벌 검색엔진 점유율 (클라우드 GCP 3위 약 12%)",
    },
    "AMZN": {
        "segment": "글로벌 퍼블릭 클라우드 (AWS)",
        "share_pct": 31.0,
        "rank": "클라우드 글로벌 1위 (미국 이커머스 ~38%)",
        "rival_name": "마이크로소프트 Azure",
        "rival_share_pct": 24.0,
        "structure": "3강 과점",
        "competition_intensity": "🟡 보통 (클라우드 3강 · 리테일 월마트/테무 경쟁)",
        "key_rivals": "마이크로소프트 Azure · 구글 GCP / 월마트",
        "moat_sources": "AWS 클라우드 전환비용 · 미국 물류 풀필먼트 네트워크",
        "note": "Synergy Research 기준 글로벌 클라우드 인프라(IaaS) 1위",
    },
    "META": {
        "segment": "글로벌 소셜미디어(SNS) 디지털 광고",
        "share_pct": 60.0,
        "rank": "글로벌 SNS 광고 1위",
        "rival_name": "틱톡 (ByteDance)",
        "rival_share_pct": 15.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟡 보통 (유튜브·틱톡과 이용자 시간 경쟁)",
        "key_rivals": "틱톡(ByteDance) · 유튜브(구글)",
        "moat_sources": "30억+ 일간 사용자 네트워크 효과 · AI 광고 타겟팅",
        "note": "페이스북·인스타그램·왓츠앱 합산 글로벌 소셜 광고 시장 추정치",
    },
    "TSLA": {
        "segment": "글로벌 순수 전기차(BEV)",
        "share_pct": 18.0,
        "rank": "글로벌 BEV 1~2위 (미국 EV 약 50%)",
        "rival_name": "BYD",
        "rival_share_pct": 18.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🔴 매우 높음 (BYD 및 글로벌 완성차와 가격 경쟁)",
        "key_rivals": "BYD · 현대차그룹 · 전통 완성차",
        "moat_sources": "FSD 자율주행 데이터 · 슈퍼차저/원가 혁신",
        "note": "글로벌 순수 전기차(BEV) 판매량 기준 BYD와 글로벌 선두 경쟁",
    },
    "MO": {
        "segment": "미국 내 일반 담배 시장 (말보로 등)",
        "share_pct": 46.0,
        "rank": "미국 1위 (글로벌 담배 매출은 피어 대비 약 20%)",
        "rival_name": "BTI (레이놀즈 아메리칸)",
        "rival_share_pct": 31.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (규제로 신규 진입 불가 · 단 연초 흡연율 감소)",
        "key_rivals": "BTI (레이놀즈) · 불법 일회용 전자담배",
        "moat_sources": "말보로 가격결정력 · 담배산업 규제 진입장벽",
        "note": "알트리아(MO)는 미국 내수 중심(말보로 점유율 ~42%). 연초 판매량 감소로 외형 성장 둔화 과제",
    },
    "PM": {
        "segment": "글로벌 비미국 담배 · 가열식 전자담배(IQOS)",
        "share_pct": 70.0,
        "rank": "글로벌 가열식 전자담배(HTP) 압도적 1위",
        "rival_name": "BTI (글로)",
        "rival_share_pct": 17.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (IQOS·ZYN 차세대 니코틴 선도)",
        "key_rivals": "BTI (글로·뷰즈) · JT (일본담배)",
        "moat_sources": "IQOS 디바이스 전환비용 · 말보로 글로벌 브랜드",
        "note": "글로벌 가열식 전자담배(IQOS) 점유율 약 70%, 글로벌 상장 담배사 매출 1위",
    },
    "BTI": {
        "segment": "글로벌 상장 담배·차세대 니코틴(Vuse)",
        "share_pct": 24.0,
        "rank": "글로벌 상장 담배 2위권 (액상형 1위)",
        "rival_name": "필립모리스 (PM)",
        "rival_share_pct": 38.0,
        "structure": "3강 과점",
        "competition_intensity": "🟡 보통 (PM·MO와 과점 · 불법 전자담배 경쟁)",
        "key_rivals": "필립모리스 (PM) · 알트리아 (MO)",
        "moat_sources": "글로벌 담배 브랜드 포트폴리오 · 액상형 Vuse 1위",
        "note": "글로벌 상장 4대 담배사(PM·BTI·MO·JT) 중 매출 기준 2위권",
    },
    "005380.KS": {
        "segment": "글로벌 완성차 판매량 (현대·기아 그룹 합산)",
        "share_pct": 8.5,
        "rank": "글로벌 완성차 그룹 3위 (현대차 단독 약 4.8%)",
        "rival_name": "도요타 그룹",
        "rival_share_pct": 12.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🔴 매우 높음 (도요타·폭스바겐·중국 EV와 다자 경쟁)",
        "key_rivals": "도요타 · 폭스바겐 · BYD · GM",
        "moat_sources": "하이브리드/EV 혼류 유연생산 · 대규모 글로벌 제조망",
        "note": "글로벌 신차 판매 기준 도요타(1위)·폭스바겐(2위)에 이은 글로벌 3위권",
    },
    "000270.KS": {
        "segment": "글로벌 완성차 판매량 (기아 단독)",
        "share_pct": 3.7,
        "rank": "단독 글로벌 7~8위 (그룹 합산 3위)",
        "rival_name": "도요타 (단독)",
        "rival_share_pct": 11.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🔴 매우 높음 (글로벌 완성차 다자 치열 경쟁)",
        "key_rivals": "도요타 · 폭스바겐 · 포드 · BYD",
        "moat_sources": "RV·SUV 고수익 믹스 · 현대차그룹 플랫폼 공유",
        "note": "글로벌 신차 판매 및 수익성(영업이익률) 상위권 완성차 제조사",
    },
    "7203.T": {
        "segment": "글로벌 완성차 판매량",
        "share_pct": 12.0,
        "rank": "글로벌 1위 (하이브리드 약 60%)",
        "rival_name": "폭스바겐 그룹",
        "rival_share_pct": 10.5,
        "structure": "다자 경쟁",
        "competition_intensity": "🟠 높음 (글로벌 완성차 1위이나 다자 경쟁 산업)",
        "key_rivals": "폭스바겐 · 현대차그룹 · BYD",
        "moat_sources": "글로벌 하이브리드(HEV) 특허·원가우위 · 판매량 1위",
        "note": "글로벌 완성차 판매량 및 하이브리드(HEV) 시장 압도적 1위",
    },
    "373220.KS": {
        "segment": "글로벌 전기차 배터리 (중국 제외 시장)",
        "share_pct": 26.0,
        "rank": "비중국 1~2위 (글로벌 전체 약 12%)",
        "rival_name": "CATL",
        "rival_share_pct": 37.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🔴 매우 높음 (CATL 저가 공세 · 막대한 CAPEX 부담)",
        "key_rivals": "CATL · BYD · 파나소닉 · 삼성SDI",
        "moat_sources": "북미·유럽 현지 공장 네트워크 · 하이니켈 배터리 양산",
        "note": "SNE리서치 기준 글로벌 전체 3위, 중국 제외 시장 1~2위권",
    },
    "KO": {
        "segment": "글로벌 탄산음료(RTD) 시장",
        "share_pct": 43.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "펩시코 (PepsiCo)",
        "rival_share_pct": 20.0,
        "structure": "양강 과점",
        "competition_intensity": "🟢 낮음 (글로벌 원액·보틀링 유통망 과점)",
        "key_rivals": "펩시코 (PEP) · 큐리그 닥터페퍼 (KDP)",
        "moat_sources": "130년 브랜드 해자 · 글로벌 보틀링 프랜차이즈 모델",
        "note": "글로벌 탄산·비알코올 음료 브랜드 기준 압도적 1위",
    },
    "PEP": {
        "segment": "글로벌 스낵(프리토레이) · 음료",
        "share_pct": 20.0,
        "rank": "글로벌 스낵 1위 · 탄산음료 2위",
        "rival_name": "코카콜라 (음료 43%)",
        "rival_share_pct": 43.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (코카콜라와 음료 양강 · 스낵은 1위)",
        "key_rivals": "코카콜라 (KO) · 몬델리즈 (MDLZ)",
        "moat_sources": "프리토레이 글로벌 스낵 독점 유통망",
        "note": "음료 2위이나 스낵(프리토레이) 매출이 커 전체 매출 규모는 코카콜라 상회",
    },
    "V": {
        "segment": "글로벌 카드 결제 네트워크 (중국 제외)",
        "share_pct": 61.0,
        "rank": "글로벌 압도적 1위",
        "rival_name": "마스터카드 (Mastercard)",
        "rival_share_pct": 26.0,
        "structure": "양강 과점",
        "competition_intensity": "🟢 낮음 (마스터카드와 85%+ 양강 결제망 과점)",
        "key_rivals": "마스터카드 (MA) · 아메리칸익스프레스 (AXP)",
        "moat_sources": "양면 네트워크 효과 (가맹점·카드사 락인)",
        "note": "중국 유니온페이 제외 글로벌 카드 결제 처리액 기준 1위",
    },
    "MA": {
        "segment": "글로벌 카드 결제 네트워크 (중국 제외)",
        "share_pct": 26.0,
        "rank": "글로벌 2위 (비자와 양강 과점)",
        "rival_name": "비자 (Visa)",
        "rival_share_pct": 61.0,
        "structure": "양강 과점",
        "competition_intensity": "🟢 낮음 (비자와 글로벌 결제망 양강 과점)",
        "key_rivals": "비자 (V) · 아메리칸익스프레스 (AXP)",
        "moat_sources": "글로벌 카드 결제 양면 네트워크 효과",
        "note": "비자와 글로벌 카드 결제 네트워크 85%+ 양강 과점",
    },
    "NFLX": {
        "segment": "글로벌 유료 OTT 스트리밍 (SVOD)",
        "share_pct": 25.0,
        "rank": "글로벌 유료 OTT 1위",
        "rival_name": "디즈니+ (Disney+)",
        "rival_share_pct": 14.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통~높음 (디즈니·유튜브·아마존 프라임 경쟁)",
        "key_rivals": "디즈니+ · 유튜브 · 아마존 프라임",
        "moat_sources": "글로벌 구독자 1위 스케일 · 콘텐츠 투자 회수 선순환",
        "note": "글로벌 유료 스트리밍 매출·가입자 기준 1위",
    },
    "LLY": {
        "segment": "글로벌 GLP-1 비만·당뇨 치료제",
        "share_pct": 45.0,
        "rank": "글로벌 양강 (노보노디스크와 과점)",
        "rival_name": "노보노디스크 (NVO)",
        "rival_share_pct": 52.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (특허 보호 하에 노보노디스크와 글로벌 양강)",
        "key_rivals": "노보노디스크 (NVO) · 화이자/암젠(개발중)",
        "moat_sources": "신약 물질특허 독점 · 마운자로/젭바운드 생산능력",
        "note": "마운자로·젭바운드 기반 글로벌 비만치료제 점유율 빠르게 확대 중",
    },
    "329180.KS": {
        "segment": "글로벌 대형 상선·LNG선 조선 수주",
        "share_pct": 14.0,
        "rank": "글로벌 단일 조선소 1위",
        "rival_name": "중국 CSSC (그룹)",
        "rival_share_pct": 22.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟠 높음 (중국 조선사 및 국내 한화오션·삼성중공업 경쟁)",
        "key_rivals": "중국 CSSC · 한화오션 · 삼성중공업",
        "moat_sources": "고부가 LNG선·메탄올선 건조 기술 · 대형 도크 진입장벽",
        "note": "친환경 고부가 선박(LNG·메탄올선) 기준 글로벌 최상위권",
    },
    "207940.KS": {
        "segment": "글로벌 바이오의약품 CDMO (위탁생산)",
        "share_pct": 12.0,
        "rank": "글로벌 생산능력(Capa) 1위 · 매출 3~4위",
        "rival_name": "론자 (Lonza)",
        "rival_share_pct": 21.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통~높음 (론자·우시바이오 등과 수주 경쟁)",
        "key_rivals": "스위스 론자(Lonza) · 우시바이오 · 후지필름",
        "moat_sources": "세계 최대 항체 생산규모 · FDA 무결점 품질 트랙레코드",
        "note": "항체의약품 생산 캐파 기준 세계 최대 규모",
    },
    "035420.KS": {
        "segment": "국내 검색포털 · 커머스 (한국 내수 중심)",
        "share_pct": 58.0,
        "rank": "한국 검색 1위 (글로벌 기준은 소규모)",
        "rival_name": "구글 (국내 약 34%)",
        "rival_share_pct": 34.0,
        "structure": "양강 과점",
        "competition_intensity": "🟠 높음 (국내 검색 구글 추격 · 커머스 쿠팡과 경쟁)",
        "key_rivals": "구글/유튜브(검색·광고) · 쿠팡(이커머스)",
        "moat_sources": "한국어 검색·지도·블로그 로컬 플랫폼 네트워크",
        "note": "국내 검색·쇼핑 플랫폼 1위 (글로벌 매출 기준으로는 구글·메타 대비 소규모)",
    },
    "009150.KS": {
        "segment": "글로벌 MLCC (적층세라믹커패시터)",
        "share_pct": 24.0,
        "rank": "글로벌 2위 (무라타와 양강 · 전장/AI용 확대)",
        "rival_name": "무라타제작소 (Murata)",
        "rival_share_pct": 35.0,
        "structure": "3강 과점",
        "competition_intensity": "🟠 높음 (일본 무라타·TDK·다이요유덴과 치열한 과점)",
        "key_rivals": "일본 무라타(35%) · TDK · 다이요유덴 · 야게오",
        "moat_sources": "초소형·고용량 전장용 MLCC 공정 기술 · FC-BGA 기판",
        "note": "시장조사(TrendForce·증권사 리포트 등) 기준 글로벌 MLCC 매출 점유율 추정치 (IT 수요 업황 민감도 존재)",
    },
    "011070.KS": {
        "segment": "글로벌 스마트폰 고사양 카메라모듈",
        "share_pct": 32.0,
        "rank": "글로벌 1위권 (북미 핵심 고객사 주력 공급)",
        "rival_name": "서니옵티컬 (Sunny Optical)",
        "rival_share_pct": 14.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟠 높음 (애플 단일 고객 의존 · 중국 업체 원가 추격)",
        "key_rivals": "서니옵티컬 · 폭스콘(Sharp) · 코웰전자",
        "moat_sources": "액추에이터/OIS 수직계열화 · 북미 고객사 선행 개발",
        "note": "업계 시장조사 기준 글로벌 하이엔드 스마트폰 카메라모듈 공급 점유율 추정치",
    },
    "042700.KS": {
        "segment": "글로벌 HBM용 TC본더 (열압착 본딩 장비)",
        "share_pct": 65.0,
        "rank": "글로벌 1위 (HBM 적층 핵심 장비)",
        "rival_name": "ASMPT · 베시 (Besi)",
        "rival_share_pct": 20.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟡 보통 (HBM TC본더 1강이나 고객 설비투자 사이클 민감)",
        "key_rivals": "ASMPT · 네덜란드 Besi · 한화세미텍",
        "moat_sources": "듀얼 TC본더 정밀도·납기 속도 · 메모리 고객사 레퍼런스",
        "note": "HBM3E·HBM4용 듀얼 TC본더 글로벌 시장 점유율 추정치",
    },
    "003160.KS": {
        "segment": "국내 메모리 반도체 번인(Burn-in) 검사장비",
        "share_pct": 45.0,
        "rank": "국내 선도권 (DDR5·HBM용 번인테스터)",
        "rival_name": "국내외 번인테스터 경쟁군",
        "rival_share_pct": 30.0,
        "structure": "3강 과점",
        "competition_intensity": "🟠 높음 (메모리 고객사 CAPEX 주기 및 경쟁사 다수)",
        "key_rivals": "유니테스트 · 엑시콘 · 일본 어드반테스트(고가 장비)",
        "moat_sources": "국내 주요 메모리 제조사향 번인테스터 검증 레퍼런스",
        "note": "국내 메모리 제조사향 번인(고온신뢰성) 검사장비 내 추정 입지 (글로벌 전체 반도체 장비 기준으로는 틈새 전문기업)",
    },
    "058470.KQ": {
        "segment": "글로벌 반도체 R&D · 양산용 테스트 소켓 (리노핀)",
        "share_pct": 70.0,
        "rank": "글로벌 R&D 소켓 선도 (초고마진 독과점)",
        "rival_name": "ISC · 요코오 등",
        "rival_share_pct": 15.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (미세 피치 R&D 포고핀 독과점 · 40%대 초고마진)",
        "key_rivals": "ISC(실리콘러버 소켓) · 일본 요코오 · 에노플라스",
        "moat_sources": "초미세 프로브 핀 가공기술 · 다품종 소량 R&D 소켓 록인",
        "note": "미세 피치 프로브 핀·R&D용 테스트 소켓 글로벌 시장 선도 지위 추정치",
    },
    "012450.KS": {
        "segment": "글로벌 자주포 수출 시장 (K9)",
        "share_pct": 50.0,
        "rank": "글로벌 자주포 수출 1위",
        "rival_name": "독일 KNDS (PzH2000)",
        "rival_share_pct": 20.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음~보통 (납기·가성비 압도적 우위 · 각국 정부 조달장벽)",
        "key_rivals": "독일 KNDS · 프랑스 넥스터(카에사르) · 영국 BAE",
        "moat_sources": "대량 양산 납기 속도 · 검증된 NATO 표준 호환성",
        "note": "방산 수출 계약(폴란드·호주·이집트·인도 등) 기준 글로벌 자주포 수출 시장 점유율 추정치",
    },
    "105560.KS": {
        "segment": "국내 4대 금융지주 합산 순이익 비중",
        "share_pct": 31.0,
        "rank": "국내 금융지주 1위 (리딩뱅크)",
        "rival_name": "신한지주",
        "rival_share_pct": 27.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통 (은행업 인허가 과점이나 4대 지주 간 금리·수수료 경쟁)",
        "key_rivals": "신한지주 · 하나금융지주 · 우리금융지주",
        "moat_sources": "은행업 정부 인허가 진입장벽 · 국내 최대 리테일 수신 기반",
        "note": "국내 4대 시중 금융지주(KB·신한·하나·우리) 합산 순이익 기준 비중 추정치",
    },
    "055550.KS": {
        "segment": "국내 4대 금융지주 합산 순이익 비중",
        "share_pct": 27.0,
        "rank": "국내 금융지주 2위권 (KB와 양강)",
        "rival_name": "KB금융",
        "rival_share_pct": 31.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통 (은행 인허가 과점 · 4대 지주 간 리딩뱅크 경쟁)",
        "key_rivals": "KB금융 · 하나금융지주 · 우리금융지주",
        "moat_sources": "은행업 인허가 진입장벽 · 균형 잡힌 비은행(카드·증권) 포트폴리오",
        "note": "국내 4대 시중 금융지주 합산 순이익 기준 비중 추정치",
    },
    "006400.KS": {
        "segment": "글로벌 전기차 배터리 (중국 제외 시장)",
        "share_pct": 11.0,
        "rank": "비중국 4~5위권 (프리미엄 각형·원통형)",
        "rival_name": "LG에너지솔루션",
        "rival_share_pct": 26.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🔴 매우 높음 (중국 CATL/BYD 가격 공세 · 고CAPEX 부담)",
        "key_rivals": "CATL · LG에너지솔루션 · 파나소닉 · SK온",
        "moat_sources": "프리미엄 각형/전고체 R&D 역량 · 유럽·북미 고객사",
        "note": "SNE리서치 기준 중국 제외 글로벌 EV 배터리 사용량 추정치",
    },
    "003230.KS": {
        "segment": "한국 라면 해외 수출액 (불닭 브랜드)",
        "share_pct": 50.0,
        "rank": "한국 라면 수출 1위",
        "rival_name": "농심",
        "rival_share_pct": 30.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (글로벌 매운맛 독점 브랜드 · 농심 등과 수출 경쟁)",
        "key_rivals": "농심(신라면) · 오뚜기 · 일본 닛신",
        "moat_sources": "불닭볶음면 대체 불가 팬덤 브랜드 · 밀양 신공장 원가효율",
        "note": "국내 라면 업계 해외 수출액 기준 비중 추정치",
    },
    "066570.KS": {
        "segment": "글로벌 OLED TV 시장",
        "share_pct": 52.0,
        "rank": "글로벌 OLED TV 1위 (생활가전 1~2위)",
        "rival_name": "삼성전자 (OLED TV)",
        "rival_share_pct": 23.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟠 높음 (가전·TV 전반 삼성·중국 TCL/하이센스 저가 추격)",
        "key_rivals": "삼성전자 · 중국 TCL/하이센스 · 월풀(가전)",
        "moat_sources": "프리미엄 가전 브랜드 · 구독형 가전(케어솔루션) 락인",
        "note": "Omdia 기준 글로벌 OLED TV 출하량 점유율 추정치",
    },
    "035720.KS": {
        "segment": "국내 모바일 메신저 (카카오톡)",
        "share_pct": 87.0,
        "rank": "한국 내수 압도적 1위",
        "rival_name": "네이버 라인 · 인스타그램 DM",
        "rival_share_pct": 10.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟡 낮음~보통 (국내 메신저 독점 · 단 Z세대 인스타DM 분산)",
        "key_rivals": "인스타그램 DM(메타) · 네이버(커머스/콘텐츠)",
        "moat_sources": "전 국민 메신저 네트워크 효과 · 선물하기/페이 연동",
        "note": "국내 모바일 메신저 실사용 시간·점유율 기준 추정치",
    },
    "259960.KS": {
        "segment": "글로벌 배틀로얄 슈팅 게임 (PUBG)",
        "share_pct": 28.0,
        "rank": "글로벌 PC·모바일 배틀로얄 최상위권",
        "rival_name": "에픽게임즈 (포트나이트)",
        "rival_share_pct": 32.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통 (글로벌 게임 신작 경쟁 치열 · PUBG 장수 IP 방어)",
        "key_rivals": "에픽게임즈(포트나이트) · EA(에이펙스) · 텐센트",
        "moat_sources": "글로벌 장수 메가 IP(PUBG) · 라이브서비스 높은 영업레버리지",
        "note": "배틀로얄 장르 글로벌 PC·모바일 매출 상위 IP 기준 참고치",
    },
    "017670.KS": {
        "segment": "국내 이동통신 무선 가입자 (MNO)",
        "share_pct": 41.0,
        "rank": "국내 통신 1위",
        "rival_name": "KT",
        "rival_share_pct": 24.0,
        "structure": "3강 과점",
        "competition_intensity": "🟡 보통 (국내 통신 3사 규제 과점 · 내수 성장 제한)",
        "key_rivals": "KT · LG유플러스 · 알뜰폰(MVNO)",
        "moat_sources": "정부 주파수·통신망 과점 인허가 · 막대한 기지국 투자장벽",
        "note": "과학기술정보통신부 무선통신 가입자(MNO) 통계 기준 추정치",
    },
    "030200.KS": {
        "segment": "국내 유선 초고속인터넷 가입자",
        "share_pct": 41.0,
        "rank": "국내 초고속인터넷 1위 · 무선 2~3위",
        "rival_name": "SK브로드밴드",
        "rival_share_pct": 30.0,
        "structure": "3강 과점",
        "competition_intensity": "🟡 보통 (국내 유무선 통신 3사 과점 · 규제 환경)",
        "key_rivals": "SK텔레콤/SKB · LG유플러스",
        "moat_sources": "전국 광케이블 관로 인프라 · IDC/클라우드 B2B 기반",
        "note": "과학기술정보통신부 유선 초고속인터넷 가입자 통계 기준 추정치",
    },
    "INTC": {
        "segment": "글로벌 x86 PC · 서버 CPU",
        "share_pct": 66.0,
        "rank": "x86 전체 1위 (AMD와 점유율 경쟁)",
        "rival_name": "AMD",
        "rival_share_pct": 33.0,
        "structure": "양강 과점",
        "competition_intensity": "🔴 매우 높음 (AMD·ARM에 점유율 잠식 · 파운드리 적자 부담)",
        "key_rivals": "AMD · ARM/애플/퀄컴 · TSMC(파운드리)",
        "moat_sources": "x86 명령어 특허 · 레거시 PC 제조사 공급망",
        "note": "Mercury Research 기준 x86 CPU 출하량 점유율 추정치 (파운드리 경쟁력 회복 과제)",
    },
    "QCOM": {
        "segment": "글로벌 프리미엄 안드로이드 AP(칩셋) · 모뎀",
        "share_pct": 62.0,
        "rank": "프리미엄 안드로이드 AP 1위",
        "rival_name": "미디어텍 (MediaTek)",
        "rival_share_pct": 25.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (미디어텍 추격 및 애플 자체 모뎀 리스크 존재)",
        "key_rivals": "미디어텍(대만) · 애플/삼성 자체 AP",
        "moat_sources": "5G/통신 표준필수특허 로열티 · 스냅드래곤 성능 우위",
        "note": "프리미엄 스마트폰 SoC 매출 및 아이폰 모뎀 공급 기준 추정치",
    },
    "ORCL": {
        "segment": "글로벌 엔터프라이즈 관계형 데이터베이스(DBMS)",
        "share_pct": 42.0,
        "rank": "기업용 DB 1위 (OCI AI 클라우드 확장)",
        "rival_name": "마이크로소프트 (SQL Server)",
        "rival_share_pct": 24.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (핵심 DB 전환비용 극대 · 클라우드는 빅3와 경쟁)",
        "key_rivals": "마이크로소프트 · AWS · 구글 클라우드",
        "moat_sources": "금융/대기업 기간계 DB 극단적 전환비용",
        "note": "엔터프라이즈 DB 소프트웨어 및 AI 데이터센터 클라우드 시장 추정치",
    },
    "COST": {
        "segment": "미국 창고형 회원제 할인점",
        "share_pct": 61.0,
        "rank": "미국 창고형 마트 1위 (멤버십 갱신율 90%+)",
        "rival_name": "샘스클럽 (월마트)",
        "rival_share_pct": 27.0,
        "structure": "압도적 1강",
        "competition_intensity": "🟢 낮음 (유료 멤버십 93% 갱신 · 저마진 규모 경쟁력)",
        "key_rivals": "샘스클럽(월마트) · 아마존 · BJ's",
        "moat_sources": "규모의 경제(SKU 압축 대량매입) · 커클랜드 PB · 멤버십 충성도",
        "note": "미국 창고형 멤버십 리테일 매출 기준 추정치",
    },
    "NVO": {
        "segment": "글로벌 GLP-1 비만·당뇨 치료제",
        "share_pct": 52.0,
        "rank": "글로벌 1위 (일라이 릴리와 양강 과점)",
        "rival_name": "일라이 릴리 (LLY)",
        "rival_share_pct": 45.0,
        "structure": "양강 과점",
        "competition_intensity": "🟡 보통 (일라이 릴리와 글로벌 비만치료제 양강 경쟁)",
        "key_rivals": "일라이 릴리 (LLY) · 아스트라제네카/로슈(후발)",
        "moat_sources": "GLP-1 특허 및 글로벌 바이오 원료 생산규모",
        "note": "위고비·오젬픽 기반 글로벌 GLP-1 치료제 매출 추정치",
    },
    "JPM": {
        "segment": "미국 상업은행 · 투자은행(IB) 수수료",
        "share_pct": 14.0,
        "rank": "미국 총자산·IB 수수료 압도적 1위",
        "rival_name": "뱅크오브아메리카 (BAC)",
        "rival_share_pct": 10.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통 (미국 대형은행 과점 · 규제 및 금리 사이클 영향)",
        "key_rivals": "뱅크오브아메리카(BAC) · 씨티 · 골드만삭스",
        "moat_sources": "글로벌 최대 요새형 대차대조표 · 저원가 예금 규모",
        "note": "미국 상업은행 예금·자산 및 글로벌 투자은행 수수료 기준 1위",
    },
    "O": {
        "segment": "미국 상장 넷리스(Net-Lease) 리테일 리츠",
        "share_pct": 28.0,
        "rank": "미국 상장 넷리스 리츠 시총 1위",
        "rival_name": "W.P. 캐리 / 브이아이씨아이(VICI)",
        "rival_share_pct": 15.0,
        "structure": "다자 경쟁",
        "competition_intensity": "🟡 보통 (금리 수준과 우량 임차인 확보 경쟁)",
        "key_rivals": "W.P. 캐리(WPC) · NNN · VICI",
        "moat_sources": "A- 등급 낮은 자금조달 비용 · 15,000+ 분산 임대 포트폴리오",
        "note": "미국 트리플 넷리스 리츠 시가총액·매장 포트폴리오 기준 1위 (월배당 대표주)",
    },
}


def compute_competition_moat_score(
    ticker: str,
    metrics: dict,
    sector: str = "",
    industry: str = "",
) -> dict:
    """
    시장 지배력 및 경쟁 강도(경쟁률·독점 구도) 정량 점수 (최대 20점, 외부 API 호출 0회).
    - 검증된 점유율 DB 등록 종목: 점유율 수준(10) + 2위 대비 격차(6) + 시장 구조(4) + 파이 성장 보정(-2~0)
    - 미등록 종목: 가짜 경쟁사를 추측하지 않고 성장방어력·업종 진입장벽·자본경량성 기준(최대 14점 캡)
    """
    tk = (ticker or "").upper()
    cur = CURATED_MARKET_SHARES.get(tk)
    rev_g = _finite_num(metrics.get("rev_cagr"))
    if rev_g is None:
        rev_g = _finite_num(metrics.get("rev_yoy"))
    capex_r = _finite_num(metrics.get("capex_to_rev"))

    if cur:
        sh = float(cur["share_pct"])
        r_sh = float(cur["rival_share_pct"])
        gap = sh - r_sh
        struct = cur.get("structure") or "다자 경쟁"
        struct_bonus_map = {
            "단독 독점": 4.0,
            "압도적 1강": 3.2,
            "양강 과점": 2.0,
            "3강 과점": 1.5,
            "다자 경쟁": 0.5,
        }
        s_share = min(max((sh - 10.0) / 70.0, 0.0), 1.0) * 10.0
        s_gap = min(max((gap + 20.0) / 80.0, 0.0), 1.0) * 6.0
        s_struct = struct_bonus_map.get(struct, 0.5)
        raw = s_share + s_gap + s_struct
        if rev_g is not None and rev_g < -1.0:
            penalty = min(abs(rev_g) / 10.0, 1.0) * 2.0
            raw = max(0.0, raw - penalty)
        sc = round(min(max(raw, 0.0), 20.0), 1)
        pct_fill = round((sc / 20.0) * 100)
        comp_txt = cur.get("competition_intensity") or struct
        rivals_txt = cur.get("key_rivals") or cur.get("rival_name") or "-"
        moat_src = cur.get("moat_sources") or "-"
        desc = f"{struct} ({sh:.0f}% vs 2위 {r_sh:.0f}%) · {rivals_txt}"
        return {
            "score": sc,
            "max_pts": 20,
            "pct_fill": pct_fill,
            "value_str": f"{struct} ({sh:.0f}%)",
            "structure": struct,
            "competition_intensity": comp_txt,
            "key_rivals": rivals_txt,
            "moat_sources": moat_src,
            "desc": desc,
        }

    # 미등록 종목: 공시 성장·업종 진입장벽·자본경량성 기반 보수적 추정 (최대 14점 캡)
    si = f"{sector} {industry}".lower()
    pts = 0.0
    # (1) 매출 성장 방어력 (시장 파이 확대 여부, 최대 5.5점)
    if rev_g is not None:
        pts += min(max((rev_g - 0.0) / 20.0, 0.0), 1.0) * 5.5
    else:
        pts += 2.0

    # (2) 업종 구조적 진입장벽 (최대 5.0점)
    if any(k in si for k in ("software", "semiconductor equipment", "biotech", "pharma", "의료", "제약", "방산", "aerospace", "defense", "소프트웨어")):
        pts += 4.5
        struct_est = "기술·특허 진입장벽 업종"
        comp_est = "🟡 보통 (기술·특허·인증 기반 경쟁)"
    elif any(k in si for k in ("bank", "insurance", "telecom", "utilities", "railroad", "은행", "금융", "보험", "통신", "유틸리티")):
        pts += 3.5
        struct_est = "인허가·인프라 과점 업종"
        comp_est = "🟡 보통 (정부 인허가 및 다자 과점 경쟁)"
    elif any(k in si for k in ("semiconductor", "electronic", "chemical", "hardware", "auto", "steel", "반도체", "부품", "장비", "화학", "자동차")):
        pts += 2.2
        struct_est = "기술·설비투자 경쟁 업종"
        comp_est = "🟠 높음 (글로벌 제조·설비 경쟁 산업)"
    else:
        pts += 2.0
        struct_est = "일반 경쟁 업종"
        comp_est = "🟠 보통~높음 (차별화·브랜드 확인 필요)"

    # (3) 설비투자 경량성 보너스 (최대 3.5점)
    if capex_r is not None:
        if capex_r <= 5.0:
            pts += 3.5
        elif capex_r <= 12.0:
            pts += 2.0
        else:
            pts += 0.5
    else:
        pts += 1.5

    sc = round(min(max(pts, 0.0), 14.0), 1)
    return {
        "score": sc,
        "max_pts": 20,
        "pct_fill": round((sc / 20.0) * 100),
        "value_str": f"{struct_est} (상한 14)",
        "structure": struct_est,
        "competition_intensity": comp_est,
        "key_rivals": "세부 품목 점유율 DB 미등록 (공시 성장·업종·CAPEX로 추정)",
        "moat_sources": "수익성(마진·ROIC)·R&D/CAPEX 비율로 검증",
        "desc": f"{struct_est} · 점유율 DB 미등록 종목으로 최대 14점 상한 적용",
    }


def _finite_num(val) -> float | None:
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        fval = float(val)
        return fval if math.isfinite(fval) else None
    except Exception:
        return None


def _analyze_series_trend(series: pd.Series, name: str, up_good: bool = True) -> dict:
    """3~4년 마진/수익률 추이 계산 및 방어력 판정 (추가 API 호출 0회)"""
    if series is None or series.empty:
        return {"text": "데이터 미제공", "signal": "⚪ 미제공", "desc": f"다년간 {name} 시계열이 부족합니다."}
    vals = []
    for v in series:
        fv = _finite_num(v)
        if fv is not None:
            vals.append(fv)
    if not vals:
        return {"text": "데이터 미제공", "signal": "⚪ 미제공", "desc": f"다년간 {name} 수치가 비어 있습니다."}
    if len(vals) == 1:
        cur = vals[0]
        return {"text": f"최근 {cur:.1f}%", "signal": "🟡 단년도", "desc": f"최근 1개 기간 {name}은 {cur:.1f}%이며 다년간 비교 데이터가 부족합니다."}

    first, last = vals[0], vals[-1]
    diff = last - first
    rng = max(vals) - min(vals)
    txt = f"{first:.1f}% → {last:.1f}% ({diff:+.1f}%p)"
    if up_good:
        if diff >= 2.0 and last > 0:
            sig = "🟢 확대 (해자 강화)"
            desc = f"{len(vals)}개 기간 동안 {name}이 {diff:+.1f}%p 개선되며 가격·원가 경쟁력이 강해졌습니다."
        elif diff >= -2.0 and rng <= 8.0 and last > 0:
            sig = "🟢 안정 방어"
            desc = f"{len(vals)}개 기간 동안 변동폭 {rng:.1f}%p 이내로 {name}을 안정적으로 지켜냈습니다."
        elif diff >= -4.0 and last > 0:
            sig = "🟡 소폭 변동"
            desc = f"경기·투자 사이클에 따라 {name}이 다소 등락({diff:+.1f}%p)했으나 플러스 수익성을 유지 중입니다."
        else:
            sig = "🔴 마진 축소 주의"
            desc = f"{name}이 최근 구간에서 크게 낮아져({diff:+.1f}%p) 경쟁 심화 또는 업황 둔화를 점검해야 합니다."
    else:
        sig = "🟡 참고"
        desc = f"{len(vals)}개 기간 추세 ({first:.1f}% → {last:.1f}%)"
    return {"text": txt, "signal": sig, "desc": desc}


def evaluate_moat_and_quality_report(
    metrics: dict,
    trend_df: pd.DataFrame | None,
    moat: dict,
    quant_f: dict | None = None,
    quant_z: dict | None = None,
    sector: str = "",
    industry: str = "",
    ticker: str = "",
) -> dict:
    """
    기존 공시·재무 계산 데이터만으로(추가 API 지연 0초)
    1) 경제적 해자 지속성(3~4년 마진·흑자 방어력)
    2) 재산 보호 추천 핵심 지표 4대 패널(현금이익의 질·주주환원/자본배분·불황 생존체력·밸류에이션 5대 배수)
    을 생성합니다.
    """
    si = f"{sector} {industry}".lower()
    has_gm_opm = (_finite_num(metrics.get("ttm_gm")) is not None) or (_finite_num(metrics.get("ttm_opm")) is not None)
    is_bank = any(k in si for k in ("bank", "insurance", "은행", "보험", "증권")) or (
        ("financial" in si or "금융" in si) and not has_gm_opm
    )
    is_reit = any(k in si for k in ("reit", "real estate", "리츠", "부동산"))

    df_t = trend_df if (isinstance(trend_df, pd.DataFrame) and not trend_df.empty) else pd.DataFrame()

    # ── 1. 해자 지속성 (3~4년 마진 · 흑자 방어력) ───────────────────────────
    dur_rows: list[dict] = []
    if is_bank:
        roe_res = _analyze_series_trend(df_t["ROE(%)"] if "ROE(%)" in df_t.columns else pd.Series(dtype=float), "ROE(자기자본이익률)")
        nm_res = _analyze_series_trend(df_t["순이익률(%)"] if "순이익률(%)" in df_t.columns else pd.Series(dtype=float), "순이익률")
        dur_rows.append({"점검 항목": "자본수익력(ROE) 방어 추세", "추세 · 수치": roe_res["text"], "신호등": roe_res["signal"], "해자 지속성 해석": roe_res["desc"]})
        dur_rows.append({"점검 항목": "최종 순이익률 방어 추세", "추세 · 수치": nm_res["text"], "신호등": nm_res["signal"], "해자 지속성 해석": nm_res["desc"]})
    else:
        gm_res = _analyze_series_trend(df_t["매출총이익률(%)"] if "매출총이익률(%)" in df_t.columns else pd.Series(dtype=float), "매출총이익률(GPM)")
        opm_res = _analyze_series_trend(df_t["영업이익률(%)"] if "영업이익률(%)" in df_t.columns else pd.Series(dtype=float), "영업이익률(OPM)")
        dur_rows.append({"점검 항목": "가격결정력(매출총이익률) 추세", "추세 · 수치": gm_res["text"], "신호등": gm_res["signal"], "해자 지속성 해석": gm_res["desc"]})
        dur_rows.append({"점검 항목": "본업 수익성(영업이익률) 추세", "추세 · 수치": opm_res["text"], "신호등": opm_res["signal"], "해자 지속성 해석": opm_res["desc"]})

    ni_pos = int(metrics.get("ni_pos_cnt") or 0)
    ni_tot = int(metrics.get("ni_tot_cnt") or 0)
    if ni_tot > 0:
        if ni_pos == ni_tot:
            ni_sig, ni_desc = "🟢 무적자 방어", f"조회된 최근 {ni_tot}개 기간 내내 적자 없이 순이익 흑자를 지켰습니다."
        elif ni_pos >= max(1, ni_tot - 1):
            ni_sig, ni_desc = "🟡 일시 조정 포함", f"{ni_tot}개 기간 중 {ni_pos}개 기간 흑자를 기록했습니다."
        else:
            ni_sig, ni_desc = "🔴 실적 변동 큼", f"{ni_tot}개 기간 중 {ni_pos}개 기간만 흑자라 경기·업황 민감도를 점검해야 합니다."
        dur_rows.append({"점검 항목": "연속 순이익 흑자 연수", "추세 · 수치": f"{ni_pos} / {ni_tot}개 기간", "신호등": ni_sig, "해자 지속성 해석": ni_desc})
    else:
        dur_rows.append({"점검 항목": "연속 순이익 흑자 연수", "추세 · 수치": "집계 기간 부족", "신호등": "⚪ 미제공", "해자 지속성 해석": "연간 순이익 시계열 데이터가 부족합니다."})

    fcf_pos = int(metrics.get("fcf_pos_cnt") or 0)
    fcf_tot = int(metrics.get("fcf_tot_cnt") or 0)
    if is_bank:
        dur_rows.append({
            "점검 항목": "잉여현금흐름(FCF) 참고",
            "추세 · 수치": "금융업 제외",
            "신호등": "⚪ 업종 특성",
            "해자 지속성 해석": "은행·금융사는 예금·대출 증감이 현금흐름에 섞여 일반 FCF 대신 ROE·배당 여력으로 확인합니다.",
        })
    elif fcf_tot > 0:
        if fcf_pos == fcf_tot:
            fcf_sig, fcf_desc = "🟢 매년 현금 흑자", f"{fcf_tot}개 기간 내내 설비투자 후에도 남는 실제 현금(FCF)이 플러스입니다."
        elif fcf_pos >= max(1, fcf_tot - 1):
            fcf_sig, fcf_desc = "🟡 투자기 일시 유출", f"{fcf_tot}개 기간 중 {fcf_pos}개 기간 FCF 흑자입니다 (대규모 설비투자 시기 여부 확인)."
        else:
            fcf_sig, fcf_desc = "🔴 현금 유출 주의", f"{fcf_tot}개 기간 중 {fcf_pos}개 기간만 FCF 흑자라 자금 조달 부담을 주의해야 합니다."
        dur_rows.append({"점검 항목": "연속 잉여현금(FCF) 흑자", "추세 · 수치": f"{fcf_pos} / {fcf_tot}개 기간", "신호등": fcf_sig, "해자 지속성 해석": fcf_desc})
    else:
        dur_rows.append({"점검 항목": "연속 잉여현금(FCF) 흑자", "추세 · 수치": "데이터 미제공", "신호등": "⚪ 미제공", "해자 지속성 해석": "FCF 시계열 데이터가 부족합니다."})

    green_cnt = sum(1 for r in dur_rows if str(r["신호등"]).startswith("🟢"))
    red_cnt = sum(1 for r in dur_rows if str(r["신호등"]).startswith("🔴"))
    moat_sc = int(moat.get("score") or 0)
    if moat_sc >= 70 and green_cnt >= 2 and red_cnt == 0:
        dur_badge = "👑 검증된 지속적 독점력 (수익성 + 다년간 방어력 동시 충족)"
        dur_summary = "현재 높은 수익성뿐 아니라 최근 수년간 마진·흑자 방어력까지 함께 검증된 강인한 사업 구조입니다."
    elif red_cnt >= 2:
        dur_badge = "⚠️ 해자 약화 · 변동성 점검 구간"
        dur_summary = "최근 구간에서 마진 하락이나 현금·이익 적자가 관찰되어 일시적 업황 저점인지 구조적 경쟁 심화인지 확인이 필요합니다."
    elif moat_sc >= 50 and green_cnt >= 1:
        dur_badge = "🛡️ 양호한 방어력 · 추세 관찰"
        dur_summary = "기본적인 수익 방어력은 양호하나 업황 사이클이나 투자비 변동에 따른 마진 추이를 함께 지켜보는 구간입니다."
    else:
        dur_badge = "⚖️ 사이클 · 경쟁 민감 구간"
        dur_summary = "고정비·원가 또는 설비투자 사이클 영향으로 장기 독점 마진을 추가로 검증해야 합니다."

    # ── 2. ① 현금 이익의 질 (Quality of Earnings) ──────────────────────────────
    q_rows: list[dict] = []
    cc_v = _finite_num(metrics.get("ttm_cash_conv"))
    if cc_v is None:
        cc_v = _finite_num(metrics.get("avg_cash_conv"))
    if is_bank:
        q_rows.append({
            "핵심 지표": "현금전환율 (FCF/순이익)",
            "수치": "금융업 제외",
            "신호등": "⚪ 업종 특성",
            "내 돈 기준 쉬운 풀이": "은행·금융은 대출·예금 변동 때문에 일반 제조업 현금전환율 잣대를 적용하지 않습니다.",
        })
    elif cc_v is not None:
        if cc_v >= 90.0:
            q_sig, q_desc = "🟢 최상급 현금이익", f"장부상 순이익의 {cc_v:.0f}% 이상이 실제 남는 현금(FCF)으로 꽂힙니다."
        elif cc_v >= 60.0:
            q_sig, q_desc = "🟡 양호", f"순이익 대비 {cc_v:.0f}%가 현금으로 전환되며 설비투자 수요를 감안하면 무난합니다."
        else:
            q_sig, q_desc = "🔴 장부이익 착시 주의", f"순이익은 나지만 실제 FCF 전환율은 {cc_v:.0f}%로 재고·미수금·투자비 유출을 확인하세요."
        q_rows.append({"핵심 지표": "현금전환율 (FCF/순이익)", "수치": f"{cc_v:.1f}%", "신호등": q_sig, "내 돈 기준 쉬운 풀이": q_desc})
    else:
        ttm_ni_v = _finite_num(metrics.get("ttm_ni"))
        if ttm_ni_v is not None and ttm_ni_v <= 0:
            q_rows.append({"핵심 지표": "현금전환율 (FCF/순이익)", "수치": "순이익 적자", "신호등": "🔴 적자 구간", "내 돈 기준 쉬운 풀이": "최근 12개월 순이익이 적자라 현금전환율을 긍정적으로 판정할 수 없습니다."})
        else:
            q_rows.append({"핵심 지표": "현금전환율 (FCF/순이익)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "순이익 대비 FCF 산출에 필요한 무료 공시 항목이 부족합니다."})

    fcfm_v = _finite_num(metrics.get("ttm_fcfm"))
    if fcfm_v is None:
        fcfm_v = _finite_num(metrics.get("avg_fcfm"))
    if is_bank:
        nm_cur = _finite_num(metrics.get("ttm_nm"))
        if nm_cur is not None:
            sig_nm = "🟢 우량" if nm_cur >= 22.0 else ("🟡 양호" if nm_cur >= 12.0 else "🔴 낮음")
            q_rows.append({"핵심 지표": "순이익률 (금융 수익성)", "수치": f"{nm_cur:.1f}%", "신호등": sig_nm, "내 돈 기준 쉬운 풀이": "영업수익에서 대손충당금·세금을 제외하고 남는 최종 순이익 비율입니다."})
        else:
            q_rows.append({"핵심 지표": "순이익률 (금융 수익성)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "최근 순이익률 공시 데이터가 부족합니다."})
    elif fcfm_v is not None:
        if fcfm_v >= 15.0:
            f_sig, f_desc = "🟢 초고마진 현금기계", f"매출 100원당 투자비까지 다 쓰고 {fcfm_v:.1f}원이 자유 현금으로 남습니다."
        elif fcfm_v >= 5.0:
            f_sig, f_desc = "🟡 양호한 현금창출", f"매출 대비 {fcfm_v:.1f}%의 플러스 현금 마진을 유지하고 있습니다."
        elif fcfm_v >= 0:
            f_sig, f_desc = "🟡 빠듯한 현금흐름", f"FCF 마진이 {fcfm_v:.1f}%로 낮아 큰 설비투자 시 여유가 좁아질 수 있습니다."
        else:
            f_sig, f_desc = "🔴 현금 적자 (유출)", f"매출 대비 {fcfm_v:.1f}%로 설비투자나 운영자금에 현금이 더 빠져나가고 있습니다."
        q_rows.append({"핵심 지표": "잉여현금흐름 마진 (FCF%)", "수치": f"{fcfm_v:.1f}%", "신호등": f_sig, "내 돈 기준 쉬운 풀이": f_desc})
    else:
        q_rows.append({"핵심 지표": "잉여현금흐름 마진 (FCF%)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "FCF 또는 매출 데이터가 부족합니다."})

    fcf_y = _finite_num(metrics.get("fcf_yield"))
    if is_bank:
        q_rows.append({"핵심 지표": "FCF 수익률 (FCF/시총)", "수치": "금융업 제외", "신호등": "⚪ 업종 특성", "내 돈 기준 쉬운 풀이": "은행업은 대신 총주주환원율(배당+자사주)로 내 주머니 수익을 확인합니다."})
    elif fcf_y is not None:
        if fcf_y >= 5.0:
            fy_sig, fy_desc = "🟢 현금 기준 저평가", f"현재 주가 기준 연 {fcf_y:.1f}%의 실제 현금을 벌어들여 예금금리 대비 매력적입니다."
        elif fcf_y >= 2.5:
            fy_sig, fy_desc = "🟡 적정 현금수익", f"시총 대비 연 {fcf_y:.1f}% 수준이며 향후 성장률이 뒷받침되어야 합니다."
        elif fcf_y >= 0:
            fy_sig, fy_desc = "🔴 비싼 현금가격", f"시총 대비 FCF 수익률이 {fcf_y:.1f}%로 낮아 미래 고성장 기대가 많이 반영된 가격입니다."
        else:
            fy_sig, fy_desc = "🔴 마이너스 FCF", f"FCF가 적자({fcf_y:.1f}%)라 현재는 현금을 소모하며 투자하는 구간입니다."
        q_rows.append({"핵심 지표": "FCF 수익률 (FCF/시총)", "수치": f"{fcf_y:.1f}%", "신호등": fy_sig, "내 돈 기준 쉬운 풀이": fy_desc})
    else:
        q_rows.append({"핵심 지표": "FCF 수익률 (FCF/시총)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "시가총액·FCF 통화 일치 또는 FCF 데이터가 부족합니다."})

    ocf_l = _finite_num(metrics.get("ocf_to_liab"))
    if is_bank:
        q_rows.append({"핵심 지표": "자기자본이익률 (ROE)", "수치": (f"{_finite_num(metrics.get('ttm_roe')):.1f}%" if _finite_num(metrics.get("ttm_roe")) is not None else "데이터 미제공"), "신호등": ("🟢 10%+ 우량" if (_finite_num(metrics.get("ttm_roe")) or 0) >= 10.0 else "🟡 확인"), "내 돈 기준 쉬운 풀이": "은행주 핵심 수익성 지표로 10% 안팎 이상이면 자기자본을 알차게 불리고 있습니다."})
    elif ocf_l is not None:
        if ocf_l >= 35.0:
            ol_sig, ol_desc = "🟢 3년 내 총부채 상환급", f"1년 영업현금흐름이 총부채의 {ocf_l:.1f}%에 달해 빚 갚는 속도가 매우 빠릅니다."
        elif ocf_l >= 15.0:
            ol_sig, ol_desc = "🟡 무난한 상환력", f"총부채 대비 연간 영업현금유입이 {ocf_l:.1f}% 수준입니다."
        else:
            ol_sig, ol_desc = "🔴 현금 대비 부채 큼", f"영업현금흐름/총부채가 {ocf_l:.1f}%로 낮아 부채 감축 속도가 더딜 수 있습니다."
        q_rows.append({"핵심 지표": "영업현금 / 총부채", "수치": f"{ocf_l:.1f}%", "신호등": ol_sig, "내 돈 기준 쉬운 풀이": ol_desc})
    else:
        q_rows.append({"핵심 지표": "영업현금 / 총부채", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "영업현금흐름 또는 총부채 항목이 부족합니다."})

    # ── 3. ② 주주환원 · 자본배분 (Capital Allocation) ─────────────────────────
    cap_rows: list[dict] = []
    tsy = _finite_num(metrics.get("shareholder_yield_pct"))
    div_y = _finite_num(metrics.get("div_yield_pct"))
    bb_y = _finite_num(metrics.get("buyback_yield_pct"))
    if tsy is not None:
        if tsy >= 4.0:
            t_sig, t_desc = "🟢 적극 주주환원", f"배당과 자사주 매입·소각을 합쳐 연 {tsy:.2f}%를 주주에게 돌려주고 있습니다."
        elif tsy >= 1.5:
            t_sig, t_desc = "🟡 보통 환원", f"연 {tsy:.2f}% 수준으로 재투자와 주주환원을 병행 중입니다."
        else:
            t_sig, t_desc = "🟡 성장 재투자 중심", f"총주주환원율이 {tsy:.2f}%로 낮아 배당 대신 기업 내부 재투자 성과(ROIC)가 중요합니다."
        cap_rows.append({"핵심 지표": "총주주환원율 (배당+자사주)", "수치": f"{tsy:.2f}%", "신호등": t_sig, "내 돈 기준 쉬운 풀이": t_desc})
    else:
        cap_rows.append({"핵심 지표": "총주주환원율 (배당+자사주)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "배당·자사주 순매입 공시 수치가 부족합니다."})

    if div_y is not None:
        bb_txt = f" · 자사주순매입 {bb_y:+.2f}%" if bb_y is not None else ""
        if div_y >= 4.0:
            d_sig, d_desc = "🟢 고배당 현금흐름", f"현재 주가 대비 연 {div_y:.2f}% 현금배당이 나옵니다{bb_txt}."
        elif div_y >= 1.0:
            d_sig, d_desc = "🟡 보통 배당", f"연 {div_y:.2f}% 배당을 지급 중입니다{bb_txt}."
        else:
            d_sig, d_desc = "🟡 무배당 · 저배당", f"배당률은 {div_y:.2f}%로 작으며 시세 차익과 기업 성장이 핵심입니다{bb_txt}."
        cap_rows.append({"핵심 지표": "연간 배당수익률", "수치": f"{div_y:.2f}%", "신호등": d_sig, "내 돈 기준 쉬운 풀이": d_desc})
    else:
        cap_rows.append({"핵심 지표": "연간 배당수익률", "수치": "0.0% / 미지급", "신호등": "🟡 무배당", "내 돈 기준 쉬운 풀이": "최근 12개월 실제 현금배당 이력이 없거나 미공시 상태입니다."})

    # 주식 희석 점검 (피오트로스키 체크 #7 재활용)
    dil_val, dil_sig, dil_desc = "데이터 미제공", "⚪ 미제공", "발행주식수 2개년 비교 데이터가 부족합니다."
    if isinstance(quant_f, dict) and isinstance(quant_f.get("df"), pd.DataFrame) and not quant_f["df"].empty:
        qf_df = quant_f["df"]
        hit = qf_df[qf_df["항목"].astype(str).str.contains("희석", na=False)]
        if not hit.empty:
            row_h = hit.iloc[0]
            j_str = str(row_h.get("판정") or "")
            h_str = str(row_h.get("해석") or "")
            if "양호" in j_str:
                dil_val = h_str.replace("발행주식수 전년 대비 ", "") or "증자 없음"
                dil_sig = "🟢 지분 희석 없음"
                dil_desc = f"{h_str} — 유상증자로 기존 주주 지분을 깎아먹지 않았습니다."
            elif "주의" in j_str:
                dil_val = h_str.replace("발행주식수 전년 대비 ", "") or "주식수 증가"
                dil_sig = "🔴 지분 희석 주의"
                dil_desc = f"{h_str} — 주식수가 늘어나 주당 가치가 희석됐으니 사유를 확인하세요."

    cap_rows.append({"핵심 지표": "주식수 희석 (유상증자 점검)", "수치": dil_val, "신호등": dil_sig, "내 돈 기준 쉬운 풀이": dil_desc})

    reinv_v = _finite_num(metrics.get("ttm_roe") if is_bank else metrics.get("ttm_roic"))
    if reinv_v is None:
        reinv_v = _finite_num(metrics.get("avg_roe") if is_bank else metrics.get("avg_roic"))
    reinv_lbl = "자본 효율 (ROE)" if is_bank else "투하자본수익률 (ROIC)"
    if reinv_v is not None:
        if reinv_v >= (12.0 if is_bank else 15.0):
            r_sig, r_desc = "🟢 복리 성장 엔진", f"{reinv_v:.1f}%로 자본비용(~9%)을 크게 웃돌아 돈을 재투자할수록 기업가치가 복리로 불어납니다."
        elif reinv_v >= (8.0 if is_bank else 8.0):
            r_sig, r_desc = "🟡 적정 자본효율", f"{reinv_v:.1f}%로 무난한 수준이나 독점적 초과수익 구간까지는 다소 좁습니다."
        else:
            r_sig, r_desc = "🔴 자본효율 저조", f"{reinv_v:.1f}%로 낮아 벌어들인 돈을 재투자해도 주주가치 증가 효과가 약합니다."
        cap_rows.append({"핵심 지표": reinv_lbl, "수치": f"{reinv_v:.1f}%", "신호등": r_sig, "내 돈 기준 쉬운 풀이": r_desc})
    else:
        cap_rows.append({"핵심 지표": reinv_lbl, "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "자본 대비 수익성 산출 항목이 부족합니다."})

    # ── 4. ③ 고금리 · 불황 생존 체력 (Balance Sheet Fortress) ────────────────
    fort_rows: list[dict] = []
    ic_v = _finite_num(metrics.get("interest_cov"))
    if is_bank:
        fort_rows.append({"핵심 지표": "이자보상배율", "수치": "금융업 제외", "신호등": "⚪ 업종 특성", "내 돈 기준 쉬운 풀이": "은행·금융은 이자마진(예대마진)이 본업 매출이라 일반 이자보상배율을 적용하지 않습니다."})
    elif ic_v is not None:
        if ic_v >= 90.0:
            fort_rows.append({"핵심 지표": "이자보상배율 (영업이익/이자)", "수치": "무차입 (초우량)", "신호등": "🟢 이자 부담 0", "내 돈 기준 쉬운 풀이": "유이자부채가 없거나 이자비용 부담 없이 본업 영업흑자를 내는 초안정 상태입니다."})
        elif ic_v >= 6.0:
            fort_rows.append({"핵심 지표": "이자보상배율 (영업이익/이자)", "수치": f"{ic_v:.1f}배", "신호등": "🟢 매우 안전", "내 돈 기준 쉬운 풀이": f"한 해 영업이익으로 이자를 {ic_v:.1f}번 낼 수 있어 고금리에도 거뜬합니다."})
        elif ic_v >= 2.5:
            fort_rows.append({"핵심 지표": "이자보상배율 (영업이익/이자)", "수치": f"{ic_v:.1f}배", "신호등": "🟡 보통 · 관찰", "내 돈 기준 쉬운 풀이": f"이자를 {ic_v:.1f}배 감당하지만 실적 하락 시 재무 여유가 줄 수 있습니다."})
        else:
            fort_rows.append({"핵심 지표": "이자보상배율 (영업이익/이자)", "수치": f"{ic_v:.1f}배", "신호등": "🔴 이자 부담 경고", "내 돈 기준 쉬운 풀이": f"이자보상배율이 {ic_v:.1f}배로 낮아 영업이익만으로 이자 감당이 빠듯합니다."})
    else:
        fort_rows.append({"핵심 지표": "이자보상배율 (영업이익/이자)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "무료 API에 이자비용 세부 항목이 분리되지 않아 직접 산출 불가합니다."})

    nd_v = _finite_num(metrics.get("net_debt_ebitda"))
    if is_bank:
        fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": "금융업 제외", "신호등": "⚪ 업종 특성", "내 돈 기준 쉬운 풀이": "금융업은 예수금·조달자금이 자산의 원천이라 순차입금 배수를 쓰지 않습니다."})
    elif nd_v is not None:
        if nd_v <= 0:
            fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": f"순현금 ({nd_v:.2f}배)", "신호등": "🟢 현금 > 총차입금", "내 돈 기준 쉬운 풀이": "가진 현금이 빚(유이자차입금)보다 많아 불황에도 부채 상환 걱정이 거의 없습니다."})
        elif nd_v <= 2.0:
            fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": f"{nd_v:.2f}배", "신호등": "🟢 2년 내 상환", "내 돈 기준 쉬운 풀이": f"현금 빼고 남은 빚을 약 {nd_v:.2f}년 치 영업현금창출력(EBITDA)으로 다 갚을 수 있습니다."})
        elif nd_v <= 3.5:
            fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": f"{nd_v:.2f}배", "신호등": "🟡 레버리지 보통", "내 돈 기준 쉬운 풀이": f"순차입금이 EBITDA의 {nd_v:.2f}배로 감당 가능하나 부채 감축 추이를 확인하세요."})
        else:
            fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": f"{nd_v:.2f}배", "신호등": "🔴 부채 과다 주의", "내 돈 기준 쉬운 풀이": f"순차입금이 EBITDA의 {nd_v:.2f}배를 넘어 고금리·불황 시 재무 압박이 클 수 있습니다."})
    else:
        fort_rows.append({"핵심 지표": "순차입금 / EBITDA", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "EBITDA 또는 차입금·현금 공시 항목이 부족합니다."})

    cr_v = _finite_num(metrics.get("curr_r"))
    if is_bank or is_reit:
        fort_rows.append({"핵심 지표": "유동비율 (단기 현금여력)", "수치": f"{cr_v:.2f}배" if cr_v is not None else "업종 제외", "신호등": "⚪ 업종 특성", "내 돈 기준 쉬운 풀이": "금융·리츠는 단기 유동자산/유동부채 비율 대신 배당·자본건전성을 우선 확인합니다."})
    elif cr_v is not None:
        if cr_v >= 1.5:
            c_sig, c_desc = "🟢 단기 유동성 여유", f"1년 내 갚아야 할 빚보다 현금화할 자산이 {cr_v:.2f}배 많아 단기 자금경색 위험이 낮습니다."
        elif cr_v >= 1.0:
            c_sig, c_desc = "🟡 보통 (1배 이상)", f"유동비율 {cr_v:.2f}배로 단기 지급 여력을 유지 중입니다."
        else:
            c_sig, c_desc = "🔴 단기 현금 타이트", f"유동비율이 {cr_v:.2f}배로 1.0배 미만입니다 (매장 현금회전이 빠른 유통주 외에는 점검 필요)."
        fort_rows.append({"핵심 지표": "유동비율 (단기 지급여력)", "수치": f"{cr_v:.2f}배", "신호등": c_sig, "내 돈 기준 쉬운 풀이": c_desc})
    else:
        fort_rows.append({"핵심 지표": "유동비율 (단기 지급여력)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "유동자산·유동부채 항목이 비어 있습니다."})

    fz_parts = []
    if isinstance(quant_f, dict) and quant_f.get("ok"):
        fz_parts.append(f"F-Score {quant_f['score']}/{quant_f['valid_cnt']}")
    if isinstance(quant_z, dict) and quant_z.get("ok") and quant_z.get("z") is not None:
        fz_parts.append(f"Z-Score {quant_z['z']:.2f}")
    if fz_parts:
        f_ok = isinstance(quant_f, dict) and quant_f.get("ok") and (quant_f.get("norm9") or 0) >= 6
        z_bad = isinstance(quant_z, dict) and quant_z.get("ok") and (quant_z.get("z") is not None and float(quant_z["z"]) < 1.81)
        if z_bad:
            fz_sig, fz_desc = "🔴 파산 경계 구간", "알트만 Z-Score가 1.81 미만으로 재무 스트레스 주의가 필요합니다."
        elif f_ok:
            fz_sig, fz_desc = "🟢 펀더멘털 건전", "피오트로스키 재무건전성과 파산 안전망이 모두 양호한 구간입니다."
        else:
            fz_sig, fz_desc = "🟡 보통 안정", "재무 체력이 극단적 위험 구간은 아니지만 개별 부채·현금 항목을 함께 확인하세요."
        fort_rows.append({"핵심 지표": "종합 건전성 (F · Z-Score)", "수치": " / ".join(fz_parts), "신호등": fz_sig, "내 돈 기준 쉬운 풀이": fz_desc})
    else:
        dte_v = _finite_num(metrics.get("dte_debt"))
        fort_rows.append({
            "핵심 지표": "차입금비율 (Debt/Equity)",
            "수치": f"{dte_v:.1f}%" if dte_v is not None else "업종 제외/미제공",
            "신호등": ("🟢 저부채" if (dte_v is not None and dte_v <= 60.0) else ("🟡 확인" if dte_v is not None else "⚪ 참고")),
            "내 돈 기준 쉬운 풀이": "자기자본 대비 이자 내는 빌린 돈(차입금) 비중입니다." if not is_bank else "금융업은 자기자본비율·ROE 중심으로 건전성을 봅니다.",
        })

    # ── 5. ④ 밸류에이션 5대 핵심 배수 ────────────────────────────────────────
    val_rows: list[dict] = []
    pe_v = _finite_num(metrics.get("pe"))
    if pe_v is not None and pe_v > 0:
        if pe_v <= 15.0:
            p_sig, p_desc = "🟢 저평가 권역", f"현재 이익 속도로 본전 회수에 약 {pe_v:.1f}년 걸리는 부담 없는 가격대입니다."
        elif pe_v <= 28.0:
            p_sig, p_desc = "🟡 적정 · 성장 감안", f"실적 PER {pe_v:.1f}배로 업종 평균 대비 과열은 아닙니다."
        else:
            p_sig, p_desc = "🔴 고PER 기대 선반영", f"실적 PER이 {pe_v:.1f}배로 높아 향후 고성장 지속이 필수입니다."
        val_rows.append({"핵심 지표": "PER (최근 12개월 실적)", "수치": f"{pe_v:.1f}배", "신호등": p_sig, "내 돈 기준 쉬운 풀이": p_desc})
    elif _finite_num(metrics.get("ttm_ni")) is not None and _finite_num(metrics.get("ttm_ni")) <= 0:
        val_rows.append({"핵심 지표": "PER (최근 12개월 실적)", "수치": "적자 (산출불가)", "신호등": "🔴 적자 상태", "내 돈 기준 쉬운 풀이": "최근 12개월 순이익이 적자라 PER을 매길 수 없습니다 (흑자전환 예상 PER 확인 필요)."})
    else:
        val_rows.append({"핵심 지표": "PER (최근 12개월 실적)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "최근 실적 PER 수치가 비어 있습니다."})

    fpe_v = _finite_num(metrics.get("f_pe"))
    if fpe_v is not None and fpe_v > 0:
        if fpe_v <= 14.0:
            fp_sig, fp_desc = "🟢 내년 이익 대비 저평가", f"증권가 예상 이익 기준 선행 PER이 {fpe_v:.1f}배로 내려옵니다."
        elif fpe_v <= 24.0:
            fp_sig, fp_desc = "🟡 적정 예상 밸류", f"예상 실적 기준 {fpe_v:.1f}배 수준입니다."
        else:
            fp_sig, fp_desc = "🔴 미래 이익도 비쌈", f"내년 예상 이익 기준도 {fpe_v:.1f}배라 실적 서프라이즈가 뒷받침되어야 합니다."
        val_rows.append({"핵심 지표": "선행 PER (예상 실적 기준)", "수치": f"{fpe_v:.1f}배", "신호등": fp_sig, "내 돈 기준 쉬운 풀이": fp_desc})
    else:
        val_rows.append({"핵심 지표": "선행 PER (예상 실적 기준)", "수치": "컨센서스 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "미래 EPS 컨센서스 커버리지가 없는 종목입니다."})

    pbr_v = _finite_num(metrics.get("pbr"))
    if pbr_v is not None and pbr_v > 0:
        if pbr_v <= 1.2:
            pb_sig, pb_desc = "🟢 순자산 수준 방어", f"회사 순자산(자본)의 {pbr_v:.2f}배에 거래되어 하방 자산 안전마진이 두텁습니다."
        elif pbr_v <= 3.5:
            pb_sig, pb_desc = "🟡 무난한 PBR", f"자본 대비 {pbr_v:.2f}배로 수익성(ROE) 대비 균형을 확인하세요."
        else:
            pb_sig, pb_desc = "🔴 높은 무형가치 반영", f"PBR {pbr_v:.2f}배로 브랜드·기술 해자 프리미엄이 높게 반영된 구간입니다."
        val_rows.append({"핵심 지표": "PBR (순자산 대비 주가)", "수치": f"{pbr_v:.2f}배", "신호등": pb_sig, "내 돈 기준 쉬운 풀이": pb_desc})
    else:
        val_rows.append({"핵심 지표": "PBR (순자산 대비 주가)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "자본총계 또는 PBR 항목이 비어 있습니다."})

    ev_v = _finite_num(metrics.get("ev_ebitda"))
    if is_bank:
        val_rows.append({"핵심 지표": "EV/EBITDA", "수치": "금융업 제외", "신호등": "⚪ 업종 특성", "내 돈 기준 쉬운 풀이": "은행·금융사는 부채 포함 기업가치(EV/EBITDA) 대신 PBR·PER로 평가합니다."})
    elif ev_v is not None and ev_v > 0:
        if ev_v <= 10.0:
            ev_sig, ev_desc = "🟢 현금창출 대비 저렴", f"빚까지 모두 합친 기업가치가 연 현금영업이익의 {ev_v:.1f}배로 부담이 작습니다."
        elif ev_v <= 18.0:
            ev_sig, ev_desc = "🟡 보통 밸류", f"EV/EBITDA {ev_v:.1f}배로 업종 평균과 유사한 구간입니다."
        else:
            ev_sig, ev_desc = "🔴 기업가치 고평가 구간", f"EV/EBITDA {ev_v:.1f}배로 현금창출력 대비 비싼 편입니다."
        val_rows.append({"핵심 지표": "EV/EBITDA (기업가치/현금이익)", "수치": f"{ev_v:.1f}배", "신호등": ev_sig, "내 돈 기준 쉬운 풀이": ev_desc})
    else:
        val_rows.append({"핵심 지표": "EV/EBITDA (기업가치/현금이익)", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "EBITDA 또는 EV 산출 항목이 부족합니다."})

    peg_v = _finite_num(metrics.get("peg"))
    if peg_v is not None and peg_v > 0:
        if peg_v <= 1.0:
            pg_sig, pg_desc = "🟢 성장성 대비 저평가", f"PEG {peg_v:.2f} (1.0 이하)로 이익 성장 속도에 비해 주가가 싸게 평가됩니다."
        elif peg_v <= 1.8:
            pg_sig, pg_desc = "🟡 적정 성장가격", f"PEG {peg_v:.2f}로 성장률과 주가 수준이 대체로 맞물려 있습니다."
        else:
            pg_sig, pg_desc = "🔴 성장 대비 고평가", f"PEG {peg_v:.2f} (1.8 초과)로 이익 성장률보다 주가가 앞서 나가 있습니다."
        val_rows.append({"핵심 지표": "PEG (성장률 반영 PER)", "수치": f"{peg_v:.2f}", "신호등": pg_sig, "내 돈 기준 쉬운 풀이": pg_desc})
    else:
        val_rows.append({"핵심 지표": "PEG (성장률 반영 PER)", "수치": "산출 불가", "신호등": "⚪ 미제공", "내 돈 기준 쉬운 풀이": "플러스 이익 성장률 또는 PER 값이 부족해 성장 대비 비싼지 계산할 수 없습니다."})

    # ── 6. 경쟁 강도 · 업황 변동 · 설비/R&D 참고 진단 ────────────────────────
    comp_info = compute_competition_moat_score(ticker, metrics, sector=sector, industry=industry)
    comp_rows: list[dict] = []
    comp_rows.append({
        "참고 지표": "경쟁 구도 · 경쟁 강도",
        "수치": comp_info["structure"],
        "신호등": comp_info["competition_intensity"],
        "투자자 핵심 해석": f"주요 경쟁: {comp_info['key_rivals']} · 해자 원천: {comp_info['moat_sources']}",
    })

    # 업황 사이클 변동폭 (OPM 또는 금융 ROE 고점 대비 최대 낙폭)
    cyc_col = "ROE(%)" if is_bank else "영업이익률(%)"
    cyc_lbl = "자본수익률(ROE) 사이클 진폭" if is_bank else "영업이익률(OPM) 사이클 진폭"
    cyc_vals: list[float] = []
    if cyc_col in df_t.columns:
        for v in df_t[cyc_col]:
            fv = _finite_num(v)
            if fv is not None:
                cyc_vals.append(fv)
    if len(cyc_vals) >= 2:
        peak_so_far = cyc_vals[0]
        max_dd = 0.0
        for v in cyc_vals[1:]:
            if peak_so_far - v > max_dd:
                max_dd = peak_so_far - v
            if v > peak_so_far:
                peak_so_far = v
        mn_v, mx_v = min(cyc_vals), max(cyc_vals)
        if max_dd <= 4.0 and mn_v > 0:
            c_sig = "🟢 경기 내성 우수"
            c_desc = f"최근 기간 최저 {mn_v:.1f}% ~ 최고 {mx_v:.1f}%로 불황에도 수익성 하락폭({max_dd:.1f}%p)이 극히 작습니다."
        elif max_dd <= 12.0 and mn_v >= 0:
            c_sig = "🟡 보통 변동"
            c_desc = f"최저 {mn_v:.1f}% ~ 최고 {mx_v:.1f}% (고점 대비 최대 -{max_dd:.1f}%p 조정) — 적자 없이 견뎠습니다."
        else:
            c_sig = "🔴 경기·사이클 급변 주의"
            c_desc = f"최저 {mn_v:.1f}% ~ 최고 {mx_v:.1f}% (고점 대비 최대 -{max_dd:.1f}%p 급락) — 호황 정점 매수 시 업황 하강 리스크가 큽니다."
        comp_rows.append({"참고 지표": cyc_lbl, "수치": f"{mn_v:.1f}% ~ {mx_v:.1f}%", "신호등": c_sig, "투자자 핵심 해석": c_desc})
    else:
        comp_rows.append({"참고 지표": cyc_lbl, "수치": "데이터 미제공", "신호등": "⚪ 미제공", "투자자 핵심 해석": "다년간 마진 변동폭을 계산할 시계열이 부족합니다."})

    # 설비투자(CAPEX) 부담률
    capex_r = _finite_num(metrics.get("capex_to_rev"))
    if is_bank:
        comp_rows.append({"참고 지표": "설비투자(CAPEX) 부담률", "수치": "금융업 제외", "신호등": "⚪ 업종 특성", "투자자 핵심 해석": "은행·금융사는 공장 설비투자가 거의 없는 업종입니다."})
    elif capex_r is not None:
        if capex_r <= 6.0:
            cx_sig, cx_desc = "🟢 자본 경량형 (저투자)", f"매출 대비 설비투자 비중이 {capex_r:.1f}%로 낮아 번 돈이 주주 몫(FCF)으로 쉽게 남습니다."
        elif capex_r <= 15.0:
            cx_sig, cx_desc = "🟡 적정 설비투자", f"매출의 {capex_r:.1f}%를 생산설비·인프라 유지에 재투자하고 있습니다."
        else:
            cx_sig, cx_desc = "🔴 대규모 설비투자 경쟁", f"매출의 {capex_r:.1f}%를 계속 공장에 쏟아부어야 경쟁력을 유지할 수 있는 고CAPEX 산업입니다."
        comp_rows.append({"참고 지표": "설비투자(CAPEX)/매출", "수치": f"{capex_r:.1f}%", "신호등": cx_sig, "투자자 핵심 해석": cx_desc})
    else:
        comp_rows.append({"참고 지표": "설비투자(CAPEX)/매출", "수치": "데이터 미제공", "신호등": "⚪ 미제공", "투자자 핵심 해석": "무료 현금흐름표에 자본적지출(CAPEX) 항목이 분리 공시되지 않았습니다."})

    # 연구개발(R&D) 투자 비중
    rd_r = _finite_num(metrics.get("rd_to_rev"))
    if is_bank or is_reit:
        comp_rows.append({"참고 지표": "연구개발(R&D)/매출", "수치": "업종 제외", "신호등": "⚪ 업종 특성", "투자자 핵심 해석": "금융·리츠 업종은 연구개발비(R&D)를 별도 계상하지 않습니다."})
    elif rd_r is not None and rd_r > 0:
        if rd_r >= 10.0:
            rd_sig, rd_desc = "🟢 초격차 기술 재투자", f"매출의 {rd_r:.1f}%를 차세대 R&D에 투입해 후발주자 추격을 차단하고 있습니다."
        elif rd_r >= 3.0:
            rd_sig, rd_desc = "🟡 꾸준한 기술 개발", f"매출의 {rd_r:.1f}%를 연구개발에 투자 중입니다."
        else:
            rd_sig, rd_desc = "⚪ 제조·유통·브랜드형", f"R&D 비중 {rd_r:.1f}%로 기술 특허보다 원가·유통망·브랜드가 핵심인 사업입니다."
        comp_rows.append({"참고 지표": "연구개발(R&D)/매출", "수치": f"{rd_r:.1f}%", "신호등": rd_sig, "투자자 핵심 해석": rd_desc})
    else:
        comp_rows.append({"참고 지표": "연구개발(R&D)/매출", "수치": "별도 미공시", "신호등": "⚪ 미공시", "투자자 핵심 해석": "국내 표준 공시 등에서는 R&D 비용이 판관비·제조원가에 합산되어 별도 표기되지 않을 수 있습니다."})

    # 매출 연평균 성장률 (시장 파이 확대 vs 축소 점검)
    rg_cagr = _finite_num(metrics.get("rev_cagr"))
    rg_lbl = "매출 3~4년 연평균 성장(CAGR)"
    if rg_cagr is None:
        rg_cagr = _finite_num(metrics.get("rev_yoy"))
        rg_lbl = "최근 매출 성장률(YoY)"
    if rg_cagr is not None:
        if rg_cagr >= 10.0:
            rg_sig, rg_desc = "🟢 시장 파이 급성장", f"연 {rg_cagr:+.1f}% 성장으로 경쟁사 간 출혈경쟁 없이 동반 성장이 가능한 환경입니다."
        elif rg_cagr >= 2.0:
            rg_sig, rg_desc = "🟡 완만한 성장 유지", f"연 {rg_cagr:+.1f}%로 인플레이션 이상의 안정적 외형 성장을 지키고 있습니다."
        else:
            rg_sig, rg_desc = "🔴 외형 정체 · 축소 주의", f"매출 성장률이 {rg_cagr:+.1f}%로 정체 구간입니다 — 1위 기업이라도 점유율·파이 방어를 확인하세요."
        comp_rows.append({"참고 지표": rg_lbl, "수치": f"{rg_cagr:+.1f}%", "신호등": rg_sig, "투자자 핵심 해석": rg_desc})
    else:
        comp_rows.append({"참고 지표": rg_lbl, "수치": "데이터 미제공", "신호등": "⚪ 미제공", "투자자 핵심 해석": "매출 성장률 시계열 데이터가 부족합니다."})

    return {
        "is_bank": is_bank,
        "is_reit": is_reit,
        "durability_badge": dur_badge,
        "durability_summary": dur_summary,
        "durability_df": pd.DataFrame(dur_rows),
        "quality_df": pd.DataFrame(q_rows),
        "capital_df": pd.DataFrame(cap_rows),
        "fortress_df": pd.DataFrame(fort_rows),
        "valuation_df": pd.DataFrame(val_rows),
        "competition_risk_df": pd.DataFrame(comp_rows),
        "comp_info": comp_info,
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
