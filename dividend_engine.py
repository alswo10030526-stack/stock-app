from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import math
import re

import pandas as pd
import yfinance as yf

from free_data_providers import fetch_naver_kr_full_fallback, fetch_naver_world_fallback


# ─────────────────────────────────────────────────────────────────────────────
# 1. 검증된 대표 배당성장주 · 고배당 · 배당 ETF 카탈로그 (즉시 0ms 표시 + 선택적 실시간 조회)
# ─────────────────────────────────────────────────────────────────────────────
DIVIDEND_CATALOG: dict[str, list[dict]] = {
    "🇺🇸 미국 배당성장주": [
        {"ticker": "SCHD", "name": "슈왑 미국배당 ETF (SCHD)", "style": "배당성장 대표 ETF", "freq": "분기배당", "point": "재무 건전성·10년 연속 배당 미국 우량주 100종목 분산"},
        {"ticker": "VIG", "name": "뱅가드 배당성장 ETF (VIG)", "style": "배당성장 대형 ETF", "freq": "분기배당", "point": "10년 이상 연속 배당 인상한 미국 대형 우량주 분산"},
        {"ticker": "MSFT", "name": "마이크로소프트 (MSFT)", "style": "테크 배당성장", "freq": "분기배당", "point": "20년+ 연속 배당 인상 · 클라우드/AI 기반 초고성장 현금흐름"},
        {"ticker": "AVGO", "name": "브로드컴 (AVGO)", "style": "반도체 배당성장", "freq": "분기배당", "point": "AI 칩 성장과 매년 두 자릿수대 공격적 배당 인상 병행"},
        {"ticker": "KO", "name": "코카콜라 (KO)", "style": "배당킹 (60년+)", "freq": "분기배당", "point": "60년 이상 매년 배당 인상 · 경기 방어력 최상위 글로벌 브랜드"},
        {"ticker": "PEP", "name": "펩시코 (PEP)", "style": "배당킹 (50년+)", "freq": "분기배당", "point": "50년 이상 연속 배당 인상 · 스낵(프리토레이)+음료 안정 현금"},
        {"ticker": "JNJ", "name": "존슨앤존슨 (JNJ)", "style": "배당킹 (60년+)", "freq": "분기배당", "point": "AAA 신용등급 · 60년 이상 연속 배당 인상 헬스케어 대표주"},
        {"ticker": "PG", "name": "프록터앤갬블 (PG)", "style": "배당킹 (65년+)", "freq": "분기배당", "point": "65년+ 연속 배당 인상 · 생필품 가격결정력 기반 불황 방어"},
        {"ticker": "ABBV", "name": "애브비 (ABBV)", "style": "고배당+배당성장", "freq": "분기배당", "point": "50년+ 계보 배당킹 · 제약 수익성 기반 높은 배당률+성장 조화"},
        {"ticker": "HD", "name": "홈디포 (HD)", "style": "우량 배당성장", "freq": "분기배당", "point": "미국 최대 홈임프루브먼트 1위 · 높은 ROIC와 꾸준한 배당 인상"},
        {"ticker": "V", "name": "비자 (V)", "style": "초고속 배당성장", "freq": "분기배당", "point": "초기 배당률은 낮지만 15%+ 고속 배당 인상 · 초강력 결제 해자"},
        {"ticker": "COST", "name": "코스트코 (COST)", "style": "배당성장+특별배당", "freq": "분기배당", "point": "정기 배당 인상 외 수년마다 대규모 현금 특별배당 지급 이력"},
    ],
    "💰 미국 월배당 · 고배당": [
        {"ticker": "O", "name": "리얼티 인컴 (O)", "style": "월배당 리츠 대표", "freq": "월배당", "point": "30년+ 연속 월배당 인상 · 15,000+ 상업부동산 임대 수익"},
        {"ticker": "MAIN", "name": "메인스트리트캐피탈 (MAIN)", "style": "월배당 BDC 대표", "freq": "월배당", "point": "미국 우량 중소기업 대출 BDC · 정기 월배당 + 분기 특별배당"},
        {"ticker": "JEPI", "name": "JP모건 배당프리미엄 (JEPI)", "style": "월배당 커버드콜 ETF", "freq": "월배당", "point": "S&P500 저변동성 주식+옵션 프리미엄으로 높은 월 분배금 추구"},
        {"ticker": "JEPQ", "name": "JP모건 나스닥배당 (JEPQ)", "style": "월배당 커버드콜 ETF", "freq": "월배당", "point": "나스닥100 기반 월 분배금 ETF (상승장 원금 상방은 일부 제한)"},
        {"ticker": "MO", "name": "알트리아 그룹 (MO)", "style": "초고배당 배당킹", "freq": "분기배당", "point": "55년+ 배당 인상 · 높은 현금배당(연초 매출 축소는 지속 점검)"},
        {"ticker": "PM", "name": "필립모리스 (PM)", "style": "고배당+아이코스 성장", "freq": "분기배당", "point": "글로벌 가열식 전자담배(IQOS) 1위 · 고배당과 외형 성장 병행"},
        {"ticker": "BTI", "name": "브리티시아메리칸토바코 (BTI)", "style": "초고배당 가치주", "freq": "분기배당", "point": "글로벌 담배 2위권 · 잉여현금흐름 기반 높은 배당수익률"},
        {"ticker": "VZ", "name": "버라이즌 (VZ)", "style": "미국 통신 고배당", "freq": "분기배당", "point": "미국 1위 무선통신 기반 6%+ 고배당 (부채·성장률 점검 필요)"},
        {"ticker": "CVX", "name": "셰브론 (CVX)", "style": "에너지 배당귀족", "freq": "분기배당", "point": "35년+ 연속 배당 인상 · 유가 변동에도 탄탄한 재무 방어력"},
        {"ticker": "XOM", "name": "엑슨모빌 (XOM)", "style": "에너지 배당귀족", "freq": "분기배당", "point": "40년+ 연속 배당 인상 · 글로벌 최대 민영 에너지 기업"},
    ],
    "🇰🇷 한국 배당성장 · 고배당": [
        {"ticker": "105560.KS", "name": "KB금융", "style": "밸류업 분기배당 1위", "freq": "분기배당", "point": "국내 리딩 금융지주 · 분기 균등배당 + 대규모 자사주 매입·소각"},
        {"ticker": "055550.KS", "name": "신한지주", "style": "밸류업 분기배당", "freq": "분기배당", "point": "국내 4대 금융 2위권 · 분기배당 정착 및 총주주환원율 확대"},
        {"ticker": "086790.KS", "name": "하나금융지주", "style": "밸류업 고배당", "freq": "분기배당", "point": "높은 배당수익률 + 분기배당·자사주 소각으로 주주환원 강화"},
        {"ticker": "138040.KS", "name": "메리츠금융지주", "style": "초적극 주주환원", "freq": "연배당+자사주", "point": "연결 순이익 50% 이상 자사주 소각·배당 환원 정책 선도"},
        {"ticker": "000810.KS", "name": "삼성화재", "style": "손해보험 배당성장", "freq": "연배당", "point": "국내 1위 손해보험 · 높은 자본비율(K-ICS) 기반 꾸준한 배당 확대"},
        {"ticker": "033780.KS", "name": "KT&G", "style": "한국 대표 고배당", "freq": "반기배당", "point": "국내 대표 현금창출 배당주 · 중장기 배당 하한선+자사주 소각"},
        {"ticker": "017670.KS", "name": "SK텔레콤", "style": "통신 분기 고배당", "freq": "분기배당", "point": "국내 무선통신 1위 과점 현금흐름 기반 안정적 분기배당"},
        {"ticker": "030200.KS", "name": "KT", "style": "통신 분기배당 성장", "freq": "분기배당", "point": "유무선 인프라 과점 · 분기배당 도입 및 주주환원 확대 추세"},
        {"ticker": "088980.KS", "name": "맥쿼리인프라", "style": "인프라 반기 고배당", "freq": "반기배당", "point": "유료도로·항만·도시가스 등 국내 핵심 인프라 펀드 분배금"},
        {"ticker": "005380.KS", "name": "현대차", "style": "제조 분기배당 밸류업", "freq": "분기배당", "point": "분기배당 정착 + 최소 배당금 정책·자사주 매입으로 환원 강화"},
    ],
}


def _finite_num(val) -> float | None:
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        fv = float(val)
        return fv if math.isfinite(fv) else None
    except Exception:
        return None


def _fmt_dps(val: float | None, ccy: str) -> str:
    fv = _finite_num(val)
    if fv is None:
        return "-"
    c = (ccy or "USD").upper()
    if c == "KRW":
        return f"{fv:,.0f}원"
    if c == "USD":
        return f"${fv:,.2f}" if fv >= 0.1 else f"${fv:,.4f}"
    return f"{fv:,.2f} {c}"


def _extract_cash_dividends_paid(cf: pd.DataFrame | None) -> float | None:
    if cf is None or not isinstance(cf, pd.DataFrame) or cf.empty:
        return None
    idx_map = {str(i).strip().lower(): i for i in cf.index}
    for cand in ("cash dividends paid", "common stock dividend paid", "payment of dividends"):
        if cand in idx_map:
            row = cf.loc[idx_map[cand]]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            cols = sorted(row.index, key=lambda c: str(c)[:10])
            for col in reversed(cols):
                fv = _finite_num(row[col])
                if fv is not None and fv != 0:
                    return abs(fv)
    return None


def _detect_frequency_and_months(divs: pd.Series) -> tuple[int, str, str]:
    """실제 배당 지급 이력에서 연간 지급 횟수(1/2/4/12)와 대표 배당월 추정"""
    if divs is None or not isinstance(divs, pd.Series) or divs.empty:
        return 0, "무배당 / 미확인", "-"

    s = pd.to_numeric(divs, errors="coerce").dropna()
    s = s[s > 0].sort_index()
    if s.empty:
        return 0, "무배당 / 미확인", "-"

    try:
        idx_naive = pd.to_datetime(s.index).tz_localize(None)
    except Exception:
        idx_naive = pd.to_datetime(s.index)
    s_clean = pd.Series(s.values, index=idx_naive)

    # 최근 3개 완료연도 또는 전체 이력 중앙값 지급 횟수
    cur_yr = datetime.now().year
    yr_counts = s_clean.groupby(s_clean.index.year).count()
    full_counts = yr_counts[yr_counts.index < cur_yr].tail(3)
    if not full_counts.empty:
        med_cnt = int(round(float(full_counts.median())))
    else:
        med_cnt = int(yr_counts.iloc[-1])

    cutoff_1y = pd.Timestamp.now() - pd.Timedelta(days=370)
    cnt_12m = int((s_clean.index >= cutoff_1y).sum())
    eff_cnt = cnt_12m if (cnt_12m >= 10 or (med_cnt <= 1 and cnt_12m > 1)) else med_cnt

    if eff_cnt >= 10:
        return 12, "월배당 (연 12회)", "매월 지급"
    if eff_cnt >= 3:
        # 최근 2년 지급월 상위 4개 추출
        recent = s_clean.tail(8)
        m_counts = recent.index.month.value_counts()
        top_m = sorted(int(m) for m in m_counts.head(4).index)
        m_str = "·".join(f"{m}월" for m in top_m) if top_m else "분기별"
        return 4, "분기배당 (연 4회)", m_str
    if eff_cnt == 2:
        recent = s_clean.tail(4)
        top_m = sorted(int(m) for m in recent.index.month.value_counts().head(2).index)
        m_str = "·".join(f"{m}월" for m in top_m) if top_m else "반기별"
        return 2, "반기배당 (연 2회)", m_str
    recent = s_clean.tail(3)
    top_m = sorted(int(m) for m in recent.index.month.value_counts().head(1).index)
    m_str = f"{top_m[0]}월경" if top_m else "연 1회"
    return 1, "연배당 (연 1회)", m_str


