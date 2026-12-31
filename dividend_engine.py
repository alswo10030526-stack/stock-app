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


KNOWN_DIV_ETFS = {
    "SCHD", "VIG", "VYM", "DGRO", "HDV", "NOBL", "JEPI", "JEPQ",
    "SPYD", "DVY", "SDY", "FDVV", "DIVO", "SPY", "QQQ", "VOO",
}


def compute_accurate_dividend_snapshot(
    ticker: str,
    price: float | None,
    yf_info: dict | None,
    divs: pd.Series | None,
    naver_info: dict | None = None,
    is_kr: bool = False,
    is_etf: bool = False,
    default_freq: str = "-",
) -> dict:
    """
    [배당 정밀 교정 엔진]
    1) 한국 주식(.KS/.KQ): 네이버 증권 KRX 공식 배당수익률·주당배당금 및 액면분할/인적분할 보정 완료된
       연간 주당배당금 시계열을 최우선 적용하여 Yahoo의 분기 특별배당×4 뻥튀기(예: 삼성전자 10.45% 오표기)와
       미보정 분할 이력 왜곡(예: SK텔레콤 +61.5% 오표기)을 원천 차단합니다.
    2) 미국 주식: 정기 배당주는 최근 정기배당×연간횟수와 교차 검증(0.72x~1.35x)된 현재 연환산 정기배당률
       (Forward Annualized Regular Yield = dividendRate / price)을 우선 적용해 토스·Yahoo·Seeking Alpha와
       소수점 단위까지 일치시키고, 1회성 특별배당 오염 시 정기배당 합계로 자동 복원합니다.
    3) 배당 ETF(SCHD·JEPI·JEPQ 등): 매 분기/월 분배금이 변동하므로 최근 12개월 실제 분배금 합계(TTM)를 적용합니다.
    """
    inf = yf_info or {}
    ninf = naver_info or {}
    tk_u = (ticker or "").upper().strip()
    if tk_u in KNOWN_DIV_ETFS or str(inf.get("quoteType") or "").upper() == "ETF":
        is_etf = True

    p = _finite_num(price)
    if (p is None or p <= 0) and is_kr:
        p = _finite_num(ninf.get("currentPrice") or ninf.get("regularMarketPrice"))
    if p is None or p <= 0:
        p = _finite_num(inf.get("currentPrice") or inf.get("regularMarketPrice"))

    freq_n = 0
    freq_label = "무배당 / 미확인"
    pay_months = "-"
    freq_short = default_freq or "-"
    annual_df = pd.DataFrame()
    norm_s: list[tuple[int, float]] = []
    s_naive = pd.Series(dtype=float)
    reg_s = pd.Series(dtype=float)
    days_since_last_div: int | None = None

    if divs is not None and isinstance(divs, pd.Series) and not divs.empty:
        s_pos = pd.to_numeric(divs, errors="coerce").dropna()
        s_pos = s_pos[s_pos > 0].sort_index()
        if not s_pos.empty:
            try:
                idx_naive = pd.to_datetime(s_pos.index).tz_localize(None)
            except Exception:
                idx_naive = pd.to_datetime(s_pos.index)
            s_naive = pd.Series(s_pos.values, index=idx_naive)
            days_since_last_div = int((pd.Timestamp.now() - s_naive.index[-1]).days)
            freq_n, freq_label, pay_months = _detect_frequency_and_months(s_pos)
            if freq_n == 12:
                freq_short = "월배당(12회)"
            elif freq_n == 4:
                freq_short = "분기(4회)"
            elif freq_n == 2:
                freq_short = "반기(2회)"
            elif freq_n == 1:
                freq_short = "연(1회)"
            reg_s, _ = _filter_special_dividend_spikes(s_naive, max(freq_n, 1))
            annual_df, norm_s = _build_normalized_annual_dps(s_pos, max(freq_n, 1))

    div_yield: float | None = None
    annual_dps: float | None = None

    # ── A. 한국 종목: 네이버 KRX 공식 수치 최우선 ──────────────────────────
    if is_kr:
        n_dps = _finite_num(ninf.get("dividendRate"))
        n_dy_raw = _finite_num(ninf.get("trailingAnnualDividendYield"))  # 소수 (예: 0.0327)
        if n_dy_raw is not None and 0.0 < n_dy_raw <= 0.30:
            # 네이버 공식 시가배당률(또는 공식 DPS / 실시간 현재가)
            if n_dps and p and p > 0:
                dy_live = (n_dps / p) * 100.0
                # 공식 배당수익률과 0.5%p 이내면 실시간 주가 반영값, 괴리가 크면 공식 배당수익률 채택
                div_yield = round(dy_live if abs(dy_live - n_dy_raw * 100.0) <= 0.5 else (n_dy_raw * 100.0), 2)
                annual_dps = n_dps
            else:
                div_yield = round(n_dy_raw * 100.0, 2)
                if p and p > 0:
                    annual_dps = p * (div_yield / 100.0)

        # 네이버 시가배당률이 N/A인 경우 (예: SK텔레콤처럼 전기 일시 감배 후 올해 분기 정기배당 정상화)
        if div_yield is None and not reg_s.empty and p and p > 0:
            cutoff = pd.Timestamp.now() - pd.Timedelta(days=375)
            r_12 = reg_s[reg_s.index >= cutoff]
            cons_map = ninf.get("naverConsensusDps") or {}
            cons_vals = [float(v) for v in cons_map.values() if _finite_num(v) and float(v) > 0]
            if not r_12.empty:
                eff_fn = max(freq_n, 1)
                # 분기배당인데 Yahoo 누락/전환으로 3회만 찍힌 경우 최근 정기배당 × 4와 컨센서스 교차검증
                est_ann = float(r_12.iloc[-1]) * eff_fn
                sum_12 = float(r_12.sum())
                if eff_fn >= 2 and len(r_12) < eff_fn and cons_vals and abs(est_ann - cons_vals[-1]) / cons_vals[-1] <= 0.18:
                    annual_dps = est_ann
                elif eff_fn >= 2 and len(r_12) < eff_fn and days_since_last_div is not None and days_since_last_div <= 130:
                    annual_dps = est_ann
                else:
                    annual_dps = sum_12
                if annual_dps and annual_dps > 0:
                    dy_c = (annual_dps / p) * 100.0
                    if 0.0 < dy_c <= 25.0:
                        div_yield = round(dy_c, 2)

        # 한국 배당성장률: 네이버 공식 분할보정 연간 DPS와 교차검증 (SK텔레콤 인적분할 미보정 +61.5% 차단)
        n_ann_map: dict = ninf.get("naverAnnualDps") or {}
        if len(n_ann_map) >= 2:
            mismatch = False
            yf_dict = dict(norm_s)
            for ny, ndps in n_ann_map.items():
                yi = int(ny)
                if yi in yf_dict and ndps > 0 and yf_dict[yi] > 0:
                    if abs(yf_dict[yi] - float(ndps)) / float(ndps) > 0.25:
                        mismatch = True
                        break
            if mismatch or len(norm_s) < 4:
                clean_pairs = sorted((int(k), float(v)) for k, v in n_ann_map.items() if _finite_num(v) and float(v) > 0)
                cons_map = ninf.get("naverConsensusDps") or {}
                for cy, cv in sorted(cons_map.items()):
                    c_yr = int(cy)
                    c_val = _finite_num(cv)
                    # 올해 정기배당 연환산치와 컨센서스가 일치할 때만 최신 연도 보강 (일회성 폭증 추정치 제외)
                    if c_val and c_val > 0 and (not clean_pairs or c_yr > clean_pairs[-1][0]):
                        if annual_dps and abs(c_val - annual_dps) / max(annual_dps, 1.0) <= 0.20:
                            clean_pairs.append((c_yr, annual_dps))
                if len(clean_pairs) >= 2:
                    norm_s = clean_pairs

    # ── B. 미국·글로벌 종목: 검증된 현재 연환산 정기배당률 우선 ─────────────
    else:
        dr = _finite_num(inf.get("dividendRate"))
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=370)
        s_12 = s_naive[s_naive.index >= cutoff] if not s_naive.empty else pd.Series(dtype=float)
        r_12 = reg_s[reg_s.index >= cutoff] if not reg_s.empty else pd.Series(dtype=float)
        has_special_12m = len(s_12) > len(r_12)

        est_reg_annual: float | None = None
        if not reg_s.empty and freq_n >= 1 and (days_since_last_div is not None and days_since_last_div <= 400):
            # 최근 정기 지급액 × 연간 지급 횟수
            est_reg_annual = float(reg_s.iloc[-1]) * max(freq_n, 1)

        if is_etf:
            # ETF는 변동 분배금이므로 실제 최근 12개월 합계 최우선
            if not s_12.empty and p and p > 0:
                annual_dps = float(s_12.sum())
                div_yield = round((annual_dps / p) * 100.0, 2)
            if div_yield is None:
                tay = _finite_num(inf.get("trailingAnnualDividendYield"))
                yf_dy = _finite_num(inf.get("dividendYield"))
                if tay is not None and 0.0 < tay <= 0.30:
                    div_yield = round(tay * 100.0, 2)
                elif yf_dy is not None and 0.0 < yf_dy <= 30.0:
                    div_yield = round(yf_dy if yf_dy >= 0.35 else yf_dy * 100.0, 2)
                if div_yield and p and p > 0:
                    annual_dps = p * (div_yield / 100.0)
        else:
            # 일반 기업·리츠·BDC: dividendRate가 최근 정기배당×횟수와 정합(0.72~1.35배)하면 연환산 정기배당률 채택
            dr_valid = False
            if dr is not None and dr > 0:
                if est_reg_annual is not None and est_reg_annual > 0:
                    dr_valid = (0.72 * est_reg_annual <= dr <= 1.35 * est_reg_annual)
                elif not has_special_12m:
                    dr_valid = True

            if dr_valid and dr is not None and p and p > 0:
                dy_fwd = (dr / p) * 100.0
                if 0.0 < dy_fwd <= 30.0:
                    annual_dps = dr
                    div_yield = round(dy_fwd, 2)

            if div_yield is None and p and p > 0:
                if has_special_12m and est_reg_annual and est_reg_annual > 0:
                    annual_dps = est_reg_annual
                elif not r_12.empty:
                    # 분기배당인데 배당락일 경계 이동으로 최근 365일에 3회만 잡혔다면 4회로 정규화
                    if freq_n in (4, 12) and abs(len(r_12) - freq_n) == 1 and (days_since_last_div or 999) <= 130:
                        annual_dps = float(r_12.mean()) * freq_n
                    else:
                        annual_dps = float(r_12.sum())
                elif est_reg_annual and est_reg_annual > 0:
                    annual_dps = est_reg_annual
                if annual_dps and annual_dps > 0:
                    dy_c = (annual_dps / p) * 100.0
                    if 0.0 < dy_c <= 30.0:
                        div_yield = round(dy_c, 2)

            if div_yield is None:
                tay = _finite_num(inf.get("trailingAnnualDividendYield"))
                if tay is not None and 0.0 < tay <= 0.30:
                    div_yield = round(tay * 100.0, 2)
                    if p and p > 0:
                        annual_dps = p * tay

    # ── C. 5년 / 3년 배당성장률 및 연속 배당 기록 ───────────────────────────
    yf_dy_zero = (inf.get("dividendYield") == 0 or inf.get("dividendYield") == 0.0)
    is_recent_suspended = False
    if div_yield is None and ((days_since_last_div is not None and days_since_last_div > 430) or (yf_dy_zero and not is_etf)):
        is_recent_suspended = True
        div_yield = 0.0
        annual_dps = 0.0

    cagr_5y: float | None = None
    cagr_3y: float | None = None
    streak_paid = 0
    streak_inc = 0

    if not is_recent_suspended and (div_yield is not None and div_yield > 0.01):
        if len(norm_s) >= 6 and norm_s[-6][1] > 0 and norm_s[-1][1] > 0:
            span = max(norm_s[-1][0] - norm_s[-6][0], 1)
            c5 = ((norm_s[-1][1] / norm_s[-6][1]) ** (1.0 / span) - 1.0) * 100.0
            if -60.0 <= c5 <= 100.0:
                cagr_5y = round(c5, 1)
        if len(norm_s) >= 4 and norm_s[-4][1] > 0 and norm_s[-1][1] > 0:
            span = max(norm_s[-1][0] - norm_s[-4][0], 1)
            c3 = ((norm_s[-1][1] / norm_s[-4][1]) ** (1.0 / span) - 1.0) * 100.0
            if -60.0 <= c3 <= 100.0:
                cagr_3y = round(c3, 1)
        elif len(norm_s) >= 2 and is_kr and norm_s[0][1] > 0 and norm_s[-1][1] > 0:
            span = max(norm_s[-1][0] - norm_s[0][0], 1)
            ck = ((norm_s[-1][1] / norm_s[0][1]) ** (1.0 / span) - 1.0) * 100.0
            if -60.0 <= ck <= 100.0:
                cagr_3y = round(ck, 1)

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

    return {
        "price": p,
        "div_yield_pct": div_yield,
        "annual_dps": annual_dps,
        "cagr_5y": cagr_5y,
        "cagr_3y": cagr_3y,
        "eff_cagr": cagr_5y if cagr_5y is not None else cagr_3y,
        "streak_paid": streak_paid,
        "streak_inc": streak_inc,
        "freq_n": freq_n,
        "freq_label": freq_label,
        "freq_short": freq_short,
        "pay_months": pay_months,
        "annual_df": annual_df,
        "is_recent_suspended": is_recent_suspended,
    }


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
    검색 종목의 배당·배당성장·안전성 정밀 진단 (단일·보드 간 배당률 100% 일치 보장).
    """
    ccy = (metrics.get("currency") or info.get("currency") or "USD").upper()
    price = _finite_num(metrics.get("price"))
    is_kr = bool(re.search(r"\.(KS|KQ)$", (ticker or "").upper()) or ccy == "KRW")

    si = f"{sector} {industry}".lower()
    quote_type = str(info.get("quoteType") or "").upper()
    is_etf = (quote_type == "ETF") or (
        (financials is None or (isinstance(financials, pd.DataFrame) and financials.empty))
        and (cashflow is None or (isinstance(cashflow, pd.DataFrame) and cashflow.empty))
        and bool(ticker and ticker.upper() in KNOWN_DIV_ETFS)
    )
    has_gm_opm = (_finite_num(metrics.get("ttm_gm")) is not None) or (_finite_num(metrics.get("ttm_opm")) is not None)
    is_bank = (not is_etf) and (
        any(k in si for k in ("bank", "insurance", "은행", "보험", "증권"))
        or (("financial" in si or "금융" in si) and not has_gm_opm)
    )
    is_reit = (not is_etf) and any(k in si for k in ("reit", "real estate", "리츠", "부동산"))

    snap = compute_accurate_dividend_snapshot(
        ticker=ticker,
        price=price,
        yf_info=info,
        divs=divs,
        naver_info=info if is_kr else None,
        is_kr=is_kr,
        is_etf=is_etf,
    )
    div_yield = snap["div_yield_pct"]
    if div_yield is None:
        m_dy = _finite_num(metrics.get("div_yield_pct"))
        if m_dy is not None and 0.0 <= m_dy <= 30.0:
            div_yield = round(m_dy, 2)

    ttm_dps = snap["annual_dps"]
    if ttm_dps is None and div_yield and div_yield > 0 and price and price > 0:
        ttm_dps = price * (div_yield / 100.0)

    has_dividend = bool((not snap["is_recent_suspended"]) and ((div_yield is not None and div_yield > 0.02) or (ttm_dps is not None and ttm_dps > 0)))
    div_cagr_5y = snap["cagr_5y"] if has_dividend else None
    div_cagr_3y = snap["cagr_3y"] if has_dividend else None
    eff_cagr = snap["eff_cagr"] if has_dividend else None
    streak_paid = snap["streak_paid"] if has_dividend else 0
    streak_inc = snap["streak_inc"] if has_dividend else 0
    freq_n = snap["freq_n"]
    freq_label = snap["freq_label"]
    pay_months = snap["pay_months"]
    annual_df = snap["annual_df"]

    five_yr_avg = _finite_num(info.get("fiveYearAvgDividendYield"))
    if five_yr_avg is not None:
        if 0 < five_yr_avg < 0.25 and div_yield is not None and div_yield > 0.8:
            five_yr_avg = five_yr_avg * 100.0
        if not (0.0 < five_yr_avg <= 25.0):
            five_yr_avg = None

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

    chowder = round(div_yield + eff_cagr, 1) if (div_yield is not None and eff_cagr is not None) else None

    recent_rows = []
    if divs is not None and isinstance(divs, pd.Series) and not divs.empty:
        s_pos = pd.to_numeric(divs, errors="coerce").dropna()
        s_pos = s_pos[s_pos > 0].sort_index().tail(8)
        for dt_idx, val in reversed(list(s_pos.items())):
            recent_rows.append({
                "배당락일": str(dt_idx)[:10],
                "주당 배당금": _fmt_dps(float(val), ccy),
            })
    recent_df = pd.DataFrame(recent_rows)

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
            elif fcf_payout is not None and fcf_payout <= 75.0:
                sig, desc = "🟢 FCF 기준 안전", f"회계상 무형자산 상각 등으로 순이익 성향({ni_payout:.0f}%)은 높으나, 실제 현금(FCF) 배당성향은 {fcf_payout:.1f}%로 안전합니다."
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

    if not has_dividend:
        score = 0
        cat_badge = "무배당 · 성장 재투자주"
        cat_summary = "현금배당을 지급하지 않거나 극소량만 지급하며, 벌어들인 이익을 전액 사업 성장·재투자에 투입하는 유형입니다."
    else:
        pts = 0.0
        dy = div_yield or 0.0
        if dy >= 8.5:
            pts += 18.0
        elif dy >= 3.0:
            pts += 20.0 + min((dy - 3.0) / 3.0, 1.0) * 5.0
        else:
            pts += min(dy / 3.0, 1.0) * 20.0

        if eff_cagr is not None:
            pts += min(max((eff_cagr - 0.0) / 10.0, 0.0), 1.0) * 25.0
        else:
            pts += 8.0

        pts += min(streak_inc / 10.0, 1.0) * 18.0 + min(streak_paid / 10.0, 1.0) * 7.0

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
                pts += 25.0 if fcf_payout <= 60.0 else (19.0 if fcf_payout <= 80.0 else (11.0 if fcf_payout <= 100.0 else 4.0))
            elif ni_payout is not None and not is_reit:
                pts += 20.0 if ni_payout <= 60.0 else (13.0 if ni_payout <= 85.0 else 5.0)
            else:
                pts += 14.0

        score = int(round(min(max(pts, 0.0), 100.0)))
        is_trap = (
            (dy >= 6.0 and fcf_payout is not None and fcf_payout > 100.0 and not is_bank)
            or (dy >= 5.0 and eff_cagr is not None and eff_cagr < -3.0)
        )
        if is_trap:
            cat_badge = "⚠️ 고배당 함정 점검 필요 (감배·배당여력 주의)"
            cat_summary = f"표면 배당률은 {dy:.1f}%로 높지만 현금흐름 배당여력 또는 배당 추세가 흔들려 배당 삭감 위험을 반드시 확인해야 합니다."
        elif dy >= 2.0 and (eff_cagr or 0) >= 5.0 and streak_inc >= 5:
            cat_badge = "핵심 배당성장주 (배당률 + 성장성 균형)"
            cat_summary = f"연 {dy:.2f}% 배당과 연평균 {eff_cagr:+.1f}% 배당 성장을 동시에 이어가며 장기 복리 현금흐름에 최적화된 종목입니다."
        elif (eff_cagr or 0) >= 7.0 and streak_inc >= 4:
            cat_badge = "고속 배당성장주 (미래 고배당 후보)"
            cat_summary = f"현재 배당률({dy:.2f}%)은 낮아 보이지만 매년 {eff_cagr:+.1f}% 속도로 배당을 키워 장기 보유 시 원금 대비 배당률이 빠르게 상승합니다."
        elif dy >= 4.0:
            cat_badge = "고배당 인컴주 (현금흐름 중심)"
            cat_summary = f"연 {dy:.2f}%의 높은 현금배당을 매 분기/매월 수령하는 인컴형 종목입니다. 원금 방어와 배당성향을 함께 지켜보세요."
        else:
            cat_badge = "일반 배당주 (시세차익 + 보조 배당)"
            cat_summary = f"연 {dy:.2f}%의 보조 배당을 지급하며 배당 단독보다는 본업 성장과 주가 매력을 함께 보는 종목입니다."

    avg5_note = "5년 평균 배당률 미제공"
    if five_yr_avg is not None and div_yield is not None and has_dividend:
        diff_5y = div_yield - five_yr_avg
        if diff_5y >= 0.4:
            avg5_note = f"5년 평균({five_yr_avg:.2f}%)보다 +{diff_5y:.2f}%p 높음 (저평가 구간)"
        elif diff_5y <= -0.4:
            avg5_note = f"5년 평균({five_yr_avg:.2f}%)보다 {diff_5y:.2f}%p 낮음"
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
    inv = max(float(invest_manwon or 0.0), 10.0)
    dy = max(float(div_yield_pct or 0.0), 0.0)
    raw_g = float(div_cagr_pct) if (_finite_num(div_cagr_pct) is not None) else 0.0
    used_g = min(max(raw_g, 0.0), 12.0)
    was_capped = raw_g > 12.0
    tax_mult = 0.846 if after_tax else 1.0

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
    is_kr = bool(re.fullmatch(r"\d{6}\.(KS|KQ)", tk.upper()))
    ccy = "KRW" if is_kr else "USD"
    price = None
    ret_1y = None
    yf_inf: dict = {}
    n_inf: dict = {}
    divs = pd.Series(dtype=float)

    if is_kr:
        try:
            n_inf = (fetch_naver_kr_full_fallback(tk[:6], include_chart=False) or {}).get("info") or {}
            price = _finite_num(n_inf.get("currentPrice") or n_inf.get("regularMarketPrice"))
        except Exception:
            pass

    try:
        stock = yf.Ticker(tk)
        yf_inf = stock.info or {}
        if price is None:
            price = _finite_num(yf_inf.get("currentPrice") or yf_inf.get("regularMarketPrice"))
        hist = stock.history(period="1y")
        if isinstance(hist, pd.DataFrame) and not hist.empty and "Close" in hist.columns:
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if not closes.empty:
                if price is None:
                    price = float(closes.iloc[-1])
                if len(closes) >= 20 and float(closes.iloc[0]) > 0:
                    ret_1y = round(((float(closes.iloc[-1]) / float(closes.iloc[0])) - 1.0) * 100.0, 1)
        divs = stock.dividends
    except Exception:
        pass

    if not is_kr and price is None:
        try:
            n_inf = (fetch_naver_world_fallback(tk) or {}).get("info") or {}
            price = _finite_num(n_inf.get("currentPrice") or n_inf.get("regularMarketPrice"))
        except Exception:
            pass

    snap = compute_accurate_dividend_snapshot(
        ticker=tk,
        price=price,
        yf_info=yf_inf,
        divs=divs,
        naver_info=n_inf,
        is_kr=is_kr,
        default_freq=item.get("freq") or "-",
    )
    div_yield = snap["div_yield_pct"]
    cagr_5y = snap["eff_cagr"]
    p_final = snap["price"]
    price_str = (f"{p_final:,.0f}원" if ccy == "KRW" else f"${p_final:,.2f}") if p_final is not None else "-"
    chowder_v = round(div_yield + cagr_5y, 1) if (div_yield is not None and div_yield > 0 and cagr_5y is not None) else None

    return {
        "종목명": item["name"],
        "티커": tk,
        "배당 성격": item["style"],
        "지급 주기": item["freq"],
        "현재가": price_str,
        "배당수익률": ("0.00% (미배당)" if snap["is_recent_suspended"] else f"{div_yield:.2f}%") if div_yield is not None else "-",
        "5년 배당성장": f"{cagr_5y:+.1f}%" if cagr_5y is not None else "-",
        "배당+성장(차우더)": f"{chowder_v:.1f}점" if chowder_v is not None else "-",
        "1년 주가": f"{ret_1y:+.1f}%" if ret_1y is not None else "-",
        "핵심 포인트": item["point"],
        "_yield_num": 0.0 if snap["is_recent_suspended"] else (round(float(div_yield), 2) if div_yield is not None else None),
        "_growth_num": round(float(cagr_5y), 1) if cagr_5y is not None else None,
        "_chowder_num": round(float(chowder_v), 1) if chowder_v is not None else None,
        "_ret1y_num": round(float(ret_1y), 1) if ret_1y is not None else None,
        "_yield_sort": div_yield if div_yield is not None else -1.0,
    }


def fetch_dividend_catalog_live(category: str) -> pd.DataFrame:
    items = DIVIDEND_CATALOG.get(category) or []
    if not items:
        return pd.DataFrame()
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(_fetch_one_catalog_item, items))
    df = pd.DataFrame(rows)
    if not df.empty and "_yield_sort" in df.columns:
        df = df.sort_values("_yield_sort", ascending=False).drop(columns=["_yield_sort"]).reset_index(drop=True)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# 2. 미국 배당주 TOP 100 & 한국 배당주 TOP 50 검증 유니버스 (총 150종목)
# ─────────────────────────────────────────────────────────────────────────────
TOP100_US_DIVIDEND: list[dict] = [
    # [1~8] 대표 배당성장 · 월배당 ETF
    {"ticker": "SCHD", "name": "슈왑 미국배당 ETF (SCHD)", "div_type": "배당성장 대표 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "VIG", "name": "뱅가드 배당성장 ETF (VIG)", "div_type": "배당성장 대형 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "VYM", "name": "뱅가드 고배당 ETF (VYM)", "div_type": "대형 고배당 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "DGRO", "name": "아이셰어즈 배당성장 (DGRO)", "div_type": "배당성장 코어 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "HDV", "name": "아이셰어즈 코어 고배당 (HDV)", "div_type": "방어형 고배당 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "NOBL", "name": "S&P500 배당귀족 ETF (NOBL)", "div_type": "25년+ 배당귀족 ETF", "sector": "배당 ETF", "default_freq": "분기(4회)"},
    {"ticker": "JEPI", "name": "JP모건 프리미엄인컴 (JEPI)", "div_type": "월배당 커버드콜 ETF", "sector": "월배당 ETF", "default_freq": "월배당(12회)"},
    {"ticker": "JEPQ", "name": "JP모건 나스닥인컴 (JEPQ)", "div_type": "월배당 나스닥 ETF", "sector": "월배당 ETF", "default_freq": "월배당(12회)"},
    # [9~108] 기존 검증 100대 배당킹 · 배당귀족 · 대형 배당성장주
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
    {"ticker": "MMM", "name": "3M (MMM)", "div_type": "산업재 배당", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "EMR", "name": "에머슨 일렉트릭 (EMR)", "div_type": "배당킹 65년+", "sector": "산업재", "default_freq": "분기(4회)"},
    {"ticker": "ITW", "name": "일리노이 툴 웍스 (ITW)", "div_type": "배당킹 50년+", "sector": "산업재", "default_freq": "분기(4회)"},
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

# 미국 TOP 100 정확히 100종목 유지 (상위 8개 대표 배당 ETF + 92개 우량 배당킹·귀족·리츠·BDC)
TOP100_US_DIVIDEND = TOP100_US_DIVIDEND[:100]

TOP50_KR_DIVIDEND: list[dict] = [
    {"ticker": "105560.KS", "name": "KB금융", "div_type": "밸류업 분기배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "055550.KS", "name": "신한지주", "div_type": "밸류업 분기배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "086790.KS", "name": "하나금융지주", "div_type": "밸류업 고배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "316140.KS", "name": "우리금융지주", "div_type": "초고배당 분기", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "024110.KS", "name": "기업은행", "div_type": "국책은행 고배당", "sector": "은행", "default_freq": "연(1회)"},
    {"ticker": "175330.KS", "name": "JB금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "분기(4회)"},
    {"ticker": "138930.KS", "name": "BNK금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "반기(2회)"},
    {"ticker": "139130.KS", "name": "iM금융지주", "div_type": "지방금융 고배당", "sector": "금융지주", "default_freq": "연(1회)"},
    {"ticker": "000810.KS", "name": "삼성화재", "div_type": "손보 배당성장", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "000815.KS", "name": "삼성화재우", "div_type": "우선주 보험고배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "005830.KS", "name": "DB손해보험", "div_type": "손보 고배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "032830.KS", "name": "삼성생명", "div_type": "생보 대형배당", "sector": "보험", "default_freq": "연(1회)"},
    {"ticker": "016360.KS", "name": "삼성증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "005940.KS", "name": "NH투자증권", "div_type": "증권 고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "039490.KS", "name": "키움증권", "div_type": "증권 밸류업", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "071050.KS", "name": "한국금융지주", "div_type": "증권지주 배당", "sector": "증권·금융", "default_freq": "연(1회)"},
    {"ticker": "003540.KS", "name": "대신증권", "div_type": "증권 초고배당", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "006800.KS", "name": "미래에셋증권", "div_type": "증권 주주환원", "sector": "증권", "default_freq": "연(1회)"},
    {"ticker": "017670.KS", "name": "SK텔레콤", "div_type": "통신 분기 고배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "030200.KS", "name": "KT", "div_type": "통신 분기배당", "sector": "통신", "default_freq": "분기(4회)"},
    {"ticker": "032640.KS", "name": "LG유플러스", "div_type": "통신 반기 고배당", "sector": "통신", "default_freq": "반기(2회)"},
    {"ticker": "033780.KS", "name": "KT&G", "div_type": "대표 반기 고배당", "sector": "필수소비재", "default_freq": "반기(2회)"},
    {"ticker": "088980.KS", "name": "맥쿼리인프라", "div_type": "인프라 반기 고배당", "sector": "인프라펀드", "default_freq": "반기(2회)"},
    {"ticker": "005930.KS", "name": "삼성전자", "div_type": "대표 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "005935.KS", "name": "삼성전자우", "div_type": "우선주 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "000660.KS", "name": "SK하이닉스", "div_type": "반도체 분기배당", "sector": "반도체·IT", "default_freq": "분기(4회)"},
    {"ticker": "005380.KS", "name": "현대차", "div_type": "완성차 분기배당", "sector": "자동차", "default_freq": "분기(4회)"},
    {"ticker": "005387.KS", "name": "현대차2우B", "div_type": "우선주 초고배당", "sector": "자동차", "default_freq": "분기(4회)"},
    {"ticker": "000270.KS", "name": "기아", "div_type": "완성차 고배당", "sector": "자동차", "default_freq": "연(1회)"},
    {"ticker": "012330.KS", "name": "현대모비스", "div_type": "부품 반기배당", "sector": "자동차부품", "default_freq": "반기(2회)"},
    {"ticker": "086280.KS", "name": "현대글로비스", "div_type": "물류 배당성장", "sector": "운송·물류", "default_freq": "연(1회)"},
    {"ticker": "161390.KS", "name": "한국타이어앤테크놀로지", "div_type": "타이어 고배당", "sector": "자동차부품", "default_freq": "연(1회)"},
    {"ticker": "005490.KS", "name": "POSCO홀딩스", "div_type": "철강 분기배당", "sector": "철강·소재", "default_freq": "분기(4회)"},
    {"ticker": "010130.KS", "name": "고려아연", "div_type": "비철금속 고배당", "sector": "소재·금속", "default_freq": "반기(2회)"},
    {"ticker": "034730.KS", "name": "SK", "div_type": "지주사 반기배당", "sector": "지주사", "default_freq": "반기(2회)"},
    {"ticker": "003550.KS", "name": "LG", "div_type": "지주사 안정배당", "sector": "지주사", "default_freq": "연(1회)"},
    {"ticker": "078930.KS", "name": "GS", "div_type": "지주사 고배당", "sector": "에너지·지주", "default_freq": "연(1회)"},
    {"ticker": "267250.KS", "name": "HD현대", "div_type": "지주사 분기배당", "sector": "조선·지주", "default_freq": "분기(4회)"},
    {"ticker": "028260.KS", "name": "삼성물산", "div_type": "대형 지주배당", "sector": "건설·상사", "default_freq": "연(1회)"},
    {"ticker": "018260.KS", "name": "삼성에스디에스", "div_type": "IT 현금부자", "sector": "IT서비스", "default_freq": "연(1회)"},
    {"ticker": "066570.KS", "name": "LG전자", "div_type": "가전 반기배당", "sector": "가전·전장", "default_freq": "반기(2회)"},
    {"ticker": "030000.KS", "name": "제일기획", "div_type": "광고 고배당", "sector": "미디어·광고", "default_freq": "연(1회)"},
    {"ticker": "012750.KS", "name": "에스원", "div_type": "보안 안정고배당", "sector": "보안·서비스", "default_freq": "연(1회)"},
    {"ticker": "021240.KS", "name": "코웨이", "div_type": "렌탈 배당성장", "sector": "생활가전", "default_freq": "연(1회)"},
    {"ticker": "097950.KS", "name": "CJ제일제당", "div_type": "식품 분기배당", "sector": "식품", "default_freq": "분기(4회)"},
    {"ticker": "271560.KS", "name": "오리온", "div_type": "제과 배당성장", "sector": "식품", "default_freq": "연(1회)"},
    {"ticker": "001120.KS", "name": "LX인터내셔널", "div_type": "상사 초고배당", "sector": "상사·에너지", "default_freq": "연(1회)"},
    {"ticker": "051600.KS", "name": "한전KPS", "div_type": "전력정비 고배당", "sector": "유틸리티", "default_freq": "연(1회)"},
    {"ticker": "058470.KQ", "name": "리노공업", "div_type": "코스닥 우량배당", "sector": "반도체·부품", "default_freq": "연(1회)"},
    {"ticker": "395400.KS", "name": "SK리츠", "div_type": "국내 분기리츠", "sector": "리츠(REIT)", "default_freq": "분기(4회)"},
]

# 하위 호환 별칭 유지
TOP100_KR_DIVIDEND = TOP50_KR_DIVIDEND
TOP50_US_DIVIDEND = TOP100_US_DIVIDEND[:50]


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


def _fetch_one_board_item(item: dict, market: str) -> dict:
    tk = item["ticker"]
    is_kr = (market == "KR") or bool(re.fullmatch(r"\d{6}\.(KS|KQ)", tk.upper()))
    ccy = "KRW" if is_kr else "USD"
    sector_txt = item.get("sector") or ""
    is_etf_like = ("ETF" in sector_txt.upper()) or (tk.upper() in KNOWN_DIV_ETFS)
    is_bank_like = (not is_etf_like) and any(k in sector_txt for k in ("금융", "은행", "보험", "증권"))
    is_reit_like = (not is_etf_like) and any(k in sector_txt for k in ("리츠", "REIT", "인프라", "BDC"))

    price = None
    mcap = None
    opm = None
    roe = None
    cash = None
    debt = None
    curr_r = None
    dte = None
    payout = None
    fcf_payout_est = None
    pe = None

    yf_inf: dict = {}
    n_inf: dict = {}
    divs = pd.Series(dtype=float)

    # 한국 종목: 네이버 KRX 공식 실시간 데이터(시세·시총·PER·배당률·OPM·ROE·부채비율·연간DPS) 항상 확보
    if is_kr:
        try:
            m_kr = re.fullmatch(r"(\d{6})\.(KS|KQ)", tk.upper())
            if m_kr:
                n_inf = (fetch_naver_kr_full_fallback(m_kr.group(1), include_chart=False) or {}).get("info") or {}
                price = _finite_num(n_inf.get("currentPrice") or n_inf.get("regularMarketPrice"))
                mcap = _finite_num(n_inf.get("marketCap"))
                opm_n = _finite_num(n_inf.get("operatingMargins"))
                if opm_n is not None and -2.0 <= opm_n <= 1.0:
                    opm = round(opm_n * 100.0, 1)
                roe_n = _finite_num(n_inf.get("returnOnEquity"))
                if roe_n is not None and -2.0 <= roe_n <= 5.0:
                    roe = round(roe_n * 100.0, 1)
                pe_n = _finite_num(n_inf.get("trailingPE") or n_inf.get("forwardPE"))
                if pe_n is not None and 0.0 < pe_n < 300.0:
                    pe = round(pe_n, 1)
                dte_n = _finite_num(n_inf.get("naverDebtRatio"))
                if dte_n is not None and 0.0 <= dte_n <= 5000.0:
                    dte = round(dte_n, 1)
                cr_n = _finite_num(n_inf.get("currentRatio"))
                if cr_n is not None and 0.0 < cr_n <= 50.0:
                    curr_r = round(cr_n, 2)
                pr_n = _finite_num(n_inf.get("payoutRatio"))
                if pr_n is not None and 0.0 < pr_n <= 5.0:
                    payout = round(pr_n * 100.0, 1)
        except Exception:
            pass

    # Yahoo Finance (미국 주력 + 한국 현금/차입금/배당락일 시계열 보강)
    try:
        stock = yf.Ticker(tk)
        yf_inf = stock.info or {}
        if str(yf_inf.get("quoteType") or "").upper() == "ETF":
            is_etf_like = True
        if price is None:
            price = _finite_num(yf_inf.get("currentPrice") or yf_inf.get("regularMarketPrice"))
        if mcap is None:
            mcap = _finite_num(yf_inf.get("marketCap") or yf_inf.get("totalAssets"))
        if opm is None:
            opm_raw = _finite_num(yf_inf.get("operatingMargins"))
            if opm_raw is not None and -2.0 <= opm_raw <= 1.0:
                opm = round(opm_raw * 100.0, 1)
        if roe is None:
            roe_raw = _finite_num(yf_inf.get("returnOnEquity"))
            if roe_raw is not None and -2.0 <= roe_raw <= 5.0:
                roe = round(roe_raw * 100.0, 1)
        cash = _finite_num(yf_inf.get("totalCash"))
        debt = _finite_num(yf_inf.get("totalDebt"))
        if curr_r is None:
            cr_raw = _finite_num(yf_inf.get("currentRatio"))
            if cr_raw is not None and 0.0 < cr_raw <= 50.0:
                curr_r = round(cr_raw, 2)
        if dte is None:
            dte_raw = _finite_num(yf_inf.get("debtToEquity"))
            if dte_raw is not None and 0.0 <= dte_raw <= 5000.0:
                dte = round(dte_raw, 1)
        if payout is None:
            pr_raw = _finite_num(yf_inf.get("payoutRatio"))
            if pr_raw is not None and 0.0 < pr_raw <= 5.0:
                payout = round(pr_raw * 100.0, 1)
        if pe is None:
            pe_raw = _finite_num(yf_inf.get("trailingPE") or yf_inf.get("forwardPE"))
            if pe_raw is not None and 0.0 < pe_raw < 300.0:
                pe = round(pe_raw, 1)
        divs = stock.dividends
    except Exception:
        pass

    # 미국 종목 Yahoo 429 차단 시 네이버 해외주식 폴백
    if not is_kr and (price is None or mcap is None):
        try:
            n_inf = (fetch_naver_world_fallback(tk) or {}).get("info") or {}
            if price is None:
                price = _finite_num(n_inf.get("currentPrice") or n_inf.get("regularMarketPrice"))
            if mcap is None:
                mcap = _finite_num(n_inf.get("marketCap"))
            if opm is None:
                opm_fb = _finite_num(n_inf.get("operatingMargins"))
                if opm_fb is not None and -2.0 <= opm_fb <= 1.0:
                    opm = round(opm_fb * 100.0, 1)
            if pe is None:
                pe_fb = _finite_num(n_inf.get("trailingPE") or n_inf.get("forwardPE"))
                if pe_fb and 0 < pe_fb < 300:
                    pe = round(pe_fb, 1)
        except Exception:
            pass

    snap = compute_accurate_dividend_snapshot(
        ticker=tk,
        price=price,
        yf_info=yf_inf,
        divs=divs,
        naver_info=n_inf,
        is_kr=is_kr,
        is_etf=is_etf_like,
        default_freq=item.get("default_freq") or "-",
    )
    price = snap["price"]
    div_yield = snap["div_yield_pct"]
    cagr_5y = snap["eff_cagr"]
    streak_inc = snap["streak_inc"]
    streak_paid = snap["streak_paid"]
    freq_n = snap["freq_n"]
    freq_short = snap["freq_short"]
    is_recent_suspended = snap["is_recent_suspended"]

    # 무형자산 상각(예: ABBV) 등으로 GAAP 배당성향이 100%를 넘더라도 실제 FCF 배당성향이 건전한지 교차검증
    fcf_raw = _finite_num(yf_inf.get("freeCashflow"))
    sh_raw = _finite_num(yf_inf.get("sharesOutstanding") or yf_inf.get("impliedSharesOutstanding"))
    if fcf_raw and fcf_raw > 0 and snap["annual_dps"] and sh_raw and sh_raw > 0:
        fp_calc = (snap["annual_dps"] * sh_raw / fcf_raw) * 100.0
        if 0.0 < fp_calc <= 300.0:
            fcf_payout_est = round(fp_calc, 1)

    price_str = (f"{price:,.0f}원" if ccy == "KRW" else f"${price:,.2f}") if price is not None else "-"
    mcap_str = _fmt_big_money_compact(mcap, ccy)
    cash_raw_str = _fmt_big_money_compact(cash, ccy)

    # 현금 안전도 판정
    cash_grade_num = 0
    if is_etf_like:
        cash_safety = "📦 ETF (분산 포트폴리오)"
        cash_detail = "우량주 분산 보유"
        cash_grade_num = 4
    elif is_bank_like:
        cash_safety = "🏦 금융업 (자본·ROE 기준)"
        cash_detail = cash_raw_str if cash_raw_str != "-" else "예금·자본 구조"
        cash_grade_num = 3
    elif is_reit_like:
        cash_safety = "🏢 리츠·인프라 (임대현금)"
        cash_detail = cash_raw_str if cash_raw_str != "-" else "실물자산 담보"
        cash_grade_num = 3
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
                cash_safety = "🔴 주의 (차입 부담)"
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

    if is_etf_like:
        opm_str = "ETF 분산"
    elif opm is not None:
        opm_str = f"{opm:.1f}%"
    elif is_bank_like and roe is not None:
        opm_str = f"ROE {roe:.1f}%"
    else:
        opm_str = "-"

    if is_etf_like:
        payout_str = "ETF 분배"
    elif is_reit_like and payout is not None and payout > 100.0:
        payout_str = "리츠(FCF기준)"
    elif payout is not None and payout > 100.0 and fcf_payout_est is not None and fcf_payout_est <= 82.0:
        payout_str = f"FCF {fcf_payout_est:.0f}%"
    elif payout is not None:
        payout_str = f"{payout:.0f}%"
    elif fcf_payout_est is not None:
        payout_str = f"FCF {fcf_payout_est:.0f}%"
    else:
        payout_str = "-"

    chowder_v = round(div_yield + cagr_5y, 1) if (div_yield is not None and div_yield > 0 and cagr_5y is not None) else None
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

    payout_over_limit = (
        payout is not None
        and payout > 100.0
        and not is_reit_like
        and not is_bank_like
        and not is_etf_like
        and not (fcf_payout_est is not None and fcf_payout_est <= 82.0)
    )
    red_flag = (
        is_recent_suspended
        or payout_over_limit
        or (opm is not None and opm <= 0.0 and not is_etf_like)
        or (cagr_5y is not None and cagr_5y <= -8.0)
    )
    green_ok = (
        (not red_flag)
        and (div_yield is not None and div_yield > 0.0)
        and (
            is_etf_like
            or (cagr_5y is not None and cagr_5y >= 0.0)
            or (div_yield is not None and div_yield >= 3.5)
        )
        and (
            is_etf_like
            or is_bank_like
            or is_reit_like
            or (payout is None or payout <= 85.0 or (fcf_payout_est is not None and fcf_payout_est <= 78.0))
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

    freq_n_eff = int(freq_n) if freq_n > 0 else (12 if "월" in freq_short else (4 if "분기" in freq_short else (2 if "반기" in freq_short else 1)))
    if is_etf_like:
        payout_num = None
    elif payout is not None and payout > 100.0 and fcf_payout_est is not None and fcf_payout_est <= 82.0:
        payout_num = round(float(fcf_payout_est), 1)
    elif payout is not None:
        payout_num = round(float(payout), 1)
    elif fcf_payout_est is not None:
        payout_num = round(float(fcf_payout_est), 1)
    else:
        payout_num = None

    mcap_unit = None
    if mcap is not None and mcap > 0:
        mcap_unit = round(float(mcap) / 1e12, 2) if is_kr else round(float(mcap) / 1e9, 1)

    streak_num = int(streak_inc) if streak_inc >= 3 else (int(streak_paid) if streak_paid >= 3 else None)
    yield_num = 0.0 if is_recent_suspended else (round(float(div_yield), 2) if div_yield is not None else None)
    price_num = (round(float(price), 0) if is_kr else round(float(price), 2)) if price is not None else None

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
        "_yield_num": yield_num,
        "_growth_num": round(float(cagr_5y), 1) if cagr_5y is not None else None,
        "_mcap_unit": mcap_unit,
        "_opm_num": round(float(opm), 1) if (not is_etf_like and opm is not None) else None,
        "_payout_num": payout_num,
        "_streak_num": streak_num,
        "_chowder_num": round(float(chowder_v), 1) if chowder_v is not None else None,
        "_pe_num": round(float(pe), 1) if pe is not None else None,
        "_price_num": price_num,
        "_mcap": float(mcap) if mcap is not None else -1.0,
        "_yield": float(div_yield) if div_yield is not None else -1.0,
        "_growth": float(cagr_5y) if cagr_5y is not None else -999.0,
        "_opm": float(opm) if opm is not None else -999.0,
        "_cash": float(cash) if cash is not None else -1.0,
        "_cash_grade": int(cash_grade_num),
        "_chowder": float(chowder_v) if chowder_v is not None else -999.0,
        "_freq_n": freq_n_eff,
    }


def fetch_top_dividend_board(market: str = "US") -> pd.DataFrame:
    """미국(US) TOP 100 또는 한국(KR) TOP 50 배당주 실시간 지표 일괄 조회"""
    m_key = "KR" if str(market).upper() == "KR" else "US"
    items = TOP50_KR_DIVIDEND if m_key == "KR" else TOP100_US_DIVIDEND
    workers = 16 if m_key == "KR" else 20
    with ThreadPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(lambda it: _fetch_one_board_item(it, m_key), items))
    df = pd.DataFrame(rows)
    if not df.empty and "_yield" in df.columns:
        df = df.sort_values("_yield", ascending=False).reset_index(drop=True)
    return df


fetch_top200_us_top50_kr_board = fetch_top_dividend_board
fetch_top100_dividend_board = fetch_top_dividend_board
fetch_top50_dividend_board = fetch_top_dividend_board
_fetch_one_top100_item = _fetch_one_board_item
_fetch_one_top50_item = _fetch_one_board_item