def _filter_special_dividend_spikes(s_clean: pd.Series, freq_n: int) -> tuple[pd.Series, set[int]]:
    """분기·월배당 종목의 1회성 특별배당(중앙값의 3.5배 초과)을 분리해 CAGR·배당률 왜곡을 방지."""
    if s_clean is None or not isinstance(s_clean, pd.Series) or s_clean.empty or freq_n < 4 or len(s_clean) < 6:
        return s_clean, set()
    med_val = float(s_clean.tail(12).median())
    if med_val <= 0 or not math.isfinite(med_val):
        return s_clean, set()
    is_special = s_clean > (med_val * 3.5)
    if not bool(is_special.any()):
        return s_clean, set()
    reg_s = s_clean[~is_special]
    if reg_s.empty:
        return s_clean, set()
    special_years = set(int(y) for y in s_clean[is_special].index.year.unique())
    return reg_s, special_years


def _build_normalized_annual_dps(divs: pd.Series, freq_n: int) -> tuple[pd.DataFrame, list[tuple[int, float]]]:
    """
    연도별 배당금 테이블 생성 + 배당기준일 이월/연도 미완결/1회성 특별배당 왜곡을 제거한 정규화 연간 DPS 시계열 반환.
    - MO(올해 3회만 지급), O(11회/13회/11회 경계 이동), 한국 KT&G/금융주(결산배당 익년 이월),
      COST(정기배당 외 1회성 특별배당)에서 거짓 감배·폭증 오판이 발생하지 않도록 방어합니다.
    """
    if divs is None or not isinstance(divs, pd.Series) or divs.empty:
        return pd.DataFrame(), []

    s = pd.to_numeric(divs, errors="coerce").dropna()
    s = s[s > 0].sort_index()
    if s.empty:
        return pd.DataFrame(), []

    try:
        idx_naive = pd.to_datetime(s.index).tz_localize(None)
    except Exception:
        idx_naive = pd.to_datetime(s.index)
    s_clean = pd.Series(s.values, index=idx_naive)
    reg_s, special_years = _filter_special_dividend_spikes(s_clean, freq_n)

    cur_yr = datetime.now().year
    cur_month = datetime.now().month
    grouped_raw = s_clean.groupby(s_clean.index.year).agg(["sum", "count", "mean"])
    grouped_reg = reg_s.groupby(reg_s.index.year).agg(["sum", "count", "mean"])
    years_all = sorted(int(y) for y in grouped_raw.index)
    years_reg = sorted(int(y) for y in grouped_reg.index)

    # 정규화 시계열 (CAGR 및 연속 인상 연수 산출용):
    # - 1회성 특별배당이 제거된 정기 배당(reg_s) 기준으로 산출
    # - 현재 연도가 미완결(지급 횟수 < freq_n 또는 12월 이전)이면 CAGR/연속인상 집계에서 제외해 거짓 감배 방지
    # - 과거 연도라도 배당락일 경계 이동(예: O 11/13회, 한국 결산배당 이월 1회/3회)이 있으면 회당 평균 * freq_n으로 정규화
    norm_series: list[tuple[int, float]] = []
    for y in years_reg:
        raw_sum = float(grouped_reg.loc[y, "sum"])
        cnt = int(grouped_reg.loc[y, "count"])
        mean_pay = float(grouped_reg.loc[y, "mean"])
        if raw_sum <= 0:
            continue
        is_partial_cur = (y == cur_yr) and ((freq_n >= 2 and cnt < freq_n) or (cur_month < 12 and cnt < freq_n))
        if is_partial_cur:
            continue
        if freq_n >= 4 and abs(cnt - freq_n) == 1:
            # 월배당 11/13회, 분기배당 3/5회 등 배당락일 연말 경계 이동 보정
            norm_val = mean_pay * freq_n
        elif freq_n >= 2 and cnt < freq_n and (y + 1 in grouped_reg.index and int(grouped_reg.loc[y + 1, "count"]) > freq_n):
            # 한국 배당절차 선진화 등 결산배당 익년 이월 보정
            norm_val = mean_pay * freq_n
        elif freq_n >= 2 and cnt > freq_n and (y - 1 in grouped_reg.index and int(grouped_reg.loc[y - 1, "count"]) < freq_n):
            norm_val = mean_pay * freq_n
        else:
            norm_val = raw_sum
        norm_series.append((y, norm_val))

    # 차트·표용 최근 10개년 실제 달력 연도 합계
    recent_yrs = years_all[-10:]
    rows = []
    prev_sum = None
    for y in recent_yrs:
        raw_sum = float(grouped_raw.loc[y, "sum"])
        cnt = int(grouped_raw.loc[y, "count"])
        reg_cnt = int(grouped_reg.loc[y, "count"]) if y in grouped_reg.index else cnt
        note_parts = []
        is_partial = (y == cur_yr and freq_n >= 2 and reg_cnt < freq_n)
        if is_partial:
            note_parts.append(f"올해 진행중 ({reg_cnt}/{freq_n}회)")
        elif y in special_years:
            note_parts.append("특별배당 포함")
        elif freq_n >= 2 and cnt != freq_n:
            note_parts.append(f"지급일 이동 ({cnt}회)")
        note = " · ".join(note_parts)
        yoy_pct = None
        if prev_sum is not None and prev_sum > 0 and not is_partial:
            yoy_pct = ((raw_sum - prev_sum) / prev_sum) * 100.0
        rows.append({
            "연도": str(y),
            "연간배당금_숫자": round(raw_sum, 4),
            "지급횟수": f"{cnt}회",
            "전년대비(%)": round(yoy_pct, 1) if yoy_pct is not None else None,
            "비고": note or "정상",
        })
        if not is_partial:
            prev_sum = raw_sum

    return pd.DataFrame(rows), norm_series


def analyze_dividend_profile(
    ticker: str,
    metrics: dict,
    info: dict,
    divs: pd.Series | None,
    cashflow: pd.DataFrame | None = None,
    financials: pd.DataFrame | None = None,
    sector: str = "",
    industry: str = "",
) -> dict:
    """
    검색 종목의 배당·배당성장·안전성 정밀 진단 (추가 API 호출 0회, NaN/Inf/None 완전 안전 처리).
    """
    ccy = (metrics.get("currency") or info.get("currency") or "USD").upper()
    price = _finite_num(metrics.get("price"))
    div_yield = _finite_num(metrics.get("div_yield_pct"))
    if div_yield is not None and div_yield < 0:
        div_yield = 0.0

    si = f"{sector} {industry}".lower()
    quote_type = str(info.get("quoteType") or "").upper()
    is_etf = (quote_type == "ETF") or (
        (financials is None or (isinstance(financials, pd.DataFrame) and financials.empty))
        and (cashflow is None or (isinstance(cashflow, pd.DataFrame) and cashflow.empty))
        and bool(ticker and ticker.upper() in ("SCHD", "VIG", "JEPI", "JEPQ", "DGRO", "VYM", "HDV", "SPYD", "SPY", "QQQ"))
    )
    has_gm_opm = (_finite_num(metrics.get("ttm_gm")) is not None) or (_finite_num(metrics.get("ttm_opm")) is not None)
    is_bank = (not is_etf) and (
        any(k in si for k in ("bank", "insurance", "은행", "보험", "증권"))
        or (("financial" in si or "금융" in si) and not has_gm_opm)
    )
    is_reit = (not is_etf) and any(k in si for k in ("reit", "real estate", "리츠", "부동산"))

    freq_n, freq_label, pay_months = _detect_frequency_and_months(divs)
    annual_df, norm_series = _build_normalized_annual_dps(divs, freq_n)

    # 최근 12개월 실제 주당 배당금 (1회성 특별배당이 포함된 경우 정기 배당 기준으로 왜곡 방지)
    ttm_dps = None
    has_recent_special = False
    if divs is not None and isinstance(divs, pd.Series) and not divs.empty:
        s_pos = pd.to_numeric(divs, errors="coerce").dropna()
        s_pos = s_pos[s_pos > 0].sort_index()
        if not s_pos.empty:
            try:
                idx_naive_d = pd.to_datetime(s_pos.index).tz_localize(None)
            except Exception:
                idx_naive_d = pd.to_datetime(s_pos.index)
            s_naive = pd.Series(s_pos.values, index=idx_naive_d)
            reg_s, _ = _filter_special_dividend_spikes(s_naive, max(freq_n, 1))
            cutoff = pd.Timestamp.now() - pd.Timedelta(days=366)
            s_12 = s_naive[s_naive.index >= cutoff]
            r_12 = reg_s[reg_s.index >= cutoff]
            if len(s_12) > len(r_12):
                has_recent_special = True
                dr_reg = _finite_num(info.get("dividendRate"))
                if dr_reg is not None and dr_reg > 0:
                    ttm_dps = dr_reg
                elif not r_12.empty:
                    ttm_dps = float(r_12.sum())
                if ttm_dps is not None and price and price > 0:
                    div_yield = round((ttm_dps / price) * 100.0, 2)
            elif not s_12.empty:
                d12 = float(s_12.sum())
                if d12 > 0:
                    ttm_dps = d12
    if ttm_dps is None:
        dr = _finite_num(info.get("dividendRate"))
        if dr is not None and dr > 0:
            ttm_dps = dr
    if ttm_dps is None and div_yield and div_yield > 0 and price and price > 0:
        ttm_dps = price * (div_yield / 100.0)

    has_dividend = bool((div_yield is not None and div_yield > 0.02) or (ttm_dps is not None and ttm_dps > 0))

    # 5년 / 3년 배당성장률 (CAGR)
    div_cagr_5y = None
    div_cagr_3y = None
    if has_dividend:
        if len(norm_series) >= 6:
            y_end, v_end = norm_series[-1]
            y_start, v_start = norm_series[-6]
            span = max(y_end - y_start, 1)
            if v_start > 0 and v_end > 0:
                cagr = ((v_end / v_start) ** (1.0 / span) - 1.0) * 100.0
                if -80.0 <= cagr <= 150.0:
                    div_cagr_5y = round(cagr, 1)
        if len(norm_series) >= 4:
            y_end, v_end = norm_series[-1]
            y_start, v_start = norm_series[-4]
            span = max(y_end - y_start, 1)
            if v_start > 0 and v_end > 0:
                cagr3 = ((v_end / v_start) ** (1.0 / span) - 1.0) * 100.0
                if -80.0 <= cagr3 <= 150.0:
                    div_cagr_3y = round(cagr3, 1)
    eff_cagr = div_cagr_5y if div_cagr_5y is not None else div_cagr_3y

    # 연속 배당 지급 연수 & 연속 배당 인상(동결 포함 유지) 연수
    streak_paid = 0
    streak_inc = 0
    if has_dividend and norm_series:
        streak_paid = 1
        for i in range(len(norm_series) - 1, 0, -1):
            if norm_series[i][0] - norm_series[i - 1][0] == 1 and norm_series[i - 1][1] > 0:
                streak_paid += 1
            else:
                break
        for i in range(len(norm_series) - 1, 0, -1):
            y_cur, v_cur = norm_series[i]
            y_prv, v_prv = norm_series[i - 1]
            # -1.5% 이내 미세 반올림/환율 오차 허용
            if y_cur - y_prv == 1 and v_prv > 0 and v_cur >= v_prv * 0.985:
                streak_inc += 1
            else:
                break

    # 5년 평균 배당수익률 (Yahoo는 보통 % 단위 예: 2.8, 드물게 소수 0.028일 수 있음)
    five_yr_avg = _finite_num(info.get("fiveYearAvgDividendYield"))
    if five_yr_avg is not None:
        if 0 < five_yr_avg < 0.25 and div_yield is not None and div_yield > 0.8:
            five_yr_avg = five_yr_avg * 100.0
        if not (0.0 < five_yr_avg <= 25.0):
            five_yr_avg = None

    # FCF 배당성향 & 순이익 배당성향
    cash_div_paid = _extract_cash_dividends_paid(cashflow)
    ttm_fcf = _finite_num(metrics.get("ttm_fcf"))
    ttm_ni = _finite_num(metrics.get("ttm_ni"))
    fcf_payout = None
    if cash_div_paid is not None and ttm_fcf is not None and ttm_fcf > 0:
        fp = (cash_div_paid / ttm_fcf) * 100.0
        if 0.0 <= fp <= 500.0:
            fcf_payout = round(fp, 1)

    ni_payout = None
    if cash_div_paid is not None and ttm_ni is not None and ttm_ni > 0:
        np_v = (cash_div_paid / ttm_ni) * 100.0
        if 0.0 <= np_v <= 500.0:
            ni_payout = round(np_v, 1)
    if ni_payout is None:
        pr_info = _finite_num(info.get("payoutRatio"))
        if pr_info is not None and 0.0 < pr_info <= 5.0:
            ni_payout = round(pr_info * 100.0, 1)

    # 차우더 지수 (Chowder Rule = 현재 배당수익률 + 5년 배당성장률)
    chowder = round(div_yield + eff_cagr, 1) if (div_yield is not None and eff_cagr is not None) else None

    # 최근 8회 지급 이력 테이블
    recent_rows = []
    if divs is not None and isinstance(divs, pd.Series) and not divs.empty:
        s_pos = pd.to_numeric(divs, errors="coerce").dropna()
        s_pos = s_pos[s_pos > 0].sort_index().tail(8)
        for dt_idx, val in reversed(list(s_pos.items())):
            dt_str = str(dt_idx)[:10]
            recent_rows.append({
                "배당락일": dt_str,
                "주당 배당금": _fmt_dps(float(val), ccy),
            })
    recent_df = pd.DataFrame(recent_rows)

    # 배당 안전성(배당 컷 방어) 4대 점검표
    safety_rows = []
    if is_etf:
        safety_rows.append({
            "안전성 점검 항목": "FCF 배당성향",
            "수치": "ETF 분산 구조",
            "신호등": "⚪ ETF 특성",
            "쉬운 풀이 (배당 컷 방어)": "배당 ETF는 수십~100개 우량주에 분산 투자해 개별 기업 1곳의 감배 위험을 크게 낮춥니다.",
        })
        safety_rows.append({
            "안전성 점검 항목": "순이익 배당성향",
            "수치": "ETF 분산 구조",
            "신호등": "⚪ ETF 특성",
            "쉬운 풀이 (배당 컷 방어)": "개별 재무제표 대신 과거 연도별 분배금 증가 추이와 추종 지수 전략으로 안정성을 확인하세요.",
        })
    else:
        # 1) FCF 배당성향
        if is_bank:
            safety_rows.append({
                "안전성 점검 항목": "FCF 배당성향",
                "수치": "금융업 제외",
                "신호등": "⚪ 업종 특성",
                "쉬운 풀이 (배당 컷 방어)": "은행·금융은 예금·대출 변동이 현금흐름에 섞이므로 아래 순이익 배당성향과 총주주환원율로 확인합니다.",
            })
        elif fcf_payout is not None:
            if fcf_payout <= 60.0:
                sig, desc = "🟢 매우 안전", f"실제 남는 현금(FCF)의 {fcf_payout:.1f}%만 배당해 불황에도 배당 삭감 위험이 매우 낮습니다."
            elif fcf_payout <= 85.0:
                sig, desc = "🟡 양호 · 적정", f"FCF의 {fcf_payout:.1f}%를 배당에 쓰며 안정적으로 감당 가능한 수준입니다."
            else:
                sig, desc = "🔴 배당 여력 빠듯", f"FCF의 {fcf_payout:.1f}%를 배당에 써 현금흐름이 둔화되면 배당 인상 정체·감배 위험이 있습니다."
            safety_rows.append({"안전성 점검 항목": "FCF 배당성향 (현금배당/FCF)", "수치": f"{fcf_payout:.1f}%", "신호등": sig, "쉬운 풀이 (배당 컷 방어)": desc})
        elif has_dividend and ttm_fcf is not None and ttm_fcf <= 0:
            safety_rows.append({
                "안전성 점검 항목": "FCF 배당성향 (현금배당/FCF)",
                "수치": "FCF 적자 구간",
                "신호등": "🔴 현금흐름 주의",
                "쉬운 풀이 (배당 컷 방어)": "최근 12개월 FCF가 적자라 차입금이나 보유 현금으로 배당을 유지하는지 확인이 필요합니다.",
            })
        else:
            safety_rows.append({
                "안전성 점검 항목": "FCF 배당성향 (현금배당/FCF)",
                "수치": "무배당 / 미제공" if not has_dividend else "데이터 미제공",
                "신호등": "⚪ 미제공",
                "쉬운 풀이 (배당 컷 방어)": "무료 현금흐름표에 현금배당 총액 또는 FCF 항목이 분리되지 않았습니다.",
            })

        # 2) 순이익 배당성향
        if is_reit:
            safety_rows.append({
                "안전성 점검 항목": "순이익 배당성향",
                "수치": f"{ni_payout:.1f}%" if ni_payout is not None else "리츠 특성",
                "신호등": "⚪ 리츠 특성",
                "쉬운 풀이 (배당 컷 방어)": "리츠(REIT)는 법적으로 이익의 90%+를 배당하며 감가상각 때문에 순이익 배당성향이 100%를 넘기 쉬워 FCF로 봅니다.",
            })
        elif ni_payout is not None:
            if ni_payout <= 55.0:
                sig, desc = "🟢 여유 충분", f"순이익의 {ni_payout:.1f}%만 배당하고 나머지는 사업 재투자·예비비로 쌓고 있습니다."
            elif ni_payout <= 80.0:
                sig, desc = "🟡 보통 · 고배당형", f"순이익의 {ni_payout:.1f}%를 배당하는 주주환원 중심 구간입니다."
            else:
                sig, desc = "🔴 배당성향 과다 주의", f"순이익의 {ni_payout:.1f}% 이상을 배당해 이익 감소 시 배당 유지 부담이 커집니다."
            safety_rows.append({"안전성 점검 항목": "순이익 배당성향 (Payout)", "수치": f"{ni_payout:.1f}%", "신호등": sig, "쉬운 풀이 (배당 컷 방어)": desc})
        else:
            safety_rows.append({
                "안전성 점검 항목": "순이익 배당성향 (Payout)",
                "수치": "무배당 / 미제공" if not has_dividend else "데이터 미제공",
                "신호등": "⚪ 미제공",
                "쉬운 풀이 (배당 컷 방어)": "최근 순이익 대비 배당성향 공시 항목이 비어 있습니다.",
            })

    # 3) 총주주환원율 (배당 + 자사주매입)
    tsy = _finite_num(metrics.get("shareholder_yield_pct"))
    bb_y = _finite_num(metrics.get("buyback_yield_pct"))
    if tsy is not None and tsy > 0:
        bb_note = f" (자사주 매입 {bb_y:+.2f}% 포함)" if (bb_y is not None and bb_y > 0) else ""
        if tsy >= 4.5:
            t_sig, t_desc = "🟢 적극 주주환원", f"현금배당과 자사주 소각·매입을 합쳐 연 {tsy:.2f}%를 주주에게 돌려줍니다{bb_note}."
        elif tsy >= 2.0:
            t_sig, t_desc = "🟡 양호한 환원", f"총주주환원율 연 {tsy:.2f}% 수준입니다{bb_note}."
        else:
            t_sig, t_desc = "🟡 재투자 중심", f"총주주환원율 {tsy:.2f}%로 현금배당보다 본업 성장 재투자 비중이 큽니다."
        safety_rows.append({"안전성 점검 항목": "총주주환원율 (배당+자사주)", "수치": f"{tsy:.2f}%", "신호등": t_sig, "쉬운 풀이 (배당 컷 방어)": t_desc})
    else:
        safety_rows.append({
            "안전성 점검 항목": "총주주환원율 (배당+자사주)",
            "수치": "0.0% / 미제공",
            "신호등": "⚪ 참고",
            "쉬운 풀이 (배당 컷 방어)": "배당·자사주 매입 이력이 없거나 무료 API에 미공시 상태입니다.",
        })

    # 4) 차우더 지수 (Chowder Rule = 현재 배당률 + 5년 배당성장률)
    if chowder is not None and has_dividend:
        target_ch = 12.0 if (div_yield or 0) >= 3.0 else 15.0
        if chowder >= target_ch:
            ch_sig = "🟢 배당성장 합격"
            ch_desc = f"배당률({div_yield:.1f}%)+성장률({eff_cagr:+.1f}%) = {chowder:.1f}점으로 기준({target_ch:.0f}점)을 충족합니다."
        elif chowder >= 8.0:
            ch_sig = "🟡 보통 수준"
            ch_desc = f"합산 {chowder:.1f}점으로 안정적이나 고속 배당성장 기준({target_ch:.0f}점)에는 다소 못 미칩니다."
        else:
            ch_sig = "🔴 배당성장 둔화"
            ch_desc = f"합산 {chowder:.1f}점으로 물가상승률 대비 배당 성장 탄력이 약한 편입니다."
        safety_rows.append({"안전성 점검 항목": "차우더 지수 (배당률+성장률)", "수치": f"{chowder:.1f}점", "신호등": ch_sig, "쉬운 풀이 (배당 컷 방어)": ch_desc})
    else:
        safety_rows.append({
            "안전성 점검 항목": "차우더 지수 (배당률+성장률)",
            "수치": "산출 불가",
            "신호등": "⚪ 미제공",
            "쉬운 풀이 (배당 컷 방어)": "3년 이상 배당 성장 이력이 있어야 배당률+성장률 합산 점수를 계산합니다.",
        })

    # ── 종합 배당 매력 점수 (0~100) & 배당 유형 자동 분류 ────────────────────
    if not has_dividend:
        score = 0
        cat_badge = "🚀 무배당 · 성장 재투자주"
        cat_summary = "현금배당을 지급하지 않거나 극소량만 지급하며, 벌어들인 이익을 전액 사업 성장·재투자에 투입하는 유형입니다."
    else:
        pts = 0.0
        # 1) 배당수익률 (최대 25점)
        dy = div_yield or 0.0
        if dy >= 8.5:
            # 초고배당은 배당 함정 리스크 경계로 만점 대신 보수 캡
            pts += 18.0
        elif dy >= 3.0:
            pts += 20.0 + min((dy - 3.0) / 3.0, 1.0) * 5.0
        else:
            pts += min(dy / 3.0, 1.0) * 20.0

        # 2) 배당성장률 CAGR (최대 25점)
        if eff_cagr is not None:
            pts += min(max((eff_cagr - 0.0) / 10.0, 0.0), 1.0) * 25.0
        else:
            pts += 8.0

        # 3) 연속 배당 인상·유지 연수 (최대 25점)
        pts += min(streak_inc / 10.0, 1.0) * 18.0 + min(streak_paid / 10.0, 1.0) * 7.0

        # 4) 배당 안전성 (최대 25점)
        if is_etf:
            pts += 21.0
        elif is_bank:
            if ni_payout is not None and 15.0 <= ni_payout <= 60.0:
                pts += 22.0
            elif ni_payout is not None and ni_payout <= 80.0:
                pts += 15.0
            else:
                pts += 14.0
        else:
            if fcf_payout is not None:
                if fcf_payout <= 60.0:
                    pts += 25.0
                elif fcf_payout <= 80.0:
                    pts += 19.0
                elif fcf_payout <= 100.0:
                    pts += 11.0
                else:
                    pts += 4.0
            elif ni_payout is not None and not is_reit:
                pts += 20.0 if ni_payout <= 60.0 else (13.0 if ni_payout <= 85.0 else 5.0)
            else:
                pts += 14.0

        score = int(round(min(max(pts, 0.0), 100.0)))

        # 배당 유형 분류
        is_trap = (
            (dy >= 6.0 and fcf_payout is not None and fcf_payout > 100.0 and not is_bank)
            or (dy >= 5.0 and eff_cagr is not None and eff_cagr < -3.0)
        )
        if is_trap:
            cat_badge = "⚠️ 고배당 함정 점검 필요 (감배·배당여력 주의)"
            cat_summary = f"표면 배당률은 {dy:.1f}%로 높지만 현금흐름 배당여력 또는 배당 추세가 흔들려 배당 삭감 위험을 반드시 확인해야 합니다."
        elif dy >= 2.0 and (eff_cagr or 0) >= 5.0 and streak_inc >= 5:
            cat_badge = "👑 핵심 배당성장주 (배당률 + 성장성 균형)"
            cat_summary = f"연 {dy:.2f}% 배당과 연평균 {eff_cagr:+.1f}% 배당 성장을 동시에 이어가며 장기 복리 현금흐름에 최적화된 종목입니다."
        elif (eff_cagr or 0) >= 7.0 and streak_inc >= 4:
            cat_badge = "🌱 고속 배당성장주 (미래 고배당 후보)"
            cat_summary = f"현재 배당률({dy:.2f}%)은 낮아 보이지만 매년 {eff_cagr:+.1f}% 속도로 배당을 키워 장기 보유 시 원금 대비 배당률이 빠르게 상승합니다."
        elif dy >= 4.0:
            cat_badge = "💰 고배당 인컴주 (현금흐름 중심)"
            cat_summary = f"연 {dy:.2f}%의 높은 현금배당을 매 분기/매월 수령하는 인컴형 종목입니다. 원금 방어와 배당성향을 함께 지켜보세요."
        else:
            cat_badge = "⚖️ 일반 배당주 (시세차익 + 보조 배당)"
            cat_summary = f"연 {dy:.2f}%의 보조 배당을 지급하며 배당 단독보다는 본업 성장과 주가 매력을 함께 보는 종목입니다."

    # 5년 평균 배당수익률 대비 매력도 해석
    avg5_note = "5년 평균 배당률 미제공"
    if five_yr_avg is not None and div_yield is not None and has_dividend:
        diff_5y = div_yield - five_yr_avg
        if diff_5y >= 0.4:
            avg5_note = f"5년 평균({five_yr_avg:.2f}%)보다 +{diff_5y:.2f}%p 높음 (배당 기준 저평가 구간)"
        elif diff_5y <= -0.4:
            avg5_note = f"5년 평균({five_yr_avg:.2f}%)보다 {diff_5y:.2f}%p 낮음 (주가 상승 반영)"
        else:
            avg5_note = f"5년 평균({five_yr_avg:.2f}%) 부근"

    return {
        "has_dividend": has_dividend,
        "is_etf": is_etf,
        "is_bank": is_bank,
        "is_reit": is_reit,
        "currency": ccy,
        "score": score,
        "category_badge": cat_badge,
        "category_summary": cat_summary,
        "div_yield_pct": div_yield,
        "five_yr_avg_yield": five_yr_avg,
        "avg5_note": avg5_note,
        "ttm_dps": ttm_dps,
        "ttm_dps_fmt": _fmt_dps(ttm_dps, ccy),
        "div_cagr_5y": div_cagr_5y,
        "div_cagr_3y": div_cagr_3y,
        "eff_cagr": eff_cagr,
        "streak_inc": streak_inc,
        "streak_paid": streak_paid,
        "freq_n": freq_n,
        "freq_label": freq_label,
        "pay_months": pay_months,
        "fcf_payout": fcf_payout,
        "ni_payout": ni_payout,
        "chowder": chowder,
        "annual_df": annual_df,
        "recent_df": recent_df,
        "safety_df": pd.DataFrame(safety_rows),
    }


def simulate_dividend_growth(
    invest_manwon: float,
    div_yield_pct: float,
    div_cagr_pct: float | None,
    after_tax: bool = True,
) -> dict:
    """
    내 투자금(만 원) 기준 1년차 · 5년차 · 10년차 예상 배당금 및 원금 대비 배당률(YOC) 시뮬레이션.
    - 과장 투영 방지를 위해 배당 성장률 가정은 보수적으로 0% ~ 12% 범위로 캡 처리합니다.
    """
    inv = max(float(invest_manwon or 0.0), 10.0)
    dy = max(float(div_yield_pct or 0.0), 0.0)
    raw_g = float(div_cagr_pct) if (_finite_num(div_cagr_pct) is not None) else 0.0
    used_g = min(max(raw_g, 0.0), 12.0)
    was_capped = raw_g > 12.0
    tax_mult = 0.846 if after_tax else 1.0  # 배당소득세 15.4% 반영 옵션

    rows = []
    cum_total = 0.0
    for yr in range(1, 11):
        yoc_gross = dy * ((1.0 + used_g / 100.0) ** (yr - 1))
        yoc_eff = yoc_gross * tax_mult
        ann_div = inv * (yoc_eff / 100.0)
        cum_total += ann_div
        rows.append({
            "연차": f"{yr}년차",
            "연차_숫자": yr,
            "예상 연간 배당금(만 원)": round(ann_div, 1),
            "월 환산(만 원)": round(ann_div / 12.0, 2),
            "원금 대비 배당률(YOC %)": round(yoc_eff, 2),
        })

    proj_df = pd.DataFrame(rows)
    return {
        "invest_manwon": inv,
        "used_growth_pct": round(used_g, 1),
        "was_capped": was_capped,
        "after_tax": after_tax,
        "y1_annual": rows[0]["예상 연간 배당금(만 원)"],
        "y1_monthly": rows[0]["월 환산(만 원)"],
        "y5_annual": rows[4]["예상 연간 배당금(만 원)"],
        "y5_yoc": rows[4]["원금 대비 배당률(YOC %)"],
        "y10_annual": rows[9]["예상 연간 배당금(만 원)"],
        "y10_yoc": rows[9]["원금 대비 배당률(YOC %)"],
        "cum_10y": round(cum_total, 1),
        "proj_df": proj_df,
    }


def _fetch_one_catalog_item(item: dict) -> dict:
    tk = item["ticker"]
    price = None
    ccy = "KRW" if re.fullmatch(r"\d{6}\.(KS|KQ)", tk.upper()) else "USD"
    div_yield = None
    cagr_5y = None
    ret_1y = None

    # 1순위: Yahoo Finance (주가 + 5년 배당 이력 + 1년 수익률)
    try:
        stock = yf.Ticker(tk)
        hist = stock.history(period="1y")
        if isinstance(hist, pd.DataFrame) and not hist.empty and "Close" in hist.columns:
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if not closes.empty:
                price = float(closes.iloc[-1])
                if len(closes) >= 20 and float(closes.iloc[0]) > 0:
                    ret_1y = round(((price / float(closes.iloc[0])) - 1.0) * 100.0, 1)
        divs = stock.dividends
        if isinstance(divs, pd.Series) and not divs.empty:
            s_pos = pd.to_numeric(divs, errors="coerce").dropna()
            s_pos = s_pos[s_pos > 0].sort_index()
            if not s_pos.empty and price and price > 0:
                cutoff = pd.Timestamp.now(tz=s_pos.index.tz) - pd.Timedelta(days=366)
                d12 = float(s_pos[s_pos.index >= cutoff].sum())
                if d12 > 0:
                    div_yield = round((d12 / price) * 100.0, 2)
            freq_n, _, _ = _detect_frequency_and_months(s_pos)
            _, norm_s = _build_normalized_annual_dps(s_pos, freq_n)
            if len(norm_s) >= 6 and norm_s[-6][1] > 0 and norm_s[-1][1] > 0:
                span = max(norm_s[-1][0] - norm_s[-6][0], 1)
                c5 = ((norm_s[-1][1] / norm_s[-6][1]) ** (1.0 / span) - 1.0) * 100.0
                if -50.0 <= c5 <= 100.0:
                    cagr_5y = round(c5, 1)
            elif len(norm_s) >= 4 and norm_s[-4][1] > 0 and norm_s[-1][1] > 0:
                span = max(norm_s[-1][0] - norm_s[-4][0], 1)
                c3 = ((norm_s[-1][1] / norm_s[-4][1]) ** (1.0 / span) - 1.0) * 100.0
                if -50.0 <= c3 <= 100.0:
                    cagr_5y = round(c3, 1)
    except Exception:
        pass

    # 2순위 폴백: Yahoo 차단(429) 시 네이버 금융 국내/해외 API
    if price is None or div_yield is None:
        try:
            m_kr = re.fullmatch(r"(\d{6})\.(KS|KQ)", tk.upper())
            fb = fetch_naver_kr_full_fallback(m_kr.group(1)) if m_kr else fetch_naver_world_fallback(tk)
            finfo = fb.get("info") or {}
            if price is None:
                p_fb = _finite_num(finfo.get("currentPrice") or finfo.get("regularMarketPrice"))
                if p_fb and p_fb > 0:
                    price = p_fb
            if div_yield is None:
                dy_fb = _finite_num(finfo.get("trailingAnnualDividendYield"))
                if dy_fb is not None and 0 < dy_fb < 0.35:
                    div_yield = round(dy_fb * 100.0, 2)
                else:
                    dr_fb = _finite_num(finfo.get("dividendRate"))
                    if dr_fb and price and price > 0:
                        div_yield = round((dr_fb / price) * 100.0, 2)
        except Exception:
            pass

    price_str = (f"{price:,.0f}원" if ccy == "KRW" else f"${price:,.2f}") if price is not None else "-"
    chowder_v = round(div_yield + cagr_5y, 1) if (div_yield is not None and cagr_5y is not None) else None

    return {
        "종목명": item["name"],
        "티커": tk,
        "배당 성격": item["style"],
        "지급 주기": item["freq"],
        "현재가": price_str,
        "배당수익률": f"{div_yield:.2f}%" if div_yield is not None else "-",
        "5년 배당성장": f"{cagr_5y:+.1f}%" if cagr_5y is not None else "-",
        "차우더 지수": f"{chowder_v:.1f}점" if chowder_v is not None else "-",
        "1년 주가": f"{ret_1y:+.1f}%" if ret_1y is not None else "-",
        "핵심 포인트": item["point"],
        "_yield_sort": div_yield if div_yield is not None else -1.0,
    }


def fetch_dividend_catalog_live(category: str) -> pd.DataFrame:
    items = DIVIDEND_CATALOG.get(category) or []
    if not items:
        return pd.DataFrame()
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = list(ex.map(_fetch_one_catalog_item, items))
    df = pd.DataFrame(rows)
    if not df.empty and "_yield_sort" in df.columns:
        df = df.sort_values("_yield_sort", ascending=False).drop(columns=["_yield_sort"]).reset_index(drop=True)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# 2. 국내 · 미국 대표 배당주 TOP 100 전용 보드 (총 200종목 검증 완료)
# ─────────────────────────────────────────────────────────────────────────────
TOP100_US_DIVIDEND: list[dict] = [
    {"ticker": "KO", "name": "코카콜라 (KO)", "div_type": "배당킹 60년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "PEP", "name": "펩시코 (PEP)", "div_type": "배당킹 50년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "PG", "name": "프록터앤갬블 (PG)", "div_type": "배당킹 65년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "JNJ", "name": "존슨앤존슨 (JNJ)", "div_type": "배당킹 60년+", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "ABBV", "name": "애브비 (ABBV)", "div_type": "고배당+배당킹", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "MSFT", "name": "마이크로소프트 (MSFT)", "div_type": "테크 배당성장", "sector": "IT·소프트웨어", "default_freq": "분기(4회)"},
    {"ticker": "AAPL", "name": "애플 (AAPL)", "div_type": "테크 배당성장", "sector": "IT·하드웨어", "default_freq": "분기(4회)"},
    {"ticker": "AVGO", "name": "브로드컴 (AVGO)", "div_type": "고속 배당성장", "sector": "반도체", "default_freq": "분기(4회)"},
    {"ticker": "V", "name": "비자 (V)", "div_type": "고속 배당성장", "sector": "결제·금융", "default_freq": "분기(4회)"},
    {"ticker": "MA", "name": "마스터카드 (MA)", "div_type": "고속 배당성장", "sector": "결제·금융", "default_freq": "분기(4회)"},
    {"ticker": "HD", "name": "홈디포 (HD)", "div_type": "우량 배당성장", "sector": "유통·소비재", "default_freq": "분기(4회)"},
    {"ticker": "LOW", "name": "로우스 (LOW)", "div_type": "배당킹 60년+", "sector": "유통·소비재", "default_freq": "분기(4회)"},
    {"ticker": "MCD", "name": "맥도날드 (MCD)", "div_type": "배당귀족 45년+", "sector": "외식·소비재", "default_freq": "분기(4회)"},
    {"ticker": "WMT", "name": "월마트 (WMT)", "div_type": "배당킹 50년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "COST", "name": "코스트코 (COST)", "div_type": "배당성장+특별배당", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "O", "name": "리얼티 인컴 (O)", "div_type": "월배당 리츠", "sector": "리츠(REIT)", "default_freq": "월배당(12회)"},
    {"ticker": "MAIN", "name": "메인스트리트캐피탈 (MAIN)", "div_type": "월배당 BDC", "sector": "금융·BDC", "default_freq": "월배당(12회)"},
    {"ticker": "ADC", "name": "어그리 리얼티 (ADC)", "div_type": "월배당 리츠", "sector": "리츠(REIT)", "default_freq": "월배당(12회)"},
    {"ticker": "STAG", "name": "스태그 인더스트리얼 (STAG)", "div_type": "월배당 물류리츠", "sector": "리츠(REIT)", "default_freq": "월배당(12회)"},
    {"ticker": "VICI", "name": "VICI 프로퍼티스 (VICI)", "div_type": "고배당 리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    {"ticker": "MO", "name": "알트리아 그룹 (MO)", "div_type": "초고배당 킹", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "PM", "name": "필립모리스 (PM)", "div_type": "고배당+성장", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "BTI", "name": "브리티시아메리칸토바코 (BTI)", "div_type": "초고배당 가치", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "XOM", "name": "엑슨모빌 (XOM)", "div_type": "에너지 배당귀족", "sector": "에너지", "default_freq": "분기(4회)"},
    {"ticker": "CVX", "name": "셰브론 (CVX)", "div_type": "에너지 배당귀족", "sector": "에너지", "default_freq": "분기(4회)"},
    {"ticker": "JPM", "name": "JP모건 체이스 (JPM)", "div_type": "금융 배당성장", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "BAC", "name": "뱅크오브아메리카 (BAC)", "div_type": "대형은행 배당", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "BLK", "name": "블랙록 (BLK)", "div_type": "자산운용 배당성장", "sector": "자산운용", "default_freq": "분기(4회)"},
    {"ticker": "UNH", "name": "유나이티드헬스 (UNH)", "div_type": "헬스케어 배당성장", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "MRK", "name": "머크 (MRK)", "div_type": "제약 배당성장", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "AMGN", "name": "암젠 (AMGN)", "div_type": "바이오 배당성장", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "PFE", "name": "화이자 (PFE)", "div_type": "초고배당 제약", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "VZ", "name": "버라이즌 (VZ)", "div_type": "통신 초고배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "T", "name": "AT&T (T)", "div_type": "통신 고배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "NEE", "name": "넥스트에라 에너지 (NEE)", "div_type": "유틸리티 배당귀족", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "DUK", "name": "듀크 에너지 (DUK)", "div_type": "전력 고배당", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "SO", "name": "서던 컴퍼니 (SO)", "div_type": "전력 배당안정", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "TXN", "name": "텍사스 인스트루먼트 (TXN)", "div_type": "반도체 배당성장", "sector": "반도체", "default_freq": "분기(4회)"},
    {"ticker": "QCOM", "name": "퀄컴 (QCOM)", "div_type": "반도체 배당성장", "sector": "반도체", "default_freq": "분기(4회)"},
    {"ticker": "IBM", "name": "IBM (IBM)", "div_type": "IT 배당귀족", "sector": "IT·소프트웨어", "default_freq": "분기(4회)"},
    {"ticker": "CSCO", "name": "시스코 (CSCO)", "div_type": "IT 고배당", "sector": "네트워크·IT", "default_freq": "분기(4회)"},
    {"ticker": "CAT", "name": "캐터필러 (CAT)", "div_type": "산업재 배당귀족", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "LMT", "name": "록히드 마틴 (LMT)", "div_type": "방산 배당성장", "sector": "방산·항공", "default_freq": "분기(4회)"},
    {"ticker": "UNP", "name": "유니온 퍼시픽 (UNP)", "div_type": "철도 독점 배당", "sector": "운송·철도", "default_freq": "분기(4회)"},
    {"ticker": "UPS", "name": "UPS (UPS)", "div_type": "물류 고배당", "sector": "운송·물류", "default_freq": "분기(4회)"},
    {"ticker": "SBUX", "name": "스타벅스 (SBUX)", "div_type": "브랜드 배당성장", "sector": "외식·소비재", "default_freq": "분기(4회)"},
    {"ticker": "TGT", "name": "타겟 (TGT)", "div_type": "배당킹 55년+", "sector": "유통·소비재", "default_freq": "분기(4회)"},
    {"ticker": "CL", "name": "콜게이트-팜올리브 (CL)", "div_type": "배당킹 60년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "KMB", "name": "킴벌리클라크 (KMB)", "div_type": "배당킹 50년+", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "AFL", "name": "애플랙 (AFL)", "div_type": "보험 배당귀족", "sector": "보험·금융", "default_freq": "분기(4회)"},
    # 추가 50종목 (총 미국 TOP 100)
    {"ticker": "MMM", "name": "3M (MMM)", "div_type": "산업재 고배당", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "EMR", "name": "에머슨 일렉트릭 (EMR)", "div_type": "배당킹 65년+", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "ITW", "name": "일리노이 툴 웍스 (ITW)", "div_type": "배당귀족 50년+", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "GD", "name": "제너럴 다이내믹스 (GD)", "div_type": "방산 배당귀족", "sector": "방산·항공", "default_freq": "분기(4회)"},
    {"ticker": "HON", "name": "하니웰 (HON)", "div_type": "산업재 배당성장", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "DE", "name": "디어앤컴퍼니 (DE)", "div_type": "농기계 배당성장", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "ADP", "name": "ADP (ADP)", "div_type": "배당킹 50년+", "sector": "IT·서비스", "default_freq": "분기(4회)"},
    {"ticker": "PAYX", "name": "페이첵스 (PAYX)", "div_type": "IT 고배당성장", "sector": "IT·서비스", "default_freq": "분기(4회)"},
    {"ticker": "CME", "name": "CME 그룹 (CME)", "div_type": "배당+특별배당", "sector": "거래소·금융", "default_freq": "분기(4회)"},
    {"ticker": "SPGI", "name": "S&P 글로벌 (SPGI)", "div_type": "배당킹 50년+", "sector": "금융·데이터", "default_freq": "분기(4회)"},
    {"ticker": "MCO", "name": "무디스 (MCO)", "div_type": "독점 배당성장", "sector": "금융·데이터", "default_freq": "분기(4회)"},
    {"ticker": "CB", "name": "처브 (CB)", "div_type": "보험 배당귀족", "sector": "보험·금융", "default_freq": "분기(4회)"},
    {"ticker": "TRV", "name": "트래블러스 (TRV)", "div_type": "보험 배당성장", "sector": "보험·금융", "default_freq": "분기(4회)"},
    {"ticker": "PGR", "name": "프로그레시브 (PGR)", "div_type": "보험 성장+배당", "sector": "보험·금융", "default_freq": "분기(4회)"},
    {"ticker": "C", "name": "씨티그룹 (C)", "div_type": "대형은행 고배당", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "WFC", "name": "웰스파고 (WFC)", "div_type": "대형은행 배당", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "USB", "name": "US 뱅코프 (USB)", "div_type": "지역은행 고배당", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "PNC", "name": "PNC 파이낸셜 (PNC)", "div_type": "은행 고배당", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "GS", "name": "골드만삭스 (GS)", "div_type": "IB 배당성장", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "MS", "name": "모건스탠리 (MS)", "div_type": "IB 고배당성장", "sector": "은행·금융", "default_freq": "분기(4회)"},
    {"ticker": "MET", "name": "메트라이프 (MET)", "div_type": "보험 고배당", "sector": "보험·금융", "default_freq": "분기(4회)"},
    {"ticker": "PRU", "name": "프루덴셜 파이낸셜 (PRU)", "div_type": "보험 초고배당", "sector": "보험·금융", "default_freq": "분기(4회)"},
    {"ticker": "BMY", "name": "브리스톨마이어스 (BMY)", "div_type": "제약 고배당", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "GILD", "name": "길리어드 사이언스 (GILD)", "div_type": "바이오 고배당", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "CVS", "name": "CVS 헬스 (CVS)", "div_type": "헬스케어 고배당", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "MDT", "name": "메드트로닉 (MDT)", "div_type": "의료기기 배당귀족", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "SYK", "name": "스트라이커 (SYK)", "div_type": "의료기기 배당성장", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "ABT", "name": "애보트 (ABT)", "div_type": "배당킹 50년+", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "BDX", "name": "벡톤 디킨슨 (BDX)", "div_type": "배당킹 50년+", "sector": "헬스케어", "default_freq": "분기(4회)"},
    {"ticker": "GIS", "name": "제너럴 밀스 (GIS)", "div_type": "식품 고배당", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "KHC", "name": "크래프트 하인즈 (KHC)", "div_type": "식품 초고배당", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "HSY", "name": "허쉬 (HSY)", "div_type": "소비재 배당성장", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "MDLZ", "name": "몬델리즈 (MDLZ)", "div_type": "스낵 배당성장", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "SYY", "name": "시스코 코퍼레이션 (SYY)", "div_type": "배당킹 55년+", "sector": "유통·소비재", "default_freq": "분기(4회)"},
    {"ticker": "KR", "name": "크로거 (KR)", "div_type": "유통 배당성장", "sector": "필수소비재", "default_freq": "분기(4회)"},
    {"ticker": "D", "name": "도미니언 에너지 (D)", "div_type": "유틸리티 고배당", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "AEP", "name": "아메리칸 일렉트릭 (AEP)", "div_type": "전력 고배당", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "EXC", "name": "엑셀론 (EXC)", "div_type": "전력 안정배당", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "ED", "name": "콘 에디슨 (ED)", "div_type": "배당킹 50년+", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "XEL", "name": "엑셀 에너지 (XEL)", "div_type": "전력 배당성장", "sector": "유틸리티", "default_freq": "분기(4회)"},
    {"ticker": "EOG", "name": "EOG 리소시스 (EOG)", "div_type": "에너지+특별배당", "sector": "에너지", "default_freq": "분기(4회)"},
    {"ticker": "COP", "name": "코노코필립스 (COP)", "div_type": "에너지 배당성장", "sector": "에너지", "default_freq": "분기(4회)"},
    {"ticker": "SLB", "name": "슐럼버거 (SLB)", "div_type": "에너지서비스 배당", "sector": "에너지", "default_freq": "분기(4회)"},
    {"ticker": "KMI", "name": "킨더 모건 (KMI)", "div_type": "파이프라인 고배당", "sector": "에너지인프라", "default_freq": "분기(4회)"},
    {"ticker": "OKE", "name": "원오크 (OKE)", "div_type": "파이프라인 고배당", "sector": "에너지인프라", "default_freq": "분기(4회)"},
    {"ticker": "PSA", "name": "퍼블릭 스토리지 (PSA)", "div_type": "창고 리츠 대표", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    {"ticker": "PLD", "name": "프롤로지스 (PLD)", "div_type": "물류 리츠 1위", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    {"ticker": "AMT", "name": "아메리칸 타워 (AMT)", "div_type": "통신탑 리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    {"ticker": "CCI", "name": "크라운 캐슬 (CCI)", "div_type": "통신탑 고배당리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    {"ticker": "DLR", "name": "디지털 리얼티 (DLR)", "div_type": "데이터센터 리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
]

TOP100_KR_DIVIDEND: list[dict] = [
    {"ticker": "105560.KS", "name": "KB금융", "div_type": "밸류업 분기배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "055550.KS", "name": "신한지주", "div_type": "밸류업 분기배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "086790.KS", "name": "하나금융지주", "div_type": "밸류업 고배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "316140.KS", "name": "우리금융지주", "div_type": "초고배당 분기", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "138040.KS", "name": "메리츠금융지주", "div_type": "주주환원 선도", "sector": "금융지주", "default_freq": "연(1회)+자사주"},
    {"ticker": "024110.KS", "name": "기업은행", "div_type": "국책은행 고배당", "sector": "은행", "default_freq": "연(1회)"},
    {"ticker": "175330.KS", "name": "JB금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "138930.KS", "name": "BNK금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "반기(2회)"},
    {"ticker": "139130.KS", "name": "iM금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "연(1회)"},
    {"ticker": "000810.KS", "name": "삼성화재", "div_type": "손보 배당성장", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "005830.KS", "name": "DB손해보험", "div_type": "손보 고배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "032830.KS", "name": "삼성생명", "div_type": "생보 대형배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "001450.KS", "name": "현대해상", "div_type": "손보 배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "016360.KS", "name": "삼성증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "005940.KS", "name": "NH투자증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "039490.KS", "name": "키움증권", "div_type": "증권 밸류업", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "071050.KS", "name": "한국금융지주", "div_type": "증권지주 배당", "sector": "증권·금융", "default_freq": "연(1회)"},
    {"ticker": "006800.KS", "name": "미래에셋증권", "div_type": "증권 주주환원", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "017670.KS", "name": "SK텔레콤", "div_type": "통신 분기 고배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "030200.KS", "name": "KT", "div_type": "통신 분기배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "032640.KS", "name": "LG유플러스", "div_type": "통신 반기 고배당", "sector": "통신", "default_freq": "반기(2회)"},
    {"ticker": "033780.KS", "name": "KT&G", "div_type": "대표 반기 고배당", "sector": "필수소비재", "default_freq": "반기(2회)"},
    {"ticker": "088980.KS", "name": "맥쿼리인프라", "div_type": "인프라 반기 고배당", "sector": "인프라펀드", "default_freq": "반기(2회)"},
    {"ticker": "005930.KS", "name": "삼성전자", "div_type": "대표 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "005935.KS", "name": "삼성전자우", "div_type": "우선주 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "005380.KS", "name": "현대차", "div_type": "완성차 분기배당", "sector": "자동차", "default_freq": "분기(4회)"},
    {"ticker": "005385.KS", "name": "현대차우", "div_type": "우선주 초고배당", "sector": "자동차", "default_freq": "분기(4회)"},
    {"ticker": "005387.KS", "name": "현대차2우B", "div_type": "우선주 초고배당", "sector": "자동차", "default_freq": "분기(4회)"},
    {"ticker": "000270.KS", "name": "기아", "div_type": "완성차 고배당", "sector": "자동차", "default_freq": "연(1회)"},
    {"ticker": "012330.KS", "name": "현대모비스", "div_type": "부품 반기배당", "sector": "자동차부품", "default_freq": "반기(2회)"},
    {"ticker": "086280.KS", "name": "현대글로비스", "div_type": "물류 배당성장", "sector": "운송·물류", "default_freq": "연(1회)"},
    {"ticker": "005490.KS", "name": "POSCO홀딩스", "div_type": "철강 분기배당", "sector": "철강·소재", "default_freq": "분기(4회)"},
    {"ticker": "034730.KS", "name": "SK", "div_type": "지주사 반기배당", "sector": "지주사", "default_freq": "반기(2회)"},
    {"ticker": "003550.KS", "name": "LG", "div_type": "지주사 안정배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "078930.KS", "name": "GS", "div_type": "지주사 고배당", "sector": "에너지·지주", "default_freq": "연(1회)"},
    {"ticker": "028260.KS", "name": "삼성물산", "div_type": "대형 지주배당", "sector": "건설·상사", "default_freq": "연(1회)"},
    {"ticker": "018260.KS", "name": "삼성에스디에스", "div_type": "IT 현금부자", "sector": "IT서비스", "default_freq": "연(1회)"},
    {"ticker": "066570.KS", "name": "LG전자", "div_type": "가전 반기배당", "sector": "가전·전장", "default_freq": "반기(2회)"},
    {"ticker": "010950.KS", "name": "S-Oil", "div_type": "정유 사이클배당", "sector": "에너지·정유", "default_freq": "반기(2회)"},
    {"ticker": "010130.KS", "name": "고려아연", "div_type": "비철금속 고배당", "sector": "소재·금속", "default_freq": "반기(2회)"},
    {"ticker": "030000.KS", "name": "제일기획", "div_type": "광고 고배당", "sector": "미디어·광고", "default_freq": "연(1회)"},
    {"ticker": "004990.KS", "name": "롯데지주", "div_type": "지주사 고배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "000150.KS", "name": "두산", "div_type": "지주사 배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "267250.KS", "name": "HD현대", "div_type": "지주사 분기배당", "sector": "조선·지주", "default_freq": "분기(4회)"},
    {"ticker": "001040.KS", "name": "CJ", "div_type": "지주사 배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "097950.KS", "name": "CJ제일제당", "div_type": "식품 분기배당", "sector": "식품", "default_freq": "분기(4회)"},
    {"ticker": "004370.KS", "name": "농심", "div_type": "식품 안정배당", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "007310.KS", "name": "오뚜기", "div_type": "식품 안정배당", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "021240.KS", "name": "코웨이", "div_type": "렌탈 배당복귀", "sector": "생활가전", "default_freq": "연(1회)"},
    {"ticker": "395400.KS", "name": "SK리츠", "div_type": "국내 분기리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
    # 추가 50종목 (총 국내 TOP 100)
    {"ticker": "005810.KS", "name": "풍산", "div_type": "구리·방산 배당", "sector": "소재·방산", "default_freq": "연(1회)"},
    {"ticker": "000240.KS", "name": "한국앤컴퍼니", "div_type": "지주사 고배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "161390.KS", "name": "한국타이어앤테크놀로지", "div_type": "자동차부품 배당", "sector": "자동차부품", "default_freq": "연(1회)"},
    {"ticker": "002380.KS", "name": "KCC", "div_type": "건자재 안정배당", "sector": "화학·건자재", "default_freq": "연(1회)"},
    {"ticker": "000100.KS", "name": "유한양행", "div_type": "제약 안정배당", "sector": "제약·바이오", "default_freq": "연(1회)"},
    {"ticker": "271560.KS", "name": "오리온", "div_type": "제과 배당성장", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "005300.KS", "name": "롯데칠성", "div_type": "음료 고배당", "sector": "식품·음료", "default_freq": "연(1회)"},
    {"ticker": "000080.KS", "name": "하이트진로", "div_type": "주류 고배당", "sector": "식품·음료", "default_freq": "연(1회)"},
    {"ticker": "001680.KS", "name": "대상", "div_type": "식품 고배당", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "004000.KS", "name": "롯데정밀화학", "div_type": "화학 고배당", "sector": "화학·소재", "default_freq": "연(1회)"},
    {"ticker": "011780.KS", "name": "금호석유화학", "div_type": "화학 배당", "sector": "화학·소재", "default_freq": "연(1회)"},
    {"ticker": "014680.KS", "name": "한솔케미칼", "div_type": "반도체소재 배당", "sector": "반도체·소재", "default_freq": "연(1회)"},
    {"ticker": "003490.KS", "name": "대한항공", "div_type": "항공 배당", "sector": "운송·항공", "default_freq": "연(1회)"},
    {"ticker": "011200.KS", "name": "HMM", "div_type": "해운 고배당", "sector": "운송·해운", "default_freq": "연(1회)"},
    {"ticker": "006260.KS", "name": "LS", "div_type": "지주사 배당성장", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "010120.KS", "name": "LS ELECTRIC", "div_type": "전력기기 배당", "sector": "전력·산업재", "default_freq": "연(1회)"},
    {"ticker": "004170.KS", "name": "신세계", "div_type": "유통 고배당", "sector": "유통·소비재", "default_freq": "연(1회)"},
    {"ticker": "069960.KS", "name": "현대백화점", "div_type": "유통 고배당", "sector": "유통·소비재", "default_freq": "연(1회)"},
    {"ticker": "023530.KS", "name": "롯데쇼핑", "div_type": "유통 고배당", "sector": "유통·소비재", "default_freq": "연(1회)"},
    {"ticker": "007070.KS", "name": "GS리테일", "div_type": "편의점 안정배당", "sector": "유통·소비재", "default_freq": "연(1회)"},
    {"ticker": "028670.KS", "name": "팬오션", "div_type": "해운 배당", "sector": "운송·해운", "default_freq": "연(1회)"},
    {"ticker": "004690.KS", "name": "삼천리", "div_type": "도시가스 배당", "sector": "유틸리티", "default_freq": "연(1회)"},
    {"ticker": "001120.KS", "name": "LX인터내셔널", "div_type": "상사 초고배당", "sector": "상사·에너지", "default_freq": "연(1회)"},
    {"ticker": "009150.KS", "name": "삼성전기", "div_type": "IT부품 배당", "sector": "IT·부품", "default_freq": "연(1회)"},
    {"ticker": "000660.KS", "name": "SK하이닉스", "div_type": "반도체 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "011070.KS", "name": "LG이노텍", "div_type": "IT부품 배당", "sector": "IT·부품", "default_freq": "연(1회)"},
    {"ticker": "012450.KS", "name": "한화에어로스페이스", "div_type": "방산 배당성장", "sector": "방산·항공", "default_freq": "연(1회)"},
    {"ticker": "000880.KS", "name": "한화", "div_type": "지주사 고배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "088350.KS", "name": "한화생명", "div_type": "생보 배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "003540.KS", "name": "대신증권", "div_type": "증권 초고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "001200.KS", "name": "유진투자증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "003470.KS", "name": "유안타증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "030610.KS", "name": "교보증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "001750.KS", "name": "한양증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "000720.KS", "name": "현대건설", "div_type": "건설 배당", "sector": "건설", "default_freq": "연(1회)"},
    {"ticker": "051600.KS", "name": "한전KPS", "div_type": "전력정비 고배당", "sector": "유틸리티", "default_freq": "연(1회)"},
    {"ticker": "035250.KS", "name": "강원랜드", "div_type": "레저 고배당", "sector": "레저·소비재", "default_freq": "연(1회)"},
    {"ticker": "035420.KS", "name": "NAVER", "div_type": "플랫폼 배당성장", "sector": "플랫폼·IT", "default_freq": "연(1회)"},
    {"ticker": "058470.KQ", "name": "리노공업", "div_type": "코스닥 고배당성장", "sector": "반도체·부품", "default_freq": "연(1회)"},
    {"ticker": "214320.KS", "name": "이노션", "div_type": "광고 고배당", "sector": "미디어·광고", "default_freq": "연(1회)"},
    {"ticker": "020000.KS", "name": "한섬", "div_type": "패션 고배당", "sector": "패션·소비재", "default_freq": "연(1회)"},
    {"ticker": "005180.KS", "name": "빙그레", "div_type": "식품 고배당성장", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "001740.KS", "name": "SK네트웍스", "div_type": "렌탈·상사 배당", "sector": "상사·렌탈", "default_freq": "연(1회)"},
    {"ticker": "012750.KS", "name": "에스원", "div_type": "보안 고배당", "sector": "보안·서비스", "default_freq": "연(1회)"},
    {"ticker": "330590.KS", "name": "롯데리츠", "div_type": "국내 반기리츠", "sector": "리츠(REIT)", "default_freq": "반기(2회)"},
    {"ticker": "365550.KS", "name": "ESR켄달스퀘어리츠", "div_type": "국내 물류리츠", "sector": "리츠(REIT)", "default_freq": "반기(2회)"},
    {"ticker": "348950.KS", "name": "제이알글로벌리츠", "div_type": "국내 해외리츠", "sector": "리츠(REIT)", "default_freq": "반기(2회)"},
    {"ticker": "003555.KS", "name": "LG우", "div_type": "우선주 고배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "000815.KS", "name": "삼성화재우", "div_type": "우선주 보험고배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "001800.KS", "name": "오리온홀딩스", "div_type": "식품지주 고배당", "sector": "지주사", "default_freq": "연(1회)"},
]

# 하위 호환 별칭
TOP50_US_DIVIDEND = TOP100_US_DIVIDEND[:50]
TOP50_KR_DIVIDEND = TOP100_KR_DIVIDEND[:50]


def _fmt_big_money_compact(val: float | None, ccy: str) -> str:
    fv = _finite_num(val)
    if fv is None or fv <= 0:
        return "-"
    c = (ccy or "USD").upper()
    if c == "KRW":
        if fv >= 1e12:
            return f"{fv / 1e12:,.1f}조"
        if fv >= 1e8:
            return f"{fv / 1e8:,.0f}억"
        return f"{fv:,.0f}원"
    if fv >= 1e12:
        return f"${fv / 1e12:,.2f}T"
    if fv >= 1e9:
        return f"${fv / 1e9:,.1f}B"
    if fv >= 1e6:
        return f"${fv / 1e6:,.0f}M"
    return f"${fv:,.0f}"


def _fetch_one_top100_item(item: dict, market: str) -> dict:
    tk = item["ticker"]
    ccy = "KRW" if market == "KR" else "USD"
    sector_txt = item.get("sector") or ""
    is_bank_like = any(k in sector_txt for k in ("금융", "은행", "보험", "증권"))
    is_reit_like = any(k in sector_txt for k in ("리츠", "REIT", "인프라", "BDC"))

    price = None
    mcap = None
    opm = None
    roe = None
    cash = None
    debt = None
    curr_r = None
    dte = None
    payout = None
    pe = None
    div_yield = None
    cagr_5y = None
    streak_inc = 0
    streak_paid = 0
    freq_n = 0
    freq_short = item.get("default_freq") or "-"
    days_since_last_div = None
    yf_dy_zero = False
    is_recent_suspended = False

    # 1순위: Yahoo Finance (info + dividends)
    try:
        stock = yf.Ticker(tk)
        inf = stock.info or {}
        if inf.get("dividendYield") == 0 or inf.get("dividendYield") == 0.0:
            yf_dy_zero = True
        price = _finite_num(inf.get("currentPrice") or inf.get("regularMarketPrice"))
        mcap = _finite_num(inf.get("marketCap"))
        opm_raw = _finite_num(inf.get("operatingMargins"))
        if opm_raw is not None and -2.0 <= opm_raw <= 1.0:
            opm = round(opm_raw * 100.0, 1)
        roe_raw = _finite_num(inf.get("returnOnEquity"))
        if roe_raw is not None and -2.0 <= roe_raw <= 5.0:
            roe = round(roe_raw * 100.0, 1)
        cash = _finite_num(inf.get("totalCash"))
        debt = _finite_num(inf.get("totalDebt"))
        cr_raw = _finite_num(inf.get("currentRatio"))
        if cr_raw is not None and 0.0 < cr_raw <= 50.0:
            curr_r = round(cr_raw, 2)
        dte_raw = _finite_num(inf.get("debtToEquity"))
        if dte_raw is not None and 0.0 <= dte_raw <= 5000.0:
            dte = round(dte_raw, 1)
        pr_raw = _finite_num(inf.get("payoutRatio"))
        if pr_raw is not None and 0.0 < pr_raw <= 5.0:
            payout = round(pr_raw * 100.0, 1)
        pe_raw = _finite_num(inf.get("trailingPE") or inf.get("forwardPE"))
        if pe_raw is not None and 0.0 < pe_raw < 300.0:
            pe = round(pe_raw, 1)

        divs = stock.dividends
        if isinstance(divs, pd.Series) and not divs.empty:
            s_pos = pd.to_numeric(divs, errors="coerce").dropna()
            s_pos = s_pos[s_pos > 0].sort_index()
            if not s_pos.empty:
                try:
                    idx_naive = pd.to_datetime(s_pos.index).tz_localize(None)
                except Exception:
                    idx_naive = pd.to_datetime(s_pos.index)
                s_naive = pd.Series(s_pos.values, index=idx_naive)
                days_since_last_div = int((pd.Timestamp.now() - s_naive.index[-1]).days)

                freq_n, _, _ = _detect_frequency_and_months(s_pos)
                if freq_n == 12:
                    freq_short = "월배당(12회)"
                elif freq_n == 4:
                    freq_short = "분기(4회)"
                elif freq_n == 2:
                    freq_short = "반기(2회)"
                elif freq_n == 1:
                    freq_short = "연(1회)"

                reg_s, _ = _filter_special_dividend_spikes(s_naive, max(freq_n, 1))
                if price and price > 0:
                    cutoff = pd.Timestamp.now() - pd.Timedelta(days=366)
                    s_12 = s_naive[s_naive.index >= cutoff]
                    r_12 = reg_s[reg_s.index >= cutoff]
                    if len(s_12) > len(r_12):
                        # 최근 12개월 내 1회성 특별배당 포함 -> 정기 배당률 우선 사용
                        dr_reg = _finite_num(inf.get("dividendRate"))
                        if dr_reg is not None and dr_reg > 0:
                            d12 = dr_reg
                        elif not r_12.empty:
                            d12 = float(r_12.sum())
                        else:
                            d12 = 0.0
                    else:
                        d12 = float(s_12.sum())
                    if d12 > 0:
                        dy_calc = (d12 / price) * 100.0
                        if 0.0 < dy_calc <= 30.0:
                            div_yield = round(dy_calc, 2)

                _, norm_s = _build_normalized_annual_dps(s_pos, max(freq_n, 1))
                if len(norm_s) >= 6 and norm_s[-6][1] > 0 and norm_s[-1][1] > 0:
                    span = max(norm_s[-1][0] - norm_s[-6][0], 1)
                    c5 = ((norm_s[-1][1] / norm_s[-6][1]) ** (1.0 / span) - 1.0) * 100.0
                    if -60.0 <= c5 <= 120.0:
                        cagr_5y = round(c5, 1)
                elif len(norm_s) >= 4 and norm_s[-4][1] > 0 and norm_s[-1][1] > 0:
                    span = max(norm_s[-1][0] - norm_s[-4][0], 1)
                    c3 = ((norm_s[-1][1] / norm_s[-4][1]) ** (1.0 / span) - 1.0) * 100.0
                    if -60.0 <= c3 <= 120.0:
                        cagr_5y = round(c3, 1)

                if norm_s:
                    streak_paid = 1
                    for i in range(len(norm_s) - 1, 0, -1):
                        if norm_s[i][0] - norm_s[i - 1][0] == 1 and norm_s[i - 1][1] > 0:
                            streak_paid += 1
                        else:
                            break
                    for i in range(len(norm_s) - 1, 0, -1):
                        if norm_s[i][0] - norm_s[i - 1][0] == 1 and norm_s[i - 1][1] > 0 and norm_s[i][1] >= norm_s[i - 1][1] * 0.985:
                            streak_inc += 1
                        else:
                            break

        if div_yield is None:
            dr = _finite_num(inf.get("dividendRate"))
            if dr and price and price > 0:
                dy_r = (dr / price) * 100.0
                if 0.0 < dy_r <= 30.0:
                    div_yield = round(dy_r, 2)
            else:
                tay = _finite_num(inf.get("trailingAnnualDividendYield"))
                if tay is not None and 0.0 < tay <= 0.30:
                    div_yield = round(tay * 100.0, 2)
    except Exception:
        pass

    # 2순위 폴백: Yahoo 차단(429) 또는 한국 일부 종목 누락(시총·배당률·OPM) 시 네이버 공식 API 보완
    if price is None or mcap is None or div_yield is None:
        try:
            m_kr = re.fullmatch(r"(\d{6})\.(KS|KQ)", tk.upper())
            fb = fetch_naver_kr_full_fallback(m_kr.group(1)) if m_kr else fetch_naver_world_fallback(tk)
            finfo = fb.get("info") or {}
            if price is None:
                p_fb = _finite_num(finfo.get("currentPrice") or finfo.get("regularMarketPrice"))
                if p_fb and p_fb > 0:
                    price = p_fb
            if mcap is None:
                mc_fb = _finite_num(finfo.get("marketCap"))
                if mc_fb and mc_fb > 0:
                    mcap = mc_fb
            if opm is None:
                opm_fb = _finite_num(finfo.get("operatingMargins"))
                if opm_fb is not None and -2.0 <= opm_fb <= 1.0:
                    opm = round(opm_fb * 100.0, 1)
            if pe is None:
                pe_fb = _finite_num(finfo.get("trailingPE") or finfo.get("forwardPE"))
                if pe_fb and 0 < pe_fb < 300:
                    pe = round(pe_fb, 1)
            if div_yield is None:
                dy_fb = _finite_num(finfo.get("trailingAnnualDividendYield"))
                if dy_fb is not None and 0.0 < dy_fb <= 0.30:
                    div_yield = round(dy_fb * 100.0, 2)
                else:
                    dr_fb = _finite_num(finfo.get("dividendRate"))
                    if dr_fb and price and price > 0:
                        div_yield = round((dr_fb / price) * 100.0, 2)
        except Exception:
            pass

    # 최근 14개월 이상 배당 이력이 없고 현재 배당률도 미제공(0%)인 경우: 미배당으로 정직 표기 & 과거 성장률 초기화
    if div_yield is None and ((days_since_last_div is not None and days_since_last_div > 430) or yf_dy_zero):
        is_recent_suspended = True
        div_yield = 0.0
        cagr_5y = None
        streak_inc = 0
        streak_paid = 0

    # 표기 문자열 조립 (None/NaN/Inf 0% 보장)
    price_str = (f"{price:,.0f}원" if ccy == "KRW" else f"${price:,.2f}") if price is not None else "-"
    mcap_str = _fmt_big_money_compact(mcap, ccy)
    cash_raw_str = _fmt_big_money_compact(cash, ccy)

    # ── 현금 안전도 판정 (금액만이 아닌 차입금·유동비율 대비 즉시 안전 판정) ──
    cash_grade_num = 0
    if is_bank_like:
        cash_safety = "🏦 금융업 (자본·ROE 기준)"
        cash_detail = cash_raw_str if cash_raw_str != "-" else "예금·자산 구조"
        cash_grade_num = 2
    elif is_reit_like:
        cash_safety = "🏢 리츠 (임대현금·FCF 기준)"
        cash_detail = cash_raw_str if cash_raw_str != "-" else "부동산 임대 구조"
        cash_grade_num = 2
    elif cash is not None and debt is not None:
        if debt <= 0 and cash > 0:
            cash_safety = "🟢 초안전 (무차입)"
            cash_detail = f"{cash_raw_str} (무차입)"
            cash_grade_num = 4
        elif cash >= debt and cash > 0:
            cash_safety = "🟢 초안전 (순현금)"
            cash_detail = f"{cash_raw_str} (빚보다 많음)"
            cash_grade_num = 4
        elif debt > 0:
            c_ratio = (cash / debt) * 100.0
            if c_ratio >= 40.0 or (curr_r is not None and curr_r >= 1.5 and c_ratio >= 25.0):
                cash_safety = "🟢 안전 (현금 넉넉)"
                cash_grade_num = 3
            elif c_ratio >= 15.0:
                cash_safety = "🟡 보통 (관리 가능)"
                cash_grade_num = 2
            else:
                cash_safety = "🔴 주의 (차입 부담 큼)"
                cash_grade_num = 1
            cash_detail = f"{cash_raw_str} (빚의 {c_ratio:.0f}%)"
        else:
            cash_safety = "⚪ 미확인"
            cash_detail = cash_raw_str
    elif dte is not None:
        if dte <= 60.0:
            cash_safety = "🟢 안전 (저부채)"
            cash_grade_num = 3
        elif dte <= 130.0:
            cash_safety = "🟡 보통 (부채 보통)"
            cash_grade_num = 2
        else:
            cash_safety = "🔴 주의 (고부채)"
            cash_grade_num = 1
        cash_detail = f"{cash_raw_str} (부채비율 {dte:.0f}%)" if cash_raw_str != "-" else f"부채비율 {dte:.0f}%"
    else:
        cash_safety = "⚪ 미확인"
        cash_detail = cash_raw_str

    if opm is not None:
        opm_str = f"{opm:.1f}%"
    elif is_bank_like and roe is not None:
        opm_str = f"ROE {roe:.1f}%"
    else:
        opm_str = "-"

    if is_reit_like and payout is not None and payout > 100.0:
        payout_str = "리츠(FCF기준)"
    elif payout is not None:
        payout_str = f"{payout:.0f}%"
    else:
        payout_str = "-"

    chowder_v = round(div_yield + cagr_5y, 1) if (div_yield is not None and cagr_5y is not None) else None
    if chowder_v is not None:
        target_ch = 12.0 if (div_yield or 0.0) >= 3.0 else 15.0
        chowder_str = f"{chowder_v:.1f}점 (합격)" if chowder_v >= target_ch else f"{chowder_v:.1f}점"
    else:
        chowder_str = "-"

    if streak_inc >= 3:
        streak_str = f"{streak_inc}년 인상·유지"
    elif streak_paid >= 3:
        streak_str = f"{streak_paid}년 지급"
    else:
        streak_str = "-"

    # 종합 배당 안전 신호등
    red_flag = (
        is_recent_suspended
        or (payout is not None and payout > 100.0 and not is_reit_like and not is_bank_like)
        or (opm is not None and opm <= 0.0)
        or (cagr_5y is not None and cagr_5y <= -5.0)
    )
    green_ok = (
        (not red_flag)
        and (div_yield is not None and div_yield > 0.0)
        and (
            (cagr_5y is not None and cagr_5y >= 0.0)
            or (div_yield is not None and div_yield >= 3.5)
        )
        and (
            is_bank_like
            or is_reit_like
            or (payout is None or payout <= 82.0)
        )
    )
    if red_flag:
        safety_sig = "🔴 주의"
    elif green_ok:
        safety_sig = "🟢 우량"
    else:
        safety_sig = "🟡 양호"

    if is_recent_suspended:
        div_yield_str = "0.00% (최근 미배당)"
    elif div_yield is not None:
        div_yield_str = f"{div_yield:.2f}%"
    else:
        div_yield_str = "-"

    return {
        "안전등급": safety_sig,
        "종목": item["name"],
        "티커": tk,
        "배당률": div_yield_str,
        "배당성장률(5년)": f"{cagr_5y:+.1f}%" if cagr_5y is not None else "-",
        "배당횟수": freq_short,
        "시가총액": mcap_str,
        "영업이익률": opm_str,
        "현금안전도": cash_safety,
        "현금보유(차입대비)": cash_detail,
        "배당성향": payout_str,
        "연속배당": streak_str,
        "배당+성장(차우더)": chowder_str,
        "배당유형": item["div_type"],
        "섹터": sector_txt,
        "PER": f"{pe:.1f}배" if pe is not None else "-",
        "현재가": price_str,
        "_mcap": float(mcap) if mcap is not None else -1.0,
        "_yield": float(div_yield) if div_yield is not None else -1.0,
        "_growth": float(cagr_5y) if cagr_5y is not None else -999.0,
        "_opm": float(opm) if opm is not None else -999.0,
        "_cash": float(cash) if cash is not None else -1.0,
        "_cash_grade": int(cash_grade_num),
        "_chowder": float(chowder_v) if chowder_v is not None else -999.0,
        "_freq_n": int(freq_n) if freq_n > 0 else (12 if "월" in freq_short else (4 if "분기" in freq_short else (2 if "반기" in freq_short else 1))),
    }


def fetch_top100_dividend_board(market: str = "US") -> pd.DataFrame:
    """미국(US) 또는 국내(KR) 대표 배당주 TOP 100 실시간 지표 일괄 조회 (16스레드 병렬 + 네이버 폴백)"""
    m_key = "KR" if str(market).upper() == "KR" else "US"
    items = TOP100_KR_DIVIDEND if m_key == "KR" else TOP100_US_DIVIDEND
    with ThreadPoolExecutor(max_workers=16) as ex:
        rows = list(ex.map(lambda it: _fetch_one_top100_item(it, m_key), items))
    df = pd.DataFrame(rows)
    if not df.empty and "_yield" in df.columns:
        df = df.sort_values("_yield", ascending=False).reset_index(drop=True)
    return df


def fetch_top50_dividend_board(market: str = "US") -> pd.DataFrame:
    """하위 호환 래퍼"""
    return fetch_top100_dividend_board(market).head(50).reset_index(drop=True)


_fetch_one_top50_item = _fetch_one_top100_item
