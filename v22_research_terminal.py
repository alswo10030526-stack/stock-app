from __future__ import annotations

from datetime import datetime
import json
import math
import re
from typing import Any

import pandas as pd


KNOWN_BDC_TICKERS = {
    "MAIN", "ARCC", "OBDC", "FSK", "BXSL", "HTGC", "GBDC", "PSEC",
    "TRIN", "CSWC", "TSLX", "NMFC", "BCSF", "OCSL", "GAIN", "GLAD",
}

KNOWN_REIT_TICKERS = {
    "O", "PLD", "AMT", "CCI", "EQIX", "DLR", "PSA", "SPG", "VICI",
    "WELL", "AVB", "EQR", "INVH", "MAA", "ARE", "WPC", "NNN", "STAG",
    "395400.KS", "330590.KS", "365550.KS", "348950.KS", "088980.KS",
}


def _fnum(val: Any) -> float | None:
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        fv = float(val)
        return fv if math.isfinite(fv) else None
    except Exception:
        return None


def _fmt_money(val: float | None, ccy: str) -> str:
    fv = _fnum(val)
    if fv is None:
        return "확인 불가"
    c = (ccy or "USD").upper()
    sign = "-" if fv < 0 else ""
    av = abs(fv)
    if c == "KRW":
        if av >= 1e12:
            return f"{sign}{av / 1e12:,.2f}조"
        if av >= 1e8:
            return f"{sign}{av / 1e8:,.0f}억"
        return f"{sign}{av:,.0f}원"
    if c == "USD":
        if av >= 1e12:
            return f"{sign}${av / 1e12:,.2f}T"
        if av >= 1e9:
            return f"{sign}${av / 1e9:,.2f}B"
        if av >= 1e6:
            return f"{sign}${av / 1e6:,.1f}M"
        return f"{sign}${av:,.0f}"
    if av >= 1e9:
        return f"{sign}{av / 1e9:,.2f}B {c}"
    if av >= 1e6:
        return f"{sign}{av / 1e6:,.1f}M {c}"
    return f"{sign}{av:,.0f} {c}"


def _fmt_pct(val: float | None, digits: int = 1, plus: bool = False) -> str:
    fv = _fnum(val)
    if fv is None:
        return "확인 불가"
    fmt = f"{{:{'+' if plus else ''}.{digits}f}}%"
    return fmt.format(fv)


def _fmt_mult(val: float | None, digits: int = 2, suffix: str = "x") -> str:
    fv = _fnum(val)
    if fv is None:
        return "확인 불가"
    return f"{fv:.{digits}f}{suffix}"


def _extract_dated_map(df: pd.DataFrame | None, candidates: list[str]) -> dict[str, float]:
    """재무제표 DataFrame에서 후보 계정과목 중 가장 먼저 매칭되는 행을 {YYYY-MM-DD: float}로 반환."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return {}
    norm_idx = {re.sub(r"[^a-z0-9가-힣]", "", str(idx).lower()): idx for idx in df.index}
    for cand in candidates:
        key = re.sub(r"[^a-z0-9가-힣]", "", cand.lower())
        if key in norm_idx:
            row = df.loc[norm_idx[key]]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            out: dict[str, float] = {}
            for col, val in row.items():
                fv = _fnum(val)
                if fv is not None:
                    d_str = str(col)[:10]
                    out[d_str] = fv
            if out:
                return dict(sorted(out.items(), key=lambda kv: kv[0]))
    return {}


def _ttm_sum(q_df: pd.DataFrame | None, candidates: list[str], latest_annual_date: str | None) -> float | None:
    m = _extract_dated_map(q_df, candidates)
    if len(m) < 4:
        return None
    dates = sorted(m.keys())
    if latest_annual_date and dates[-1] <= latest_annual_date:
        return None
    last4 = [m[d] for d in dates[-4:]]
    return float(sum(last4))


def _latest_q_val(q_df: pd.DataFrame | None, candidates: list[str]) -> tuple[float | None, str | None]:
    m = _extract_dated_map(q_df, candidates)
    if not m:
        return None, None
    d = sorted(m.keys())[-1]
    return m[d], d


def compute_v22_cagr(
    fy_vals: list[float | None],
    ccy: str,
    is_money: bool = True,
    is_shares: bool = False,
) -> dict[str, Any]:
    """
    [5. 계산·데이터 정합성 규칙] 강제 반영:
    - FY-3(index 0) 또는 FY0(index 3) 중 하나라도 0 이하이면 CAGR 계산 금지 ->
      '흑자전환 / 적자전환 / 적자지속(산출 불가)' + 절대액 증감 표시
    - FY-3 미확보 시 '2년 CAGR(FY-2→FY0)'로 라벨 자동 변경 (1년만 있으면 '1년 증감(FY-1→FY0)')
    """
    end_v = _fnum(fy_vals[3]) if len(fy_vals) >= 4 else None
    if end_v is None:
        return {"text": "확인 불가", "cagr": None, "span": 0, "basis": "데이터 부족", "kind": "unknown"}

    start_idx = None
    for idx in (0, 1, 2):
        if idx < len(fy_vals) and _fnum(fy_vals[idx]) is not None:
            start_idx = idx
            break
    if start_idx is None:
        return {"text": "확인 불가", "cagr": None, "span": 0, "basis": "비교 연도 부족", "kind": "unknown"}

    start_v = float(_fnum(fy_vals[start_idx]))  # type: ignore[arg-type]
    span = 3 - start_idx
    basis_lbl = (
        "3년 CAGR(FY-3→FY0)"
        if span == 3
        else ("2년 CAGR(FY-2→FY0)" if span == 2 else "1년 증감(FY-1→FY0)")
    )

    diff = end_v - start_v
    if is_money:
        diff_s = ("+" if diff > 0 else "") + _fmt_money(diff, ccy)
    elif is_shares:
        pct_tot = ((end_v / start_v) - 1.0) * 100.0 if start_v > 0 else 0.0
        diff_s = f"총 {pct_tot:+.1f}%"
    else:
        diff_s = f"{diff:+.1f}%p"

    # 둘 중 하나라도 0 이하(적자/음수)이면 CAGR 계산 절대 금지
    if start_v <= 0 or end_v <= 0:
        if start_v <= 0 and end_v > 0:
            return {
                "text": f"흑자전환 ({diff_s})",
                "cagr": None,
                "span": span,
                "basis": basis_lbl,
                "kind": "turn_pos",
            }
        if start_v > 0 and end_v <= 0:
            return {
                "text": f"적자전환 ({diff_s})",
                "cagr": None,
                "span": span,
                "basis": basis_lbl,
                "kind": "turn_neg",
            }
        return {
            "text": f"적자지속·산출불가 ({diff_s})",
            "cagr": None,
            "span": span,
            "basis": basis_lbl,
            "kind": "loss_cont",
        }

    cagr = ((end_v / start_v) ** (1.0 / span) - 1.0) * 100.0
    sub_tag = "" if span == 3 else f" [{ '2년 CAGR(FY-2→FY0)' if span == 2 else '1년(FY-1→FY0)' }]"
    if is_shares:
        tot_chg = ((end_v / start_v) - 1.0) * 100.0
        return {
            "text": f"{tot_chg:+.1f}% (연 {cagr:+.1f}%){sub_tag}",
            "cagr": round(cagr, 2),
            "total_pct": round(tot_chg, 2),
            "span": span,
            "basis": basis_lbl,
            "kind": "ok",
        }
    return {
        "text": f"{cagr:+.1f}%{sub_tag}",
        "cagr": round(cagr, 2),
        "span": span,
        "basis": basis_lbl,
        "kind": "ok",
    }


def detect_v22_entity_mode(
    ticker: str,
    display_name: str,
    sector: str,
    industry: str,
    summary: str = "",
) -> tuple[str, str, list[str]]:
    """
    기업 유형 자동 감지:
    - 'general': 일반 기업 (v2.2)
    - 'financial': 은행·보험·카드·증권
    - 'bdc': BDC (RIC)
    - 'reit': 리츠 (REITs)
    반환: (mode, 적용불가 1줄 배너 사유, 자동 업종 보정 태그 리스트)
    """
    tk_u = (ticker or "").upper().strip()
    nm = (display_name or "").strip()
    si = f"{sector} {industry}".lower()
    full_txt = f"{si} {nm.lower()} {(summary or '')[:400].lower()}"

    tags: list[str] = []
    if any(k in si for k in ("software", "cloud", "internet content", "information technology services")):
        tags.append("saas")
    if any(k in full_txt for k in ("semiconductor", "반도체", "하이닉스", "메모리", "철강", "steel", "chemical", "화학", "해운", "정유", "auto")):
        tags.append("cyclical")
    if any(k in si for k in ("oil & gas", "energy", "mining", "metals", "gold", "copper")) or any(k in nm for k in ("에너지", "석유", "광업")):
        tags.append("commodity")

    # 1) BDC 감지
    if tk_u in KNOWN_BDC_TICKERS or "business development" in full_txt or re.search(r"\bbdc\b", full_txt):
        return (
            "bdc",
            "BDC(중소기업 대출 투자회사·RIC)는 이자·배당 투자수익의 90%+를 의무 배당하고 레버리지가 본업이므로, 일반 제조·IT용 EBITDA·유동비율·FCF 기준 대신 NII 커버리지·NAV·Non-Accrual·PIK·규제 D/E 전용 판정표를 적용합니다.",
            tags,
        )

    # 2) 리츠(REITs) / 인프라펀드 감지
    if tk_u in KNOWN_REIT_TICKERS or any(k in full_txt for k in ("reit", "리츠", "맥쿼리인프라")):
        return (
            "reit",
            "리츠(REITs)는 대규모 부동산 감가상각으로 GAAP 순이익이 과소계상되고 담보차입이 기본 구조이므로, 일반 기업용 PER·유동비율·순이익 배당성향 대신 FFO/AFFO·LTV·이자보상·만기구조 전용 판정표를 적용합니다.",
            tags,
        )

    # 3) 은행·보험·카드·증권 감지 (단, Visa/Mastercard 등 결제 네트워크 IT는 제외)
    is_pay_tech = any(k in si for k in ("transaction & payment", "payment", "financial data & stock exchanges")) or tk_u in {"V", "MA", "PYPL", "SPGI", "MCO", "MSCI"}
    is_fin = (not is_pay_tech) and (
        any(k in si for k in ("bank", "insurance", "capital markets", "credit services", "asset management", "financial conglomerates"))
        or any(k in nm for k in ("금융", "은행", "보험", "화재", "생명", "증권", "카드", "캐피탈"))
        or ("financial" in si and any(k in nm.lower() for k in ("bank", "financial", "group", "insur", "capital")))
    )
    if is_fin:
        return (
            "financial",
            "은행·보험·증권 등 금융회사는 고객 예금·책임준비금이 부채로 잡히고 운전잣본·EBITDA·일반 FCF 개념이 성립하지 않으므로, 일반 기업 10대 기준 대신 ROE·PBR·NIM·CET1·건전성(NPL·충당금) 전용 판정표를 적용합니다.",
            tags,
        )

    return ("general", "", tags)


def _cf_sign(v: float | None) -> str:
    fv = _fnum(v)
    if fv is None:
        return "?"
    if fv > 0:
        return "+"
    if fv < 0:
        return "-"
    return "0"


def build_v22_company_payload(
    ticker: str,
    display_name: str,
    bundle: dict[str, Any],
    naver_bundle: dict[str, Any] | None = None,
    metrics: dict[str, Any] | None = None,
    forecast: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    실제 공시 재무제표(Yahoo Finance / SEC EDGAR / 네이버 금융 폴백)에서 v2.2 표준 JSON 페이로드를 생성합니다.
    * 미확보 필드는 절대 추정/날조하지 않고 None('확인 불가(사유)')으로 남겨 데이터 신뢰도 배지에 즉시 반영합니다.
    """
    info = dict((bundle or {}).get("info") or {})
    fin: pd.DataFrame = (bundle or {}).get("financials") if isinstance((bundle or {}).get("financials"), pd.DataFrame) else pd.DataFrame()
    bs: pd.DataFrame = (bundle or {}).get("balance_sheet") if isinstance((bundle or {}).get("balance_sheet"), pd.DataFrame) else pd.DataFrame()
    cf: pd.DataFrame = (bundle or {}).get("cashflow") if isinstance((bundle or {}).get("cashflow"), pd.DataFrame) else pd.DataFrame()
    q_fin: pd.DataFrame = (bundle or {}).get("q_financials") if isinstance((bundle or {}).get("q_financials"), pd.DataFrame) else pd.DataFrame()
    q_bs: pd.DataFrame = (bundle or {}).get("q_balance_sheet") if isinstance((bundle or {}).get("q_balance_sheet"), pd.DataFrame) else pd.DataFrame()
    q_cf: pd.DataFrame = (bundle or {}).get("q_cashflow") if isinstance((bundle or {}).get("q_cashflow"), pd.DataFrame) else pd.DataFrame()
    m = metrics or {}

    is_kr = bool(re.search(r"\.(KS|KQ)$", (ticker or "").upper()) or re.fullmatch(r"\d{6}", (ticker or "").strip()))
    trade_ccy = str(m.get("currency") or info.get("currency") or ("KRW" if is_kr else "USD")).upper()
    fin_ccy = str(m.get("fin_currency") or info.get("financialCurrency") or trade_ccy).upper()
    unit_label = "조 원 · 억 원 (KRW)" if fin_ccy == "KRW" else ("$B · $M (USD)" if fin_ccy == "USD" else fin_ccy)

    sector = str(info.get("sector") or ("Financial Services" if any(k in (display_name or "") for k in ("금융", "은행", "보험", "화재", "생명", "증권")) else "일반 산업"))
    industry = str(info.get("industry") or "")
    summary_txt = str(info.get("koreanSummary") or info.get("longBusinessSummary") or "")

    auto_mode, mode_banner, auto_tags = detect_v22_entity_mode(ticker, display_name, sector, industry, summary_txt)

    # 연간 시계열 추출
    rev_map = _extract_dated_map(fin, ["Total Revenue", "Operating Revenue"])
    op_map = _extract_dated_map(fin, ["Operating Income", "Total Operating Income As Reported", "EBIT"])
    ebit_map = _extract_dated_map(fin, ["EBIT", "Operating Income"])
    ebitda_map = _extract_dated_map(fin, ["EBITDA", "Normalized EBITDA"])
    ni_map = _extract_dated_map(fin, ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"])
    tax_rate_map = _extract_dated_map(fin, ["Tax Rate For Calcs"])
    tax_prov_map = _extract_dated_map(fin, ["Tax Provision"])
    pretax_map = _extract_dated_map(fin, ["Pretax Income"])
    int_exp_map = _extract_dated_map(fin, ["Interest Expense", "Interest Expense Non Operating"])
    int_inc_map = _extract_dated_map(fin, ["Interest Income", "Interest Income Non Operating"])
    unusual_map = _extract_dated_map(fin, ["Total Unusual Items", "Special Income Charges", "Other Non Operating Income Expenses"])
    dil_sh_map = _extract_dated_map(fin, ["Diluted Average Shares", "Basic Average Shares"])

    # 네이버 연간 폴백 보강 (Yahoo 재무제표가 비어 있을 때)
    if not rev_map and naver_bundle and isinstance(naver_bundle.get("naver_finance_df"), pd.DataFrame) and not naver_bundle["naver_finance_df"].empty:
        ndf = naver_bundle["naver_finance_df"]
        for _, nrow in ndf.iterrows():
            ym = str(nrow.get("연도") or "")[:7]
            if not ym:
                continue
            d_key = f"{ym}-28"
            if _fnum(nrow.get("매출액_원")) is not None:
                rev_map[d_key] = float(nrow["매출액_원"])
            if _fnum(nrow.get("영업이익_원")) is not None:
                op_map[d_key] = float(nrow["영업이익_원"])
                ebit_map[d_key] = float(nrow["영업이익_원"])
            if _fnum(nrow.get("순이익_원")) is not None:
                ni_map[d_key] = float(nrow["순이익_원"])

    eq_map = _extract_dated_map(bs, ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    liab_map = _extract_dated_map(bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    assets_map = _extract_dated_map(bs, ["Total Assets"])
    debt_map = _extract_dated_map(bs, ["Total Debt", "Long Term Debt And Capital Lease Obligation"])
    cash_map = _extract_dated_map(bs, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"])
    ic_map = _extract_dated_map(bs, ["Invested Capital"])
    ca_map = _extract_dated_map(bs, ["Current Assets"])
    cl_map = _extract_dated_map(bs, ["Current Liabilities"])
    inv_map = _extract_dated_map(bs, ["Inventory"])
    def_rev_map = _extract_dated_map(bs, ["Current Deferred Revenue"])
    lease_map = _extract_dated_map(bs, ["Capital Lease Obligations", "Long Term Capital Lease Obligation"])
    gw_map = _extract_dated_map(bs, ["Goodwill And Other Intangible Assets"])
    gw_only_map = _extract_dated_map(bs, ["Goodwill"])
    intang_only_map = _extract_dated_map(bs, ["Other Intangible Assets"])
    ord_sh_map = _extract_dated_map(bs, ["Ordinary Shares Number", "Share Issued"])
    lt_eq_inv_map = _extract_dated_map(bs, ["Long Term Equity Investment", "Investments And Advances", "Available For Sale Securities"])

    ocf_map = _extract_dated_map(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    icf_map = _extract_dated_map(cf, ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities"])
    fcf_cf_map = _extract_dated_map(cf, ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities"])
    fcf_map = _extract_dated_map(cf, ["Free Cash Flow"])
    capex_map = _extract_dated_map(cf, ["Capital Expenditure", "Purchase Of PPE"])
    sbc_map = _extract_dated_map(cf, ["Stock Based Compensation"])
    div_paid_map = _extract_dated_map(cf, ["Cash Dividends Paid", "Common Stock Dividend Paid"])
    bb_paid_map = _extract_dated_map(cf, ["Repurchase Of Capital Stock", "Common Stock Payments"])
    wc_chg_map = _extract_dated_map(cf, ["Change In Working Capital"])
    mna_map = _extract_dated_map(cf, ["Purchase Of Business", "Net Business Purchase And Sale"])

    # 연도 축 정렬 (최대 최근 4개 결산연도 -> FY-3, FY-2, FY-1, FY0 슬롯에 우측 정렬 배치)
    all_dates = sorted(set(rev_map.keys()) | set(ni_map.keys()) | set(eq_map.keys()) | set(ocf_map.keys()))
    # 같은 연도에 중복 날짜가 있으면 최신 월 우선
    by_year: dict[str, str] = {}
    for d in all_dates:
        by_year[d[:4]] = d
    sorted_years = sorted(by_year.keys())
    recent_years = sorted_years[-4:]
    recent_dates = [by_year[y] for y in recent_years]
    pad_n = 4 - len(recent_dates)
    slot_dates: list[str | None] = [None] * pad_n + recent_dates
    slot_labels: list[str] = [
        f"FY-{3 - i} ({slot_dates[i][:4]})" if slot_dates[i] else f"FY-{3 - i} (-)"
        for i in range(4)
    ]

    latest_annual_date = recent_dates[-1] if recent_dates else None
    fiscal_month = 12
    if latest_annual_date and len(latest_annual_date) >= 7:
        try:
            fiscal_month = int(latest_annual_date[5:7])
        except Exception:
            fiscal_month = 12
    elif info.get("lastFiscalYearEnd"):
        try:
            fiscal_month = datetime.utcfromtimestamp(int(info["lastFiscalYearEnd"])).month
        except Exception:
            fiscal_month = 12

    def _at(mp: dict[str, float], d: str | None) -> float | None:
        if not d:
            return None
        if d in mp:
            return mp[d]
        yr = d[:4]
        for k, v in mp.items():
            if k.startswith(yr):
                return v
        return None

    # 이전 연도(기초 자본 계산용) 매핑
    def _prev_eq(slot_i: int) -> float | None:
        d_cur = slot_dates[slot_i]
        if not d_cur:
            return None
        cur_yr = d_cur[:4]
        prev_candidates = [v for k, v in sorted(eq_map.items()) if k[:4] < cur_yr]
        return prev_candidates[-1] if prev_candidates else None

    def _pick(*vals: float | None) -> float | None:
        for v in vals:
            if v is not None:
                return v
        return None

    # TTM / 분기말 추출 (분기 TTM이 없으면 metrics TTM -> 최근 연간 FY0 순으로 안전 폴백)
    ttm_rev = _pick(_ttm_sum(q_fin, ["Total Revenue", "Operating Revenue"], latest_annual_date), _fnum(m.get("ttm_rev")), _at(rev_map, slot_dates[3]))
    ttm_op = _pick(_ttm_sum(q_fin, ["Operating Income", "Total Operating Income As Reported", "EBIT"], latest_annual_date), _fnum(m.get("ttm_op")), _at(op_map, slot_dates[3]))
    ttm_ebit = _pick(_ttm_sum(q_fin, ["EBIT", "Operating Income"], latest_annual_date), _at(ebit_map, slot_dates[3]), ttm_op)
    ttm_ebitda = _pick(_ttm_sum(q_fin, ["EBITDA", "Normalized EBITDA"], latest_annual_date), _at(ebitda_map, slot_dates[3]))
    ttm_ni = _pick(_ttm_sum(q_fin, ["Net Income", "Net Income Common Stockholders"], latest_annual_date), _fnum(m.get("ttm_ni")), _at(ni_map, slot_dates[3]))
    ttm_int_exp = _pick(_ttm_sum(q_fin, ["Interest Expense", "Interest Expense Non Operating"], latest_annual_date), _at(int_exp_map, slot_dates[3]))
    ttm_int_inc = _pick(_ttm_sum(q_fin, ["Interest Income", "Interest Income Non Operating"], latest_annual_date), _at(int_inc_map, slot_dates[3]))

    ttm_ocf = _pick(_ttm_sum(q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], latest_annual_date), _at(ocf_map, slot_dates[3]))
    ttm_icf = _pick(_ttm_sum(q_cf, ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities"], latest_annual_date), _at(icf_map, slot_dates[3]))
    ttm_fin_cf = _pick(_ttm_sum(q_cf, ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities"], latest_annual_date), _at(fcf_cf_map, slot_dates[3]))
    ttm_capex = _pick(_ttm_sum(q_cf, ["Capital Expenditure", "Purchase Of PPE"], latest_annual_date), _fnum(m.get("ttm_capex")), _at(capex_map, slot_dates[3]))
    ttm_fcf = _pick(_ttm_sum(q_cf, ["Free Cash Flow"], latest_annual_date), _fnum(m.get("ttm_fcf")), _at(fcf_map, slot_dates[3]))
    if ttm_fcf is None and ttm_ocf is not None and ttm_capex is not None:
        ttm_fcf = ttm_ocf - abs(ttm_capex)
    ttm_sbc = _pick(_ttm_sum(q_cf, ["Stock Based Compensation"], latest_annual_date), _at(sbc_map, slot_dates[3]))

    q_eq, q_bs_date = _latest_q_val(q_bs, ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])
    if q_eq is None and slot_dates[3]:
        q_eq = _at(eq_map, slot_dates[3])
    q_liab, _ = _latest_q_val(q_bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    if q_liab is None and slot_dates[3]:
        q_liab = _at(liab_map, slot_dates[3])
    q_assets, _ = _latest_q_val(q_bs, ["Total Assets"])
    if q_assets is None and slot_dates[3]:
        q_assets = _at(assets_map, slot_dates[3])
    q_debt, _ = _latest_q_val(q_bs, ["Total Debt", "Long Term Debt And Capital Lease Obligation"])
    if q_debt is None and slot_dates[3]:
        q_debt = _at(debt_map, slot_dates[3])
    q_cash, _ = _latest_q_val(q_bs, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"])
    if q_cash is None and slot_dates[3]:
        q_cash = _at(cash_map, slot_dates[3])
    q_ca, _ = _latest_q_val(q_bs, ["Current Assets"])
    if q_ca is None and slot_dates[3]:
        q_ca = _at(ca_map, slot_dates[3])
    q_cl, _ = _latest_q_val(q_bs, ["Current Liabilities"])
    if q_cl is None and slot_dates[3]:
        q_cl = _at(cl_map, slot_dates[3])
    q_inv, _ = _latest_q_val(q_bs, ["Inventory"])
    if q_inv is None and slot_dates[3]:
        q_inv = _at(inv_map, slot_dates[3])
    q_def_rev, _ = _latest_q_val(q_bs, ["Current Deferred Revenue"])
    if q_def_rev is None and slot_dates[3]:
        q_def_rev = _at(def_rev_map, slot_dates[3])
    q_lease, _ = _latest_q_val(q_bs, ["Capital Lease Obligations", "Long Term Capital Lease Obligation"])
    if q_lease is None and slot_dates[3]:
        q_lease = _at(lease_map, slot_dates[3])
    q_ic, _ = _latest_q_val(q_bs, ["Invested Capital"])
    if q_ic is None and slot_dates[3]:
        q_ic = _at(ic_map, slot_dates[3])
    q_gw, _ = _latest_q_val(q_bs, ["Goodwill And Other Intangible Assets"])
    if q_gw is None:
        g1, _ = _latest_q_val(q_bs, ["Goodwill"])
        g2, _ = _latest_q_val(q_bs, ["Other Intangible Assets"])
        if g1 is not None or g2 is not None:
            q_gw = (g1 or 0.0) + (g2 or 0.0)
        elif slot_dates[3]:
            q_gw = _at(gw_map, slot_dates[3])
            if q_gw is None:
                ga = _at(gw_only_map, slot_dates[3])
                gb = _at(intang_only_map, slot_dates[3])
                if ga is not None or gb is not None:
                    q_gw = (ga or 0.0) + (gb or 0.0)
    q_lt_inv, _ = _latest_q_val(q_bs, ["Long Term Equity Investment", "Investments And Advances", "Available For Sale Securities"])
    if q_lt_inv is None and slot_dates[3]:
        q_lt_inv = _at(lt_eq_inv_map, slot_dates[3])

    # SaaS 태그 자동 보강 (이연수익/유동부채 >= 15%)
    if q_def_rev is not None and q_cl and q_cl > 0 and (q_def_rev / q_cl) >= 0.15 and "saas" not in auto_tags:
        auto_tags.append("saas")

    # ── 10대 항목 정밀 계산 ───────────────────────────────────────────────────
    # ① ROE (평균 자본 기준, 기말만 있으면 각주) & ROIC (미국 8-10%, 한국 9-11%)
    roe_fy: list[float | None] = []
    roe_end_only_flags: list[bool] = []
    roic_fy: list[float | None] = []
    eq_fy: list[float | None] = []

    for i in range(4):
        d = slot_dates[i]
        ni_v = _at(ni_map, d)
        eq_v = _at(eq_map, d)
        eq_fy.append(eq_v)
        prev_e = _prev_eq(i)
        if ni_v is not None and eq_v is not None and eq_v > 0:
            if prev_e is not None and prev_e > 0:
                avg_e = (prev_e + eq_v) / 2.0
                roe_fy.append(round((ni_v / avg_e) * 100.0, 2))
                roe_end_only_flags.append(False)
            else:
                roe_fy.append(round((ni_v / eq_v) * 100.0, 2))
                roe_end_only_flags.append(True)
        else:
            roe_fy.append(None)
            roe_end_only_flags.append(False)

        # ROIC = NOPAT / Invested Capital
        op_v = _at(op_map, d)
        tr_v = _at(tax_rate_map, d)
        if tr_v is None:
            tp = _at(tax_prov_map, d)
            pt = _at(pretax_map, d)
            tr_v = (tp / pt) if (tp is not None and pt and pt > 0 and 0 <= (tp / pt) <= 0.5) else 0.21
        if tr_v < 0 or tr_v > 0.5:
            tr_v = 0.21
        ic_v = _at(ic_map, d)
        if ic_v is None and eq_v is not None:
            db_v = _at(debt_map, d) or 0.0
            cs_v = _at(cash_map, d) or 0.0
            ic_v = eq_v + db_v - min(cs_v, db_v)
        if op_v is not None and ic_v is not None and ic_v > 0:
            roic_fy.append(round((op_v * (1.0 - tr_v) / ic_v) * 100.0, 2))
        else:
            roic_fy.append(None)

    # TTM ROE (평균자본) & TTM ROIC
    ttm_roe_avg = None
    ttm_roe_end_only = False
    if ttm_ni is not None and q_eq is not None and q_eq > 0:
        base_eq_for_ttm = eq_fy[2] if (eq_fy[3] == q_eq and eq_fy[2] and eq_fy[2] > 0) else (eq_fy[3] if (eq_fy[3] and eq_fy[3] > 0 and eq_fy[3] != q_eq) else None)
        if base_eq_for_ttm:
            ttm_roe_avg = round((ttm_ni / ((base_eq_for_ttm + q_eq) / 2.0)) * 100.0, 2)
        else:
            ttm_roe_avg = round((ttm_ni / q_eq) * 100.0, 2)
            ttm_roe_end_only = True
    elif _fnum(m.get("ttm_roe")) is not None:
        ttm_roe_avg = round(float(m["ttm_roe"]), 2)
        ttm_roe_end_only = True

    ttm_roic_v = _fnum(m.get("ttm_roic"))
    if ttm_roic_v is None and ttm_op is not None and q_ic is not None and q_ic > 0:
        ttm_roic_v = round((ttm_op * 0.79 / q_ic) * 100.0, 2)

    eq_shrink_illusion = False
    if eq_fy[0] and eq_fy[3] and eq_fy[0] > 0 and eq_fy[3] < eq_fy[0] * 0.85:
        if (roe_fy[3] or 0) > (roe_fy[0] or 0) and (roe_fy[3] or 0) >= 15.0:
            eq_shrink_illusion = True

    roic_target_low, roic_target_high = (9.0, 11.0) if is_kr else (8.0, 10.0)
    cur_roe = ttm_roe_avg if ttm_roe_avg is not None else roe_fy[3]
    cur_roic = ttm_roic_v if ttm_roic_v is not None else roic_fy[3]
    if cur_roe is None and cur_roic is None:
        st_1 = "unknown"
    elif (cur_roe is not None and cur_roe >= 12.0) and (cur_roic is None or cur_roic >= roic_target_high) and not eq_shrink_illusion:
        st_1 = "pass"
    elif (cur_roe is not None and cur_roe < 6.0) or (cur_roic is not None and cur_roic < roic_target_low * 0.75):
        st_1 = "fail"
    else:
        st_1 = "warn"

    fn_1_parts = [
        "ROE = 당기순이익 ÷ ((기초자본 + 기말자본) / 2)",
        f"ROIC 기준선: {'한국 9~11%' if is_kr else '미국·글로벌 8~10%'}",
    ]
    if any(roe_end_only_flags) or ttm_roe_end_only:
        fn_1_parts.append("*표시 연도는 전기 자본 미제공으로 [기말자본 기준] 산출")
    if eq_shrink_illusion:
        fn_1_parts.append("⚠️ 최근 3년간 자본총계 15%+ 감소(자사주 소각·누적결손)에 따른 ROE 착시 점검 필요")

    # ② 영업이익률 (GAAP)
    opm_fy: list[float | None] = []
    for i in range(4):
        rv = _at(rev_map, slot_dates[i])
        ov = _at(op_map, slot_dates[i])
        opm_fy.append(round((ov / rv) * 100.0, 2) if (rv and rv > 0 and ov is not None) else None)
    ttm_opm = round((ttm_op / ttm_rev) * 100.0, 2) if (ttm_rev and ttm_rev > 0 and ttm_op is not None) else _fnum(m.get("ttm_opm"))
    cur_opm = ttm_opm if ttm_opm is not None else opm_fy[3]
    opm_diff_txt = "확인 불가"
    for idx_s in (0, 1, 2):
        if opm_fy[idx_s] is not None and opm_fy[3] is not None:
            span_o = 3 - idx_s
            lbl_o = "" if span_o == 3 else f" ({span_o}년)"
            opm_diff_txt = f"{opm_fy[3] - opm_fy[idx_s]:+.1f}%p{lbl_o}"
            break
    if cur_opm is None:
        st_2 = "unknown"
    elif cur_opm >= 12.0 and (opm_fy[2] is None or cur_opm >= opm_fy[2] - 2.0):
        st_2 = "pass"
    elif cur_opm <= 0.0:
        st_2 = "fail"
    else:
        st_2 = "warn"

    # ③ 매출 3년 CAGR
    rev_fy = [_at(rev_map, slot_dates[i]) for i in range(4)]
    rev_cagr_obj = compute_v22_cagr(rev_fy, fin_ccy, is_money=True)
    if rev_cagr_obj["kind"] == "unknown" and ttm_rev is None:
        st_3 = "unknown"
    elif rev_cagr_obj["cagr"] is not None:
        st_3 = "pass" if rev_cagr_obj["cagr"] >= 6.0 else ("warn" if rev_cagr_obj["cagr"] >= 0.0 else "fail")
    else:
        st_3 = "warn"

    # ④ 희석주식 수 변화율(3년) & 총액 vs 주당 성장 괴리
    sh_fy: list[float | None] = []
    sh_basis = "희석평균주식수(Diluted)"
    for i in range(4):
        sv = _at(dil_sh_map, slot_dates[i])
        if sv is None:
            sv = _at(ord_sh_map, slot_dates[i])
            if sv is not None:
                sh_basis = "보통주발행주식수(기말)"
        sh_fy.append(sv)
    q_sh = _fnum(info.get("impliedSharesOutstanding") or info.get("sharesOutstanding"))
    if q_sh is None and sh_fy[3] is not None:
        q_sh = sh_fy[3]
    sh_cagr_obj = compute_v22_cagr(sh_fy, fin_ccy, is_money=False, is_shares=True)

    ni_fy = [_at(ni_map, slot_dates[i]) for i in range(4)]
    ni_cagr_obj = compute_v22_cagr(ni_fy, fin_ccy, is_money=True)
    eps_fy = [
        (ni_fy[i] / sh_fy[i]) if (ni_fy[i] is not None and sh_fy[i] and sh_fy[i] > 0) else None
        for i in range(4)
    ]
    eps_cagr_obj = compute_v22_cagr(eps_fy, fin_ccy, is_money=False)
    per_share_gap_txt = "산출 불가(적자 또는 주식수 미상)"
    if ni_cagr_obj["cagr"] is not None and eps_cagr_obj["cagr"] is not None:
        gap_pp = round(eps_cagr_obj["cagr"] - ni_cagr_obj["cagr"], 2)
        per_share_gap_txt = f"순이익 CAGR {ni_cagr_obj['cagr']:+.1f}% vs 주당(EPS) CAGR {eps_cagr_obj['cagr']:+.1f}% (괴리 {gap_pp:+.1f}%p)"
    tot_sh_pct = sh_cagr_obj.get("total_pct")
    if tot_sh_pct is None:
        st_4 = "unknown"
    elif tot_sh_pct <= 1.5:
        st_4 = "pass"
    elif tot_sh_pct <= 6.0:
        st_4 = "warn"
    else:
        st_4 = "fail"

    # ⑤ 부채비율(총부채÷자본총계) 및 차입금 D/E (리스 포함 여부 배지)
    liab_eq_fy: list[float | None] = []
    debt_eq_fy: list[float | None] = []
    for i in range(4):
        ev = eq_fy[i]
        lv = _at(liab_map, slot_dates[i])
        dv = _at(debt_map, slot_dates[i])
        liab_eq_fy.append(round((lv / ev) * 100.0, 1) if (lv is not None and ev and ev > 0) else None)
        debt_eq_fy.append(round((dv / ev) * 100.0, 1) if (dv is not None and ev and ev > 0) else None)
    q_liab_eq = round((q_liab / q_eq) * 100.0, 1) if (q_liab is not None and q_eq and q_eq > 0) else _fnum(m.get("dte_liab"))
    q_debt_eq = round((q_debt / q_eq) * 100.0, 1) if (q_debt is not None and q_eq and q_eq > 0) else _fnum(m.get("dte_debt"))
    has_lease = bool(lease_map or (q_lease is not None and q_lease > 0))
    lease_badge = f"리스포함 ({_fmt_money(q_lease, fin_ccy)})" if (q_lease and q_lease > 0) else ("리스포함" if has_lease else "리스 별도미감지")

    cur_le = q_liab_eq if q_liab_eq is not None else liab_eq_fy[3]
    cur_de = q_debt_eq if q_debt_eq is not None else debt_eq_fy[3]
    if cur_le is None and cur_de is None:
        st_5 = "unknown"
    elif (cur_le is None or cur_le <= 150.0) and (cur_de is None or cur_de <= 80.0):
        st_5 = "pass"
    elif (cur_le is not None and cur_le > 250.0) or (cur_de is not None and cur_de > 150.0):
        st_5 = "fail"
    else:
        st_5 = "warn"

    # ⑥ 순부채/EBITDA(<=2.5x) · 이자보상배율(>=5x) · 신용등급
    nde_fy: list[float | None] = []
    icov_txt_fy: list[str] = []
    icov_num_fy: list[float | None] = []
    for i in range(4):
        d = slot_dates[i]
        dv = _at(debt_map, d)
        cv = _at(cash_map, d)
        ebda = _at(ebitda_map, d)
        ebt = _at(ebit_map, d)
        ie = _at(int_exp_map, d)
        ii = _at(int_inc_map, d)
        if dv is not None and cv is not None and ebda is not None and ebda > 0:
            nde_fy.append(round((dv - cv) / ebda, 2))
        else:
            nde_fy.append(None)

        # [5] 이자보상배율 예외 규칙: 순현금(순이자수익) 우위 -> N/A(충족), EBIT<=0 -> 적자(미산정)
        is_net_cash_yr = (dv is not None and cv is not None and dv <= cv) or (dv is not None and dv <= 0)
        is_net_int_inc_yr = (ii is not None and ie is not None and ii > abs(ie))
        if ebt is not None and ebt <= 0:
            icov_txt_fy.append("적자(미산정)")
            icov_num_fy.append(None)
        elif ebt is not None and ebt > 0 and (is_net_cash_yr or is_net_int_inc_yr or (ie is not None and abs(ie) == 0)):
            icov_txt_fy.append("N/A(충족)")
            icov_num_fy.append(round(ebt / abs(ie), 2) if (ie is not None and abs(ie) > 0) else None)
        elif ebt is not None and ie is not None and abs(ie) > 0:
            r_ic = round(ebt / abs(ie), 2)
            icov_txt_fy.append(f"{r_ic:.1f}x")
            icov_num_fy.append(r_ic)
        else:
            icov_txt_fy.append("확인 불가")
            icov_num_fy.append(None)

    q_nde = None
    if q_debt is not None and q_cash is not None and ttm_ebitda is not None and ttm_ebitda > 0:
        q_nde = round((q_debt - q_cash) / ttm_ebitda, 2)
    elif _fnum(m.get("net_debt_ebitda")) is not None:
        q_nde = round(float(m["net_debt_ebitda"]), 2)

    q_net_cash = (q_debt is not None and q_cash is not None and q_debt <= q_cash) or (q_debt is not None and q_debt <= 0)
    q_net_int_inc = (ttm_int_inc is not None and ttm_int_exp is not None and ttm_int_inc > abs(ttm_int_exp))
    q_icov_num: float | None = None
    if ttm_ebit is not None and ttm_ebit <= 0:
        q_icov_txt = "적자(미산정)"
    elif ttm_ebit is not None and ttm_ebit > 0 and (q_net_cash or q_net_int_inc):
        q_icov_txt = "N/A(충족)"
        q_icov_num = 999.0
    elif ttm_ebit is not None and ttm_int_exp is not None and abs(ttm_int_exp) > 0:
        q_icov_num = round(ttm_ebit / abs(ttm_int_exp), 2)
        q_icov_txt = f"{q_icov_num:.1f}x"
    elif _fnum(m.get("interest_cov")) is not None:
        q_icov_num = round(float(m["interest_cov"]), 2)
        q_icov_txt = "N/A(충족)" if q_icov_num >= 90 else f"{q_icov_num:.1f}x"
    else:
        q_icov_txt = "확인 불가"

    if q_nde is None and q_icov_txt == "확인 불가":
        st_6 = "unknown"
    elif q_icov_txt == "적자(미산정)" or (q_nde is not None and q_nde > 3.5) or (q_icov_num is not None and q_icov_num < 2.5):
        st_6 = "fail"
    elif (q_nde is None or q_nde <= 2.5) and (q_icov_txt == "N/A(충족)" or (q_icov_num is not None and q_icov_num >= 5.0)):
        st_6 = "pass"
    else:
        st_6 = "warn"

    # ⑦ 유동비율(>=150%) / 당좌비율(>=100%) + SaaS용 이연수익 제외 유동비율
    cr_fy: list[float | None] = []
    qr_fy: list[float | None] = []
    saas_cr_fy: list[float | None] = []
    for i in range(4):
        d = slot_dates[i]
        ca_v = _at(ca_map, d)
        cl_v = _at(cl_map, d)
        inv_v = _at(inv_map, d) or 0.0
        dr_v = _at(def_rev_map, d)
        cr_fy.append(round((ca_v / cl_v) * 100.0, 1) if (ca_v is not None and cl_v and cl_v > 0) else None)
        qr_fy.append(round(((ca_v - inv_v) / cl_v) * 100.0, 1) if (ca_v is not None and cl_v and cl_v > 0) else None)
        if ca_v is not None and cl_v and dr_v is not None and (cl_v - dr_v) > 0:
            saas_cr_fy.append(round((ca_v / (cl_v - dr_v)) * 100.0, 1))
        else:
            saas_cr_fy.append(None)

    q_cr = round((q_ca / q_cl) * 100.0, 1) if (q_ca is not None and q_cl and q_cl > 0) else (round(float(m["curr_r"]) * 100.0, 1) if _fnum(m.get("curr_r")) else None)
    q_qr = round(((q_ca - (q_inv or 0.0)) / q_cl) * 100.0, 1) if (q_ca is not None and q_cl and q_cl > 0) else (round(float(info["quickRatio"]) * 100.0, 1) if _fnum(info.get("quickRatio")) else None)
    q_saas_cr = round((q_ca / (q_cl - q_def_rev)) * 100.0, 1) if (q_ca is not None and q_cl and q_def_rev is not None and (q_cl - q_def_rev) > 0) else None

    eff_cr = q_saas_cr if ("saas" in auto_tags and q_saas_cr is not None) else q_cr
    if eff_cr is None and q_qr is None:
        st_7 = "unknown"
    elif (eff_cr is not None and eff_cr >= 150.0) and (q_qr is None or q_qr >= 100.0):
        st_7 = "pass"
    elif (eff_cr is not None and eff_cr < 100.0) and (q_qr is None or q_qr < 70.0):
        st_7 = "fail"
    else:
        st_7 = "warn"

    # ⑧ OCF vs 당기순이익
    ocf_fy = [_at(ocf_map, slot_dates[i]) for i in range(4)]
    ocf_ni_ratio_fy: list[float | None] = []
    for i in range(4):
        if ocf_fy[i] is not None and ni_fy[i] is not None and ni_fy[i] > 0:
            ocf_ni_ratio_fy.append(round((ocf_fy[i] / ni_fy[i]) * 100.0, 1))
        else:
            ocf_ni_ratio_fy.append(None)
    q_ocf_ni = round((ttm_ocf / ttm_ni) * 100.0, 1) if (ttm_ocf is not None and ttm_ni is not None and ttm_ni > 0) else None

    if ttm_ocf is None and ocf_fy[3] is None:
        st_8 = "unknown"
    else:
        chk_ocf = ttm_ocf if ttm_ocf is not None else ocf_fy[3]
        chk_ni = ttm_ni if ttm_ni is not None else ni_fy[3]
        if chk_ocf is not None and chk_ocf <= 0:
            st_8 = "fail"
        elif chk_ocf is not None and chk_ni is not None and chk_ni > 0:
            st_8 = "pass" if (chk_ocf / chk_ni) >= 0.9 else ("warn" if (chk_ocf / chk_ni) >= 0.6 else "fail")
        else:
            st_8 = "warn"

    # ⑨ 기본 FCF & SBC 차감 FCF
    fcf_fy: list[float | None] = []
    sbc_fy: list[float | None] = []
    fcf_ex_sbc_fy: list[float | None] = []
    for i in range(4):
        d = slot_dates[i]
        fv = _at(fcf_map, d)
        if fv is None:
            ov = _at(ocf_map, d)
            cx = _at(capex_map, d)
            if ov is not None and cx is not None:
                fv = ov - abs(cx)
        fcf_fy.append(fv)
        sv = _at(sbc_map, d)
        sbc_fy.append(sv)
        fcf_ex_sbc_fy.append((fv - abs(sv)) if (fv is not None and sv is not None) else None)

    ttm_fcf_ex_sbc = (ttm_fcf - abs(ttm_sbc)) if (ttm_fcf is not None and ttm_sbc is not None) else None
    fcf_cagr_obj = compute_v22_cagr(fcf_fy, fin_ccy, is_money=True)
    fcf_sbc_cagr_obj = compute_v22_cagr(fcf_ex_sbc_fy, fin_ccy, is_money=True)
    has_sbc_data = any(v is not None for v in sbc_fy) or (ttm_sbc is not None)

    cur_fcf = ttm_fcf if ttm_fcf is not None else fcf_fy[3]
    cur_fcf_sbc = ttm_fcf_ex_sbc if ttm_fcf_ex_sbc is not None else fcf_ex_sbc_fy[3]
    if cur_fcf is None:
        st_9 = "unknown"
    elif cur_fcf <= 0 or (cur_fcf_sbc is not None and cur_fcf_sbc <= 0):
        st_9 = "fail"
    elif fcf_cagr_obj["cagr"] is not None and fcf_cagr_obj["cagr"] >= 5.0:
        st_9 = "pass"
    else:
        st_9 = "warn"

    # ⑩ 현금흐름 부호 패턴 (영업+ / 투자- / 재무-)
    cf_pat_fy: list[str] = []
    for i in range(4):
        d = slot_dates[i]
        o_s = _cf_sign(_at(ocf_map, d))
        i_s = _cf_sign(_at(icf_map, d))
        f_s = _cf_sign(_at(fcf_cf_map, d))
        cf_pat_fy.append("확인 불가" if (o_s == "?" and i_s == "?" and f_s == "?") else f"({o_s}/{i_s}/{f_s})")
    ttm_pat = (
        "확인 불가"
        if (_cf_sign(ttm_ocf) == "?" and _cf_sign(ttm_icf) == "?")
        else f"({_cf_sign(ttm_ocf)}/{_cf_sign(ttm_icf)}/{_cf_sign(ttm_fin_cf)})"
    )
    active_pat = ttm_pat if ttm_pat != "확인 불가" else cf_pat_fy[3]
    if active_pat == "확인 불가":
        st_10 = "unknown"
    elif active_pat == "(+/-/-)":
        st_10 = "pass"
    elif active_pat.startswith("(+/-"):
        st_10 = "warn"
    elif active_pat.startswith("(-"):
        st_10 = "fail"
    else:
        st_10 = "warn"

    # 일반 기업 10대 판정표 행 조립
    capex_note = (
        f"CapEx/OCF {m['capex_to_ocf']:.1f}% · 최근 M&A유출 {_fmt_money(abs(_at(mna_map, slot_dates[3]) or 0), fin_ccy) if _at(mna_map, slot_dates[3]) else '미감지'}"
        if _fnum(m.get("capex_to_ocf")) is not None
        else "유지 vs 성장 CapEx 비중은 사업보고서 주석 확인(드로어 메모 가능)"
    )

    general_rows: list[dict[str, Any]] = [
        {
            "id": "g1",
            "num": "①",
            "name": "ROE(평균자본) & ROIC",
            "criteria": f"ROE ≥12% · ROIC ≥{'11%(KR)' if is_kr else '10%(US)'}",
            "fy": [
                (
                    f"{roe_fy[i]:.1f}%{'*' if roe_end_only_flags[i] else ''}"
                    + (f" / {roic_fy[i]:.1f}%" if roic_fy[i] is not None else " / -")
                )
                if roe_fy[i] is not None
                else "확인 불가"
                for i in range(4)
            ],
            "cagr": (
                f"{(roe_fy[3] - roe_fy[0]):+.1f}%p"
                if (roe_fy[0] is not None and roe_fy[3] is not None)
                else (f"{(roe_fy[3] - roe_fy[1]):+.1f}%p (2년)" if (roe_fy[1] is not None and roe_fy[3] is not None) else "-")
            ),
            "ttm": (
                f"ROE {ttm_roe_avg:.1f}%{'*' if ttm_roe_end_only else ''}"
                + (f" / ROIC {ttm_roic_v:.1f}%" if ttm_roic_v is not None else "")
            )
            if ttm_roe_avg is not None
            else "확인 불가",
            "status": st_1,
            "has_unknown_sub": bool(cur_roe is None or cur_roic is None),
            "formula": "ROE = 당기순이익 ÷ ((기초자본총계 + 기말자본총계) / 2) | ROIC = NOPAT ÷ 투하자본",
            "footnote": " · ".join(fn_1_parts),
            "raw_note": f"자본총계 추이: {' → '.join(_fmt_money(v, fin_ccy) for v in eq_fy)}",
        },
        {
            "id": "g2",
            "num": "②",
            "name": "영업이익률 (GAAP / 조정)",
            "criteria": "≥12% 및 마진 유지·개선",
            "fy": [_fmt_pct(v) for v in opm_fy],
            "fy_gaap": opm_fy,
            "fy_nongaap": [None, None, None, None],
            "cagr": opm_diff_txt,
            "ttm": f"GAAP {_fmt_pct(ttm_opm)} | 조정 미입력",
            "ttm_gaap": ttm_opm,
            "ttm_nongaap": None,
            "status": st_2,
            "has_unknown_sub": False,
            "formula": "GAAP 영업이익률 = 영업이익 ÷ 매출액 (Non-GAAP 조정치는 드로어/JSON 입력 시 동시 표기 및 토글)",
            "footnote": "SBC·무형자산상각비 제외 Non-GAAP 수치는 공시 비표준 지표이므로 미입력 시 임의 추정하지 않음",
            "raw_note": f"TTM 영업이익 {_fmt_money(ttm_op, fin_ccy)} / 매출 {_fmt_money(ttm_rev, fin_ccy)}",
        },
        {
            "id": "g3",
            "num": "③",
            "name": "매출 성장 & 핵심 사업부 믹스",
            "criteria": "3년 CAGR ≥6% (실질 성장)",
            "fy": [_fmt_money(v, fin_ccy) for v in rev_fy],
            "cagr": rev_cagr_obj["text"],
            "ttm": _fmt_money(ttm_rev, fin_ccy),
            "status": st_3,
            "has_unknown_sub": False,
            "formula": f"매출 성장률 산출 기준: {rev_cagr_obj['basis']} (적자/0 이하 시 CAGR 미산출 원칙)",
            "footnote": "행 우측 [믹스] 또는 드로어에서 핵심 사업부별 매출 비중(%) 입력·시각화 지원",
            "raw_note": f"연간 매출 원시 시계열 ({fin_ccy})",
        },
        {
            "id": "g4",
            "num": "④",
            "name": "희석주식 수 변화 & 주당 괴리",
            "criteria": "3년 누적 ≤+1.5% (자사주 소각 우대)",
            "fy": [f"{v / 1e6:,.1f}M주" if v is not None else "확인 불가" for v in sh_fy],
            "cagr": sh_cagr_obj["text"],
            "ttm": f"{q_sh / 1e6:,.1f}M주" if q_sh is not None else "확인 불가",
            "status": st_4,
            "has_unknown_sub": bool(tot_sh_pct is None),
            "formula": f"주식수 기준: {sh_basis} | 총액 성장 vs 주당(EPS) 성장 괴리 동시 점검",
            "footnote": per_share_gap_txt,
            "raw_note": f"SBC 유무: {'공시 확인됨' if has_sbc_data else 'CF 내 별도 미분리'}",
        },
        {
            "id": "g5",
            "num": "⑤",
            "name": "부채비율 & 차입금 D/E",
            "criteria": "부채비율 ≤150% · 차입 D/E ≤80%",
            "fy": [
                (f"{liab_eq_fy[i]:.0f}% / {debt_eq_fy[i]:.0f}%" if (liab_eq_fy[i] is not None and debt_eq_fy[i] is not None) else (_fmt_pct(liab_eq_fy[i], 0) if liab_eq_fy[i] is not None else "확인 불가"))
                for i in range(4)
            ],
            "cagr": f"[{lease_badge}]",
            "ttm": (
                f"부채 {q_liab_eq:.0f}% / D/E {q_debt_eq:.0f}%"
                if (q_liab_eq is not None and q_debt_eq is not None)
                else (_fmt_pct(q_liab_eq, 0) if q_liab_eq is not None else "확인 불가")
            ),
            "status": st_5,
            "has_unknown_sub": bool(cur_le is None and cur_de is None),
            "formula": "부채비율 = 총부채 ÷ 자본총계 | 차입금 D/E = 총차입금(리스포함) ÷ 자본총계",
            "footnote": f"리스부채 점검: {lease_badge} | 총차입금 {_fmt_money(q_debt, fin_ccy)} / 자본총계 {_fmt_money(q_eq, fin_ccy)}",
            "raw_note": "금융리스·운용리스 부채 포함 여부를 자동 식별합니다.",
        },
        {
            "id": "g6",
            "num": "⑥",
            "name": "순부채/EBITDA · 이자보상배율 · 신용등급",
            "criteria": "순부채/EBITDA ≤2.5x · 이자보상배율 ≥5x",
            "fy": [
                f"{('순현금' if nde_fy[i] < 0 else f'{nde_fy[i]:.2f}x') if nde_fy[i] is not None else '-'} / {icov_txt_fy[i]}"
                for i in range(4)
            ],
            "cagr": "신용등급: 확인 불가",
            "ttm": f"{('순현금(' + f'{q_nde:.2f}x)' if q_nde < 0 else f'{q_nde:.2f}x') if q_nde is not None else '확인 불가'} · {q_icov_txt}",
            "status": st_6,
            "has_unknown_sub": True,  # 신용등급(Moody's/S&P/Fitch) 무료 API 미제공 -> 입력 시 False로 전환
            "credit_rating": None,
            "formula": "순부채/EBITDA = (총차입금 - 현금성자산) ÷ EBITDA | 이자보상 = EBIT ÷ 이자비용 (순현금·순이자수익 시 'N/A(충족)', 영업적자 시 '적자(미산정)')",
            "footnote": "Moody's / S&P / Fitch 신용등급은 유료·주석 영역이므로 미입력 시 '확인 불가'로 표기(드로어 또는 JSON 입력 시 즉시 반영)",
            "raw_note": f"차입금 {_fmt_money(q_debt, fin_ccy)} · 현금 {_fmt_money(q_cash, fin_ccy)} · TTM EBITDA {_fmt_money(ttm_ebitda, fin_ccy)}",
        },
        {
            "id": "g7",
            "num": "⑦",
            "name": "유동비율(≥150%) · 당좌비율(≥100%)",
            "criteria": "유동 ≥150% · 당좌 ≥100%",
            "fy": [
                f"{cr_fy[i]:.0f}% / {qr_fy[i]:.0f}%" if (cr_fy[i] is not None and qr_fy[i] is not None) else (_fmt_pct(cr_fy[i], 0) if cr_fy[i] is not None else "확인 불가")
                for i in range(4)
            ],
            "cagr": (f"이연제외 {q_saas_cr:.0f}%" if q_saas_cr is not None else "이연수익 미분리"),
            "ttm": (
                f"유동 {q_cr:.0f}% / 당좌 {q_qr:.0f}%"
                if (q_cr is not None and q_qr is not None)
                else (_fmt_pct(q_cr, 0) if q_cr is not None else "확인 불가")
            ),
            "saas_cr_fy": saas_cr_fy,
            "saas_cr_ttm": q_saas_cr,
            "status": st_7,
            "has_unknown_sub": bool(q_cr is None and cr_fy[3] is None),
            "formula": "유동비율 = 유동자산 ÷ 유동부채 | 당좌비율 = (유동자산 - 재고자산) ÷ 유동부채 | SaaS 보정 = 유동자산 ÷ (유동부채 - 유동이연수익)",
            "footnote": (
                f"구독·선수금(Current Deferred Revenue {_fmt_money(q_def_rev, fin_ccy)}) 차감 유동비율: {q_saas_cr:.1f}%"
                if q_saas_cr is not None
                else "재무상태표 내 유동이연수익 별도 계정이 없거나 해당 없는 업종입니다."
            ),
            "raw_note": f"유동자산 {_fmt_money(q_ca, fin_ccy)} · 유동부채 {_fmt_money(q_cl, fin_ccy)} · 재고 {_fmt_money(q_inv, fin_ccy)}",
        },
        {
            "id": "g8",
            "num": "⑧",
            "name": "OCF vs 당기순이익 (현금전환)",
            "criteria": "OCF > 0 및 OCF/순이익 ≥90%",
            "fy": [
                f"{_fmt_money(ocf_fy[i], fin_ccy)}" + (f" ({ocf_ni_ratio_fy[i]:.0f}%)" if ocf_ni_ratio_fy[i] is not None else "")
                for i in range(4)
            ],
            "cagr": (
                f"운전자본 {_fmt_money(_at(wc_chg_map, slot_dates[3]), fin_ccy)}"
                if _at(wc_chg_map, slot_dates[3]) is not None
                else "-"
            ),
            "ttm": f"OCF {_fmt_money(ttm_ocf, fin_ccy)} / NI {_fmt_money(ttm_ni, fin_ccy)}" + (f" ({q_ocf_ni:.0f}%)" if q_ocf_ni is not None else ""),
            "ocf_num": ttm_ocf,
            "ni_num": ttm_ni,
            "status": st_8,
            "has_unknown_sub": bool(ttm_ocf is None and ocf_fy[3] is None),
            "formula": "현금전환율 = 영업활동현금흐름(OCF) ÷ 당기순이익 × 100",
            "footnote": "당기순이익은 흑자인데 OCF가 지속 음수·저조하면 비현금 평가이익 또는 매출채권·재고 급증 착시 가능성",
            "raw_note": f"최근 운전자본 증감: {_fmt_money(_at(wc_chg_map, slot_dates[3]), fin_ccy)} · 비경상손익: {_fmt_money(_at(unusual_map, slot_dates[3]), fin_ccy)}",
        },
        {
            "id": "g9",
            "num": "⑨",
            "name": "기본 FCF & SBC 차감 FCF",
            "criteria": "기본·SBC차감 FCF 모두 양(+) & 성장",
            "fy": [
                (
                    f"{_fmt_money(fcf_fy[i], fin_ccy)}"
                    + (f" (SBC후 {_fmt_money(fcf_ex_sbc_fy[i], fin_ccy)})" if fcf_ex_sbc_fy[i] is not None else "")
                )
                if fcf_fy[i] is not None
                else "확인 불가"
                for i in range(4)
            ],
            "cagr": fcf_cagr_obj["text"] + (f" | SBC후 {fcf_sbc_cagr_obj['text']}" if has_sbc_data else " | SBC 미분리"),
            "ttm": (
                f"{_fmt_money(ttm_fcf, fin_ccy)}"
                + (f" / SBC후 {_fmt_money(ttm_fcf_ex_sbc, fin_ccy)}" if ttm_fcf_ex_sbc is not None else " (SBC 확인불가)")
            )
            if ttm_fcf is not None
            else "확인 불가",
            "status": st_9,
            "has_unknown_sub": not has_sbc_data or (cur_fcf is None),
            "formula": "기본 FCF = OCF - |CapEx| | 실질(SBC 차감) FCF = 기본 FCF - 주식기반보상(SBC)",
            "footnote": capex_note,
            "raw_note": f"TTM CapEx {_fmt_money(ttm_capex, fin_ccy)} · TTM SBC {_fmt_money(ttm_sbc, fin_ccy) if ttm_sbc is not None else '공시 CF 미분리(확인 불가)'}",
        },
        {
            "id": "g10",
            "num": "⑩",
            "name": "현금흐름 부호 패턴 (영업/투자/재무)",
            "criteria": "우량 표준 (+ / - / -)",
            "fy": cf_pat_fy,
            "cagr": "연속 영업(+) 여부 점검",
            "ttm": ttm_pat,
            "status": st_10,
            "has_unknown_sub": bool(active_pat == "확인 불가"),
            "formula": "(영업CF 부호 / 투자CF 부호 / 재무CF 부호): (+ / - / -) = 본업 현금으로 설비투자 및 차입상환·배당 동시 수행",
            "footnote": "(+ / - / +)는 대규모 증설·차입 확장기, (- / + / -)는 자산매각 연명 경보 구간",
            "raw_note": f"TTM 영업 {_fmt_money(ttm_ocf, fin_ccy)} / 투자 {_fmt_money(ttm_icf, fin_ccy)} / 재무 {_fmt_money(ttm_fin_cf, fin_ccy)}",
        },
    ]

    # ── [4. 금융 · BDC · 리츠 전용 판정표 조립 (날조 0% 원칙)] ────────────────
    pbr_v = _fnum(m.get("pbr") or info.get("priceToBook"))
    div_y_v = _fnum(m.get("div_yield_pct"))
    sh_y_v = _fnum(m.get("shareholder_yield_pct"))
    roa_fy = [
        round((ni_fy[i] / _at(assets_map, slot_dates[i])) * 100.0, 2)
        if (ni_fy[i] is not None and _at(assets_map, slot_dates[i]) and _at(assets_map, slot_dates[i]) > 0)  # type: ignore[operator]
        else None
        for i in range(4)
    ]
    ttm_roa_v = round((ttm_ni / q_assets) * 100.0, 2) if (ttm_ni is not None and q_assets and q_assets > 0) else _fnum(m.get("ttm_roa"))

    def _unk_spec_row(rid: str, num_s: str, nm_s: str, crit: str, fml: str, note: str) -> dict[str, Any]:
        return {
            "id": rid,
            "num": num_s,
            "name": nm_s,
            "criteria": crit,
            "fy": ["확인 불가", "확인 불가", "확인 불가", "확인 불가"],
            "cagr": "확인 불가",
            "ttm": "확인 불가 (주석 입력)",
            "status": "unknown",
            "has_unknown_sub": True,
            "formula": fml,
            "footnote": note,
            "raw_note": "무료 표준 API 미제공 항목 — 상단 [분석 텍스트·JSON 붙여넣기] 또는 행 클릭 드로어에서 입력 시 즉시 판정됩니다.",
        }

    financial_rows: list[dict[str, Any]] = [
        {
            "id": "f1",
            "num": "①",
            "name": "ROE (평균 자기자본 기준)",
            "criteria": "≥10% (국내 금융지주 ≥9%)",
            "fy": [f"{roe_fy[i]:.1f}%{'*' if roe_end_only_flags[i] else ''}" if roe_fy[i] is not None else "확인 불가" for i in range(4)],
            "cagr": "-",
            "ttm": f"{ttm_roe_avg:.1f}%" if ttm_roe_avg is not None else "확인 불가",
            "status": "pass" if (cur_roe is not None and cur_roe >= 9.5) else ("warn" if (cur_roe is not None and cur_roe >= 6.0) else ("fail" if cur_roe is not None else "unknown")),
            "has_unknown_sub": cur_roe is None,
            "formula": "당기순이익 ÷ 평균자기자본",
            "footnote": "자본비율(CET1) 유지 하에서의 ROE 창출력 점검",
            "raw_note": f"최신 자본총계 {_fmt_money(q_eq, fin_ccy)}",
        },
        {
            "id": "f2",
            "num": "②",
            "name": "PBR (주가순자산비율)",
            "criteria": "ROE 대비 저평가 여부 (ROE/COE 비교)",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": f"{pbr_v:.2f}배" if pbr_v is not None else "확인 불가",
            "status": "pass" if (pbr_v is not None and pbr_v <= 1.2 and (cur_roe or 0) >= 8.0) else ("warn" if pbr_v is not None else "unknown"),
            "has_unknown_sub": pbr_v is None,
            "formula": "시가총액 ÷ 자본총계 (또는 주가 ÷ BPS)",
            "footnote": "고ROE(12%+) 미국 대형은행은 PBR 1.5~2.2배도 정당화 가능",
            "raw_note": f"현재 PBR: {pbr_v:.2f}x" if pbr_v is not None else "확인 불가",
        },
        {
            "id": "f3",
            "num": "③",
            "name": "ROA (총자산순이익률)",
            "criteria": "은행 ≥0.7% · 보험/증권 ≥1.0%",
            "fy": [_fmt_pct(v, 2) for v in roa_fy],
            "cagr": "-",
            "ttm": _fmt_pct(ttm_roa_v, 2),
            "status": "pass" if (ttm_roa_v is not None and ttm_roa_v >= 0.7) else ("warn" if (ttm_roa_v is not None and ttm_roa_v >= 0.35) else ("fail" if ttm_roa_v is not None else "unknown")),
            "has_unknown_sub": ttm_roa_v is None,
            "formula": "당기순이익 ÷ 총자산",
            "footnote": "과도한 레버리지 착시 없이 자산 자체가 내는 수익성 측정",
            "raw_note": f"총자산 {_fmt_money(q_assets, fin_ccy)}",
        },
        {
            "id": "f4",
            "num": "④",
            "name": "총주주환원 수익률 (배당+자사주)",
            "criteria": "배당+소각 지속성 및 자본여력 부합",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": f"환원 {_fmt_pct(sh_y_v, 2)} (배당 {_fmt_pct(div_y_v, 2)})" if sh_y_v is not None else "확인 불가",
            "status": "pass" if (sh_y_v is not None and sh_y_v >= 4.0) else ("warn" if (sh_y_v is not None and sh_y_v > 0) else "unknown"),
            "has_unknown_sub": sh_y_v is None,
            "formula": "(현금배당 + 순자사주매입) ÷ 시가총액",
            "footnote": "선언액이 아닌 실제 현금흐름표 유출액 기준",
            "raw_note": "밸류업 공시 총주주환원율(순이익 대비 %)은 드로어에서 보조 메모 가능",
        },
        _unk_spec_row("f5", "⑤", "NIM (순이자마진)", "업종 평균 이상 · 금리 인하기 방어", "순이자이익 ÷ 이자수익자산 평잔", "IR 팩트북·사업보고서 주석 전용 지표"),
        _unk_spec_row("f6", "⑥", "CET1 (보통주자본비율) / K-ICS", "은행 CET1 ≥13.0% · 보험 K-ICS ≥180%", "보통주자본 ÷ 위험가중자산(RWA)", "배당·자사주 소각 가능 여력을 결정하는 최우선 규제자본 지표"),
        _unk_spec_row("f7", "⑦", "고정이하여신(NPL) 비율 · 연체율", "NPL ≤0.7% 및 급증 없을 것", "고정이하여신 ÷ 총여신", "부동산 PF·취약차주 부실 조기 경보 지표"),
        _unk_spec_row("f8", "⑧", "대손충당금 적립비율 (NPL Coverage)", "≥130~150% (충분한 손실흡수력)", "대손충당금 잔액 ÷ 고정이하여신", "충당금 적립률 하락으로 순이익을 방어하는 회계 착시 점검"),
    ]

    bdc_de_ratio = (q_debt / q_eq) if (q_debt is not None and q_eq and q_eq > 0) else None
    bdc_rows: list[dict[str, Any]] = [
        {
            "id": "b1",
            "num": "①",
            "name": "현금 배당수익률 (정기+특별 참고)",
            "criteria": "안정적 지급 및 NAV 잠식 없을 것",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": _fmt_pct(div_y_v, 2),
            "status": "pass" if (div_y_v is not None and 5.0 <= div_y_v <= 12.5) else ("warn" if div_y_v is not None else "unknown"),
            "has_unknown_sub": div_y_v is None,
            "formula": "최근 12개월 정기 현금배당 ÷ 현재 주가",
            "footnote": "13%+ 초고배당은 NAV 훼손·배당 컷 전조일 수 있으므로 NII 커버리지 필수 대조",
            "raw_note": "1회성 특별배당 분리 기준",
        },
        {
            "id": "b2",
            "num": "②",
            "name": "규제 레버리지 D/E (차입금÷순자산)",
            "criteria": "목표 ≤1.25x (법정 한도 2.0x 이내)",
            "fy": [f"{(debt_eq_fy[i] / 100.0):.2f}x" if debt_eq_fy[i] is not None else "확인 불가" for i in range(4)],
            "cagr": "-",
            "ttm": f"{bdc_de_ratio:.2f}x" if bdc_de_ratio is not None else "확인 불가",
            "status": "pass" if (bdc_de_ratio is not None and bdc_de_ratio <= 1.25) else ("warn" if (bdc_de_ratio is not None and bdc_de_ratio <= 1.55) else ("fail" if bdc_de_ratio is not None else "unknown")),
            "has_unknown_sub": bdc_de_ratio is None,
            "formula": "총차입금 ÷ 순자산(NAV/자본총계)",
            "footnote": "1940년 투자회사법 규제 한도(2.0x) 대비 여유 버퍼 확인",
            "raw_note": f"차입금 {_fmt_money(q_debt, fin_ccy)} / 순자산 {_fmt_money(q_eq, fin_ccy)}",
        },
        {
            "id": "b3",
            "num": "③",
            "name": "P / NAV (주가 대 주당순자산 배수)",
            "criteria": "우량 내부운용 프리미엄 또는 적정 할인",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": f"{pbr_v:.2f}x" if pbr_v is not None else "확인 불가",
            "status": "pass" if (pbr_v is not None and 0.85 <= pbr_v <= 1.75) else ("warn" if pbr_v is not None else "unknown"),
            "has_unknown_sub": pbr_v is None,
            "formula": "현재 주가 ÷ 주당 NAV (PBR 공시치 근사)",
            "footnote": "P/NAV < 0.80x 급락은 부실대출(Non-Accrual) 확대 신호일 수 있음",
            "raw_note": "정확한 분기말 주당 NAV 추이는 10-Q/10-K 주석 입력 가능",
        },
        {
            "id": "b4",
            "num": "④",
            "name": "이자보상배율",
            "criteria": "≥2.0x",
            "fy": icov_txt_fy,
            "cagr": "-",
            "ttm": q_icov_txt,
            "status": "pass" if (q_icov_num is not None and q_icov_num >= 2.2) else ("warn" if (q_icov_num is not None and q_icov_num >= 1.5) else ("fail" if q_icov_txt == "적자(미산정)" else "unknown")),
            "has_unknown_sub": q_icov_txt == "확인 불가",
            "formula": "영업이익(운용수익) ÷ 이자비용",
            "footnote": "변동금리 대출 포트폴리오 금리 민감도 병행 점검",
            "raw_note": "",
        },
        _unk_spec_row("b5", "⑤", "주당 NII / DNII 추이", "분기별 안정·성장", "순투자이익(Net Investment Income) ÷ 희석주식수", "10-Q/10-K BDC 전용 손익 항목"),
        _unk_spec_row("b6", "⑥", "정기배당 커버리지 (NII ÷ 정기배당)", "≥105~110%", "주당 NII ÷ 주당 정기배당금 × 100", "100% 미만 지속 시 배당 컷 위험"),
        _unk_spec_row("b7", "⑦", "Non-Accrual 비중 (공정가치·원가 기준)", "공정가치 기준 ≤1.5%, 원가 기준 ≤3.0%", "이자미수취 부실대출 ÷ 전체 포트폴리오", "BDC 원금 손실의 핵심 선행지표"),
        _unk_spec_row("b8", "⑧", "PIK(현물지급이자) 수익 비중", "총투자수익 대비 ≤8%", "PIK 이자수익 ÷ 총투자수익 × 100", "현금 대신 원금에 얹어 받는 이자 — 급증 시 차주 현금고갈 착시 경고!"),
    ]

    ltv_proxy = round((q_debt / q_assets) * 100.0, 1) if (q_debt is not None and q_assets and q_assets > 0) else None
    reit_rows: list[dict[str, Any]] = [
        {
            "id": "r1",
            "num": "①",
            "name": "배당수익률 (연 환산)",
            "criteria": "안정적 임대현금 기반 배당",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": _fmt_pct(div_y_v, 2),
            "status": "pass" if (div_y_v is not None and 3.0 <= div_y_v <= 9.0) else ("warn" if div_y_v is not None else "unknown"),
            "has_unknown_sub": div_y_v is None,
            "formula": "연간 주당 배당금 ÷ 현재 주가",
            "footnote": "AFFO 커버리지가 뒷받침되는 배당인지 반드시 병행 확인",
            "raw_note": "",
        },
        {
            "id": "r2",
            "num": "②",
            "name": "순부채 / EBITDA",
            "criteria": "우량 리츠 ≤6.0x (경계 >7.5x)",
            "fy": [f"{v:.2f}x" if v is not None else "확인 불가" for v in nde_fy],
            "cagr": "-",
            "ttm": f"{q_nde:.2f}x" if q_nde is not None else "확인 불가",
            "status": "pass" if (q_nde is not None and q_nde <= 6.0) else ("warn" if (q_nde is not None and q_nde <= 7.5) else ("fail" if q_nde is not None else "unknown")),
            "has_unknown_sub": q_nde is None,
            "formula": "(총차입금 - 현금) ÷ EBITDA",
            "footnote": "리츠는 실물 부동산 담보 특성상 일반 기업(≤2.5x)보다 5.0~6.0x가 표준 구간",
            "raw_note": "",
        },
        {
            "id": "r3",
            "num": "③",
            "name": "이자보상배율 (고정금리 방어력)",
            "criteria": "≥2.5x",
            "fy": icov_txt_fy,
            "cagr": "-",
            "ttm": q_icov_txt,
            "status": "pass" if (q_icov_num is not None and q_icov_num >= 2.5) else ("warn" if (q_icov_num is not None and q_icov_num >= 1.7) else ("fail" if q_icov_txt == "적자(미산정)" else "unknown")),
            "has_unknown_sub": q_icov_txt == "확인 불가",
            "formula": "EBIT(또는 EBITDA 보조) ÷ 이자비용",
            "footnote": "차환(리파이낸싱) 시점 금리 상승 영향 점검",
            "raw_note": "",
        },
        {
            "id": "r4",
            "num": "④",
            "name": "장부가 차입비중 (총차입금÷총자산, 시가 LTV 보조)",
            "criteria": "≤45% (경계 >55%)",
            "fy": ["-", "-", "-", "-"],
            "cagr": "-",
            "ttm": f"장부 {ltv_proxy:.1f}% (감정가 LTV 주석확인)" if ltv_proxy is not None else "확인 불가",
            "status": "pass" if (ltv_proxy is not None and ltv_proxy <= 45.0) else ("warn" if (ltv_proxy is not None and ltv_proxy <= 55.0) else ("fail" if ltv_proxy is not None else "unknown")),
            "has_unknown_sub": True,  # 시가 감정가 기준 LTV는 주석 확인 필요
            "formula": "공시 총차입금 ÷ 장부 총자산 (실제 부동산 감정가 기준 LTV는 IR 자료 입력 지원)",
            "footnote": "장부상 감가상각 누적 시 실제 시가 LTV보다 높게 보일 수 있음",
            "raw_note": "",
        },
        _unk_spec_row("r5", "⑤", "P / FFO · P / AFFO", "섹터 리츠 중위값 대비 적정", "현재 주가 ÷ 주당 FFO(또는 AFFO)", "Supplemental IR 리포트 주석 입력 지원"),
        _unk_spec_row("r6", "⑥", "주당 FFO / AFFO 성장 추이", "3년 양(+)의 성장", "(순이익 + 부동산 감가상각 - 자산매각차익 - 유지CapEx) ÷ 주식수", "GAAP 순이익 대신 리츠의 실질 현금창출력을 보여주는 핵심 지표"),
        _unk_spec_row("r7", "⑦", "배당성향 (AFFO 기준)", "≤80~85% (안전 버퍼 확보)", "주당 배당금 ÷ 주당 AFFO × 100", "GAAP 배당성향 100%+ 착시를 제거한 실제 배당 안전성 지표"),
        _unk_spec_row("r8", "⑧", "가중평균 차입만기(WADM) · 임대만기(WALE) · Cap Rate", "WADM ≥5년 · 점유율 ≥95%", "차입/임대 잔여만기 가중평균 및 Implied Cap Rate", "단기 만기 집중 차환 리스크 점검"),
    ]

    # ── 탭 3 오버레이 (⑪ 밸류에이션, ⑫ 환원율·영업권·부외약정, ⑬ 가이던스·피크아웃) ──
    f_pe = _fnum(m.get("f_pe") or info.get("forwardPE"))
    t_pe = _fnum(m.get("pe") or info.get("trailingPE"))
    ev_eb = _fnum(m.get("ev_ebitda") or info.get("enterpriseToEbitda"))
    fcf_y = _fnum(m.get("fcf_yield"))

    div_paid_latest = abs(_at(div_paid_map, slot_dates[3])) if _at(div_paid_map, slot_dates[3]) is not None else 0.0
    bb_paid_latest = abs(_at(bb_paid_map, slot_dates[3])) if _at(bb_paid_map, slot_dates[3]) is not None else 0.0
    has_cf_return = (_at(div_paid_map, slot_dates[3]) is not None) or (_at(bb_paid_map, slot_dates[3]) is not None)
    tot_cash_ret = (div_paid_latest + bb_paid_latest) if has_cf_return else None
    fcf_base_ret = ttm_fcf if ttm_fcf is not None else fcf_fy[3]
    ret_of_fcf_pct: float | None = None
    if tot_cash_ret is not None and fcf_base_ret is not None and fcf_base_ret > 0:
        ret_of_fcf_pct = round((tot_cash_ret / fcf_base_ret) * 100.0, 1)

    gw_eq_pct = round((q_gw / q_eq) * 100.0, 1) if (q_gw is not None and q_eq and q_eq > 0) else None
    lease_eq_pct = round((q_lease / q_eq) * 100.0, 1) if (q_lease is not None and q_eq and q_eq > 0) else None

    # Red Flag ③ 자동 점검: FCF 100% 초과 차입 주주환원 지속
    rf3_auto = False
    rf3_detail = "정상 (FCF 범위 내 주주환원 또는 순현금)"
    if tot_cash_ret is not None and tot_cash_ret > 0:
        prev_div = abs(_at(div_paid_map, slot_dates[2]) or 0.0)
        prev_bb = abs(_at(bb_paid_map, slot_dates[2]) or 0.0)
        prev_ret = prev_div + prev_bb
        prev_fcf = fcf_fy[2]
        cur_exceed = (fcf_base_ret is not None and (fcf_base_ret <= 0 or tot_cash_ret > fcf_base_ret * 1.05))
        prv_exceed = (prev_fcf is not None and prev_ret > 0 and (prev_fcf <= 0 or prev_ret > prev_fcf * 1.05))
        debt_up = (
            _at(debt_map, slot_dates[3]) is not None
            and _at(debt_map, slot_dates[2]) is not None
            and float(_at(debt_map, slot_dates[3])) > float(_at(debt_map, slot_dates[2])) * 1.03  # type: ignore[arg-type]
        )
        if cur_exceed and prv_exceed and (debt_up or not q_net_cash):
            rf3_auto = True
            rf3_detail = f"최근 2기 연속 실제 현금환원({_fmt_money(tot_cash_ret, fin_ccy)})이 FCF({_fmt_money(fcf_base_ret, fin_ccy)})의 100%를 초과하며 차입 부담 동반"

    # ⑬ 가이던스 & 피크아웃 리스크 카드 (최대 3개, 실제 데이터 기반)
    risk_cards: list[dict[str, str]] = []
    if forecast and forecast.get("ok"):
        r_tr = forecast.get("rev_trend") or {}
        o_tr = forecast.get("op_trend") or {}
        if r_tr.get("cagr") is not None or o_tr.get("cagr") is not None:
            rc = r_tr.get("cagr")
            oc = o_tr.get("cagr")
            lvl = "주의" if ((rc is not None and rc < 3.0) or (oc is not None and oc < 0)) else "양호"
            risk_cards.append({
                "title": "향후 2~3년 컨센서스 성장 궤적",
                "level": lvl,
                "body": f"추정 매출 CAGR {f'{rc:+.1f}%' if rc is not None else '미제공'} · 영업이익 CAGR {f'{oc:+.1f}%' if oc is not None else '미제공'} ({forecast.get('source_note', '공시/컨센서스')})",
            })
    if "cyclical" in auto_tags:
        avg_opm_v = _fnum(m.get("avg_opm"))
        if cur_opm is not None and avg_opm_v is not None:
            gap_cyc = cur_opm - avg_opm_v
            risk_cards.append({
                "title": "사이클 피크아웃 (호황 마진 착시 점검)",
                "level": "주의" if gap_cyc >= 6.0 else "참고",
                "body": f"현재 영업이익률 {cur_opm:.1f}% vs 다년 평균 {avg_opm_v:.1f}% (격차 {gap_cyc:+.1f}%p) — 경기민감 업종은 호황 정점 낮은 PER 착시 경계",
            })
    if ret_of_fcf_pct is not None and ret_of_fcf_pct > 90.0:
        risk_cards.append({
            "title": "주주환원 현금유출 부담",
            "level": "위험" if ret_of_fcf_pct > 110.0 else "주의",
            "body": f"실제 현금배당+자사주매입이 FCF의 {ret_of_fcf_pct:.0f}% 수준으로, 업황 둔화 시 차입 증가 또는 환원 축소 가능성 점검",
        })
    if len(risk_cards) < 3 and gw_eq_pct is not None and gw_eq_pct >= 35.0:
        risk_cards.append({
            "title": "M&A 영업권·무형자산 손상차손 리스크",
            "level": "주의" if gw_eq_pct < 60.0 else "위험",
            "body": f"영업권·무형자산이 자본총계의 {gw_eq_pct:.1f}%를 차지해 피인수 사업 실적 부진 시 대규모 일회성 감액 위험 존재",
        })
    if not risk_cards:
        risk_cards.append({
            "title": "경영진 가이던스 · 피크아웃 메모",
            "level": "참고",
            "body": "어닝콜 가이던스·수주잔고·단가 피크아웃 리스크는 상단 [분석 텍스트·JSON 붙여넣기]로 추가하면 이곳에 표시됩니다.",
        })
    risk_cards = risk_cards[:3]

    # ── 탭 4: 왜곡·착시 아코디언 & 향후 2~4개 분기 추적 KPI 3개 ──────────────
    unusual_latest = _at(unusual_map, slot_dates[3])
    distortions: list[dict[str, str]] = [
        {
            "title": "① 비영업 평가손익 · 회계이익 vs 영업현금(OCF) 괴리 점검",
            "status": "주의" if (q_ocf_ni is not None and q_ocf_ni < 80.0) or (unusual_latest and abs(unusual_latest) > abs(ttm_op or 1) * 0.2) else "정상",
            "body": (
                f"TTM 영업이익 {_fmt_money(ttm_op, fin_ccy)} · 당기순이익 {_fmt_money(ttm_ni, fin_ccy)} · OCF {_fmt_money(ttm_ocf, fin_ccy)}"
                + (f" (OCF/순이익 {q_ocf_ni:.0f}%)" if q_ocf_ni is not None else "")
                + (f" · 최근 비경상손익 {_fmt_money(unusual_latest, fin_ccy)}" if unusual_latest is not None else "")
                + ". 순이익이 영업이익보다 비정상적으로 크거나 OCF가 뒤따르지 않으면 지분법·투자증권 평가이익 착시를 의심해야 합니다."
            ),
        },
        {
            "title": "② SBC(주식보상비용)와 희석주식수 이중 감점 방지 원칙",
            "status": "적용됨",
            "body": (
                f"3년 주식수 변화({sh_cagr_obj['text']})와 SBC 차감 FCF({'공시 반영: ' + _fmt_money(ttm_fcf_ex_sbc, fin_ccy) if ttm_fcf_ex_sbc is not None else 'CF 내 SBC 미분리'})를 함께 볼 때, "
                "④번(희석주식수 증가)과 ⑨번(SBC 차감 FCF)에서 동일한 주식보상 효과를 두 번 중복 페널티 주지 않도록 자사주 소각 상쇄 여부(순희석률)로 교차 해석합니다."
            ),
        },
        {
            "title": "③ 락업 지분증권 · 장기투자자산 제외 가용 순현금 점검",
            "status": "점검" if (q_lt_inv is not None and q_cash is not None and q_lt_inv > q_cash * 0.5) else "정상",
            "body": (
                f"단기 가용 현금성자산 {_fmt_money(q_cash, fin_ccy)} vs 장기 지분·투자자산 {_fmt_money(q_lt_inv, fin_ccy) if q_lt_inv is not None else '미분리'}. "
                "보호예수(Lock-up) 지분증권이나 관계기업 지분은 위기 시 즉시 현금화가 불가능하므로 순현금 계산에서 제외했습니다."
            ),
        },
        {
            "title": "④ 자본 축소(자사주 매입·누적결손)에 따른 ROE 착시 여부",
            "status": "주의" if eq_shrink_illusion else "정상",
            "body": (
                "최근 3년간 자본총계가 15% 이상 축소되어 분모 감소로 ROE가 부풀려졌을 가능성이 있습니다. 반드시 ROIC와 총자산수익률(ROA)을 함께 확인하세요."
                if eq_shrink_illusion
                else "자본총계 급감에 따른 인위적 ROE 부풀림 징후가 감지되지 않았습니다."
            ),
        },
    ]

    tracking_kpis: list[dict[str, str]] = [
        {
            "name": "영업현금전환율 (TTM OCF / 순이익)" if auto_mode == "general" else "자본적정성 · 배당 커버리지",
            "target": "≥ 90% 유지" if auto_mode == "general" else ("CET1 ≥ 13.0%" if auto_mode == "financial" else ("NII 커버리지 ≥ 105%" if auto_mode == "bdc" else "AFFO 성향 ≤ 85%")),
            "current": f"{q_ocf_ni:.1f}%" if (auto_mode == "general" and q_ocf_ni is not None) else ("주석 확인 필요" if auto_mode != "general" else "확인 불가"),
            "status": ("양호" if q_ocf_ni >= 90 else ("주의" if q_ocf_ni >= 65 else "위험")) if (auto_mode == "general" and q_ocf_ni is not None) else "주의",
        },
        {
            "name": "영업이익률 (마진 방어력)" if auto_mode == "general" else "ROE / 자산건전성 추이",
            "target": f"≥ {max(round((cur_opm or 10.0) * 0.9, 1), 8.0):.1f}%" if auto_mode == "general" else "ROE ≥ 9.5%",
            "current": _fmt_pct(cur_opm) if auto_mode == "general" else _fmt_pct(cur_roe),
            "status": ("양호" if (cur_opm or 0) >= 12 else ("주의" if (cur_opm or 0) > 0 else "위험")) if auto_mode == "general" else ("양호" if (cur_roe or 0) >= 9.5 else "주의"),
        },
        {
            "name": "순부채 / EBITDA 레버리지",
            "target": "≤ 2.50x" if auto_mode != "reit" else "≤ 6.00x",
            "current": ("순현금" if q_nde < 0 else f"{q_nde:.2f}x") if q_nde is not None else "확인 불가",
            "status": (
                ("양호" if q_nde <= (6.0 if auto_mode == "reit" else 2.5) else ("주의" if q_nde <= (7.5 if auto_mode == "reit" else 3.5) else "위험"))
                if q_nde is not None
                else "주의"
            ),
        },
    ]

    # 3줄 핵심 시사점 자동 생성
    active_rows = (
        financial_rows if auto_mode == "financial"
        else (bdc_rows if auto_mode == "bdc" else (reit_rows if auto_mode == "reit" else general_rows))
    )
    pass_n = sum(1 for r in active_rows if r["status"] == "pass")
    warn_n = sum(1 for r in active_rows if r["status"] == "warn")
    fail_n = sum(1 for r in active_rows if r["status"] == "fail")
    unk_n = sum(1 for r in active_rows if r["status"] == "unknown" or r.get("has_unknown_sub"))

    insights = [
        f"[수익·성장] {display_name}({ticker})의 최근 매출 3년 추이는 '{rev_cagr_obj['text']}', TTM 영업이익률은 {_fmt_pct(cur_opm)} · ROE(평균자본)는 {_fmt_pct(cur_roe)} 수준입니다.",
        f"[재무·현금흐름] 순부채/EBITDA는 {('순현금(' + f'{q_nde:.2f}x)' if q_nde < 0 else f'{q_nde:.2f}x') if q_nde is not None else '확인 불가'}, 이자보상은 '{q_icov_txt}', 현금흐름 패턴은 '{active_pat}'입니다.",
        f"[판정·데이터 신뢰도] 핵심 {len(active_rows)}개 항목 중 충족 {pass_n} · 조건부 {warn_n} · 미충족 {fail_n}개이며, 주석 전용 미연동 항목({unk_n}개)은 상단 [분석 텍스트·JSON 붙여넣기]로 즉시 보완 가능합니다.",
    ]

    as_of_str = str((bundle or {}).get("fetched_at") or datetime.now().strftime("%Y-%m-%d"))[:10]

    return {
        "schema_version": "v2.2",
        "ticker": (ticker or "").upper(),
        "name": display_name or ticker,
        "as_of_date": as_of_str,
        "currency": fin_ccy,
        "trade_currency": trade_ccy,
        "unit_label": unit_label,
        "fiscal_month": fiscal_month,
        "fiscal_month_label": f"{fiscal_month}월 결산",
        "sector": sector,
        "industry": industry,
        "auto_mode": auto_mode,
        "active_mode": auto_mode,
        "mode_banner": mode_banner,
        "tags": auto_tags,
        "fy_headers": slot_labels,
        "ttm_header": f"TTM / {q_bs_date[:7] if q_bs_date else '최근분기'}",
        "red_flags": {
            "rf1_credit_reg": False,
            "rf1_note": "특이사항 미입력 (신용등급 하향·내부통제·규제 조사 발생 시 체크/입력)",
            "rf2_off_bs": False,
            "rf2_pct_of_equity": None,
            "rf2_note": "부외 구매약정·지급보증 총액 주석 미입력 (확인 불가)",
            "rf3_debt_payout": rf3_auto,
            "rf3_note": rf3_detail,
        },
        "insights": insights,
        "charts": {
            "labels": [lbl.split(" ")[0] for lbl in slot_labels] + ["TTM"],
            "revenue": rev_fy + [ttm_rev],
            "opm_gaap": opm_fy + [ttm_opm],
            "opm_nongaap": [None, None, None, None, None],
            "fcf_basic": fcf_fy + [ttm_fcf],
            "fcf_ex_sbc": fcf_ex_sbc_fy + [ttm_fcf_ex_sbc],
            "net_debt_ebitda": nde_fy + [q_nde],
            "interest_coverage": icov_num_fy + [
                q_icov_num if (q_icov_num is not None and q_icov_num < 900.0) else (
                    round(ttm_ebit / abs(ttm_int_exp), 2) if (ttm_ebit and ttm_ebit > 0 and ttm_int_exp and abs(ttm_int_exp) > 0) else None
                )
            ],
            "interest_coverage_txt": q_icov_txt,
        },
        "segments": [],
        "scorecards": {
            "general": general_rows,
            "financial": financial_rows,
            "bdc": bdc_rows,
            "reit": reit_rows,
        },
        "valuation": {
            "basis": "GAAP 공시 기준",
            "forward_pe": round(f_pe, 2) if f_pe is not None else None,
            "trailing_pe": round(t_pe, 2) if t_pe is not None else None,
            "ev_ebitda": round(ev_eb, 2) if ev_eb is not None else None,
            "fcf_yield": round(fcf_y, 2) if fcf_y is not None else None,
            "div_yield": round(div_y_v, 2) if div_y_v is not None else None,
            "pbr": round(pbr_v, 2) if pbr_v is not None else None,
            "peer_median": {
                "forward_pe": None,
                "ev_ebitda": None,
                "fcf_yield": None,
                "div_yield": None,
            },
        },
        "overlay12": {
            "cash_div_fmt": _fmt_money(div_paid_latest, fin_ccy) if has_cf_return else "확인 불가",
            "buyback_fmt": _fmt_money(bb_paid_latest, fin_ccy) if has_cf_return else "확인 불가",
            "total_return_fmt": _fmt_money(tot_cash_ret, fin_ccy) if tot_cash_ret is not None else "확인 불가",
            "fcf_fmt": _fmt_money(fcf_base_ret, fin_ccy),
            "return_of_fcf_pct": ret_of_fcf_pct,
            "sh_yield_mcap_pct": round(sh_y_v, 2) if sh_y_v is not None else None,
            "goodwill_fmt": _fmt_money(q_gw, fin_ccy) if q_gw is not None else "확인 불가",
            "equity_fmt": _fmt_money(q_eq, fin_ccy) if q_eq is not None else "확인 불가",
            "goodwill_to_eq_pct": gw_eq_pct,
            "lease_fmt": _fmt_money(q_lease, fin_ccy) if q_lease is not None else "미감지",
            "lease_to_eq_pct": lease_eq_pct,
            "off_bs_commit_fmt": "확인 불가 (주석 미연동)",
            "off_bs_to_eq_pct": None,
        },
        "guidance_risks": risk_cards,
        "distortions": distortions,
        "tracking_kpis": tracking_kpis,
    }


def render_v22_terminal_html(companies: list[dict[str, Any]], start_in_compare: bool = False) -> str:
    """
    단일 탭 삽입용 미니멀 기관 리서치 터미널 HTML/CSS/JS 문서 (토스증권·Linear 스타일 클린 레이아웃).
    """
    safe_json = json.dumps(companies, ensure_ascii=False).replace("</", "<\\/")
    init_tab = "tab5" if (start_in_compare and len(companies) >= 2) else "tab1"

    return f"""<!DOCTYPE html>
<html lang="ko" data-theme="light">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>v2.2 기업 리서치</title>
<style>
:root {{
  --bg: #ffffff;
  --surface: #ffffff;
  --surface-soft: #f7f8fa;
  --ink: #191f28;
  --ink-2: #333d4b;
  --muted: #6b7684;
  --line: #eef0f3;
  --line-strong: #dfe3e8;
  --primary: #3182f6;
  --primary-soft: rgba(49, 130, 246, 0.10);

  --pass-fg: #037a52;
  --pass-bg: #eafaf3;
  --warn-fg: #9a5b00;
  --warn-bg: #fff6e5;
  --fail-fg: #c92a2a;
  --fail-bg: #fff0f1;
  --unk-fg: #4e5968;
  --unk-bg: #f2f4f6;

  --crimson-fg: #9f1239;
  --crimson-bg: #fff1f2;
  --crimson-bd: #f04452;
}}

html[data-theme="dark"] {{
  --bg: #101217;
  --surface: #171a21;
  --surface-soft: #1f232d;
  --ink: #f2f4f6;
  --ink-2: #d1d6db;
  --muted: #8b95a1;
  --line: #252a35;
  --line-strong: #333a48;
  --primary: #4593fc;
  --primary-soft: rgba(69, 147, 252, 0.16);

  --pass-fg: #51cf96;
  --pass-bg: rgba(16, 185, 129, 0.15);
  --warn-fg: #fcc419;
  --warn-bg: rgba(245, 158, 11, 0.16);
  --fail-fg: #ff8787;
  --fail-bg: rgba(240, 68, 82, 0.16);
  --unk-fg: #b0b8c1;
  --unk-bg: rgba(148, 163, 184, 0.14);

  --crimson-fg: #fecdd3;
  --crimson-bg: rgba(240, 68, 82, 0.18);
  --crimson-bd: #ff6b6b;
}}

* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
  font-size: 13.5px;
  line-height: 1.5;
  word-break: keep-all;
  min-height: 680px;
  -webkit-font-smoothing: antialiased;
}}

.num {{
  font-variant-numeric: tabular-nums;
  text-align: right;
  font-feature-settings: "tnum" 1;
}}

.wrap {{
  max-width: 1240px;
  margin: 0 auto;
  padding: 6px 4px 28px;
}}

/* 심플 상단 헤더 1줄 */
.top-header {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0 12px;
}}
.co-pills {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}}
.co-pill {{
  background: var(--surface-soft);
  color: var(--ink-2);
  border: 1px solid transparent;
  border-radius: 999px;
  padding: 6px 13px;
  font-size: 13.5px;
  font-weight: 700;
  cursor: pointer;
}}
.co-pill.active {{
  background: var(--primary-soft);
  color: var(--primary);
  border-color: rgba(49, 130, 246, 0.25);
}}

.actions {{
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}}
.btn {{
  background: var(--surface-soft);
  color: var(--ink-2);
  border: 1px solid transparent;
  border-radius: 9px;
  padding: 7px 12px;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease;
}}
.btn:hover {{ background: var(--line); color: var(--ink); }}
.btn.primary {{ background: var(--primary); color: #ffffff; }}
.btn.primary:hover {{ opacity: 0.92; }}
.btn.active {{ background: var(--primary-soft); color: var(--primary); }}

/* 접이식 옵션 바 */
.tools-drawer {{
  background: var(--surface-soft);
  border-radius: 14px;
  padding: 14px 16px;
  margin-bottom: 14px;
  display: none;
  flex-direction: column;
  gap: 10px;
}}
.tools-drawer.open {{ display: flex; }}
.tools-row {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}}
.tools-lbl {{
  font-size: 12px;
  font-weight: 700;
  color: var(--muted);
  min-width: 72px;
}}

.chip {{
  background: var(--surface);
  color: var(--ink-2);
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  padding: 4px 11px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}}
.chip.on {{
  border-color: var(--primary);
  background: var(--primary-soft);
  color: var(--primary);
}}

/* 상태 알약 (깔끔한 무이모지/저채도) */
.pill {{
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}}
.p-pass {{ color: var(--pass-fg); background: var(--pass-bg); }}
.p-warn {{ color: var(--warn-fg); background: var(--warn-bg); }}
.p-fail {{ color: var(--fail-fg); background: var(--fail-bg); }}
.p-unk  {{ color: var(--unk-fg);  background: var(--unk-bg); }}
.p-red  {{ color: var(--crimson-fg); background: var(--crimson-bg); }}

/* 배너 */
.notice-bar {{
  background: var(--warn-bg);
  color: var(--warn-fg);
  border-radius: 12px;
  padding: 11px 15px;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 14px;
}}
.redflag-bar {{
  background: var(--crimson-bg);
  color: var(--crimson-fg);
  border-left: 4px solid var(--crimson-bd);
  border-radius: 12px;
  padding: 13px 16px;
  margin-bottom: 14px;
}}

/* 토스 스타일 밑줄 탭 */
.nav-tabs {{
  display: flex;
  gap: 20px;
  overflow-x: auto;
  border-bottom: 1px solid var(--line);
  margin-bottom: 18px;
  scrollbar-width: none;
}}
.nav-tabs::-webkit-scrollbar {{ display: none; }}
.nav-tab {{
  background: transparent;
  color: var(--muted);
  border: none;
  border-bottom: 2.5px solid transparent;
  padding: 10px 2px;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}}
.nav-tab.active {{
  color: var(--ink);
  border-bottom-color: var(--ink);
}}

/* 카드 & 그리드 (테두리 최소화, 여백 중심) */
.card {{
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 18px 20px;
}}
.card-soft {{
  background: var(--surface-soft);
  border: none;
  border-radius: 16px;
  padding: 18px 20px;
}}
.sec-title {{
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
  margin: 0 0 12px 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}}

.grid-2 {{ display: grid; grid-template-columns: 1fr 1.55fr; gap: 14px; margin-bottom: 14px; }}
.grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 14px; }}
.grid-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 14px; }}
.grid-5 {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 14px; }}
@media (max-width: 1020px) {{
  .grid-5 {{ grid-template-columns: repeat(3, 1fr); }}
}}
@media (max-width: 860px) {{
  .grid-2, .grid-3, .grid-4 {{ grid-template-columns: 1fr; }}
  .grid-5 {{ grid-template-columns: repeat(2, 1fr); }}
}}
@media (max-width: 640px) {{
  body {{ font-size: 12.5px; }}
  .wrap {{ padding: 4px 2px 24px; }}
  .card, .card-soft {{ padding: 12px 12px; border-radius: 13px; }}
  .sec-title {{ font-size: 13.5px; }}
  .btn {{ padding: 7px 10px; font-size: 12px; }}
  .co-pill {{ padding: 5px 10px; font-size: 12px; }}
  .nav-tabs {{ gap: 12px; }}
  .nav-tab {{ font-size: 12.5px; padding: 8px 2px; }}
  table.sc {{ min-width: 700px; font-size: 11.8px; }}
  table.sc th, table.sc td {{ padding: 9px 9px; }}
  table.sc th:first-child, table.sc td:first-child {{ min-width: 128px; max-width: 148px; }}
}}

/* 9열 판정표 (넓은 행 간격, 세로선 제거) */
.table-wrap {{
  width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}}
table.sc {{
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  min-width: 860px;
  font-size: 13.2px;
}}
table.sc th, table.sc td {{
  padding: 13px 14px;
  border-bottom: 1px solid var(--line);
  vertical-align: middle;
}}
table.sc tbody tr:last-child td {{ border-bottom: none; }}
table.sc th {{
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  text-align: right;
  white-space: nowrap;
}}
table.sc th:first-child,
table.sc td:first-child {{
  position: sticky;
  left: 0;
  z-index: 2;
  background: var(--surface);
  text-align: left;
  min-width: 200px;
  max-width: 235px;
  border-right: 1px solid var(--line);
}}
table.sc th:first-child {{ background: var(--surface-soft); z-index: 3; }}
table.sc th:nth-child(2),
table.sc td:nth-child(2) {{
  text-align: left;
  color: var(--muted);
  font-size: 12px;
  min-width: 130px;
}}
table.sc th:last-child,
table.sc td:last-child {{ text-align: center; white-space: nowrap; }}
table.sc tbody tr {{ cursor: pointer; transition: background 0.1s ease; }}
table.sc tbody tr:hover td {{ background: var(--surface-soft); }}
.aux-row td {{ background: var(--primary-soft) !important; font-size: 12.2px; }}

/* 바 */
.bar-track {{
  width: 100%;
  height: 8px;
  background: var(--surface-soft);
  border-radius: 999px;
  overflow: hidden;
}}
.bar-fill {{ height: 100%; border-radius: 999px; }}

/* 아코디언 */
details.acc {{
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 14px 18px;
  margin-bottom: 10px;
}}
details.acc summary {{
  font-weight: 700;
  font-size: 14px;
  cursor: pointer;
  list-style: none;
  display: flex;
  justify-content: space-between;
  align-items: center;
}}
details.acc summary::-webkit-details-marker {{ display: none; }}
details.acc .acc-body {{
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  color: var(--ink-2);
  font-size: 13.3px;
  line-height: 1.6;
}}

/* 모달 & 드로어 */
.backdrop {{
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.42);
  z-index: 50;
  display: none;
  align-items: center;
  justify-content: center;
  padding: 16px;
}}
.backdrop.open {{ display: flex; }}
.modal-box {{
  background: var(--surface);
  color: var(--ink);
  border-radius: 18px;
  width: min(720px, 96vw);
  max-height: 86vh;
  overflow-y: auto;
  padding: 22px;
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.18);
}}
.drawer-box {{
  position: fixed;
  top: 0;
  right: 0;
  width: min(440px, 94vw);
  height: 100vh;
  background: var(--surface);
  color: var(--ink);
  border-left: 1px solid var(--line-strong);
  z-index: 60;
  padding: 22px;
  overflow-y: auto;
  box-shadow: -12px 0 36px rgba(0, 0, 0, 0.14);
  transform: translateX(102%);
  transition: transform 0.18s ease;
}}
.drawer-box.open {{ transform: translateX(0); }}

.inp {{
  width: 100%;
  background: var(--surface-soft);
  color: var(--ink);
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  padding: 8px 11px;
  font-size: 13px;
}}
textarea.code-area {{
  width: 100%;
  min-height: 200px;
  background: var(--surface-soft);
  color: var(--ink);
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  padding: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
}}

@media print {{
  html, body {{ background: #ffffff !important; color: #000000 !important; min-height: auto; }}
  .no-print, .top-header .actions, .tools-drawer, .nav-tabs, .backdrop, .drawer-box {{ display: none !important; }}
  .tab-pane {{ display: block !important; margin-bottom: 18px; }}
  .card, .card-soft, .table-wrap {{ box-shadow: none !important; border: 1px solid #dfe3e8 !important; break-inside: avoid; }}
  table.sc {{ min-width: 100% !important; font-size: 10.5px !important; }}
  table.sc th:first-child, table.sc td:first-child {{ position: static !important; }}
}}
</style>
</head>
<body>
<div class="wrap">
  <!-- 심플 상단 헤더 1줄 -->
  <div class="top-header">
    <div class="co-pills" id="companyPills"></div>
    <div class="actions no-print">
      <button class="btn primary" onclick="openPasteModal()">데이터 붙여넣기</button>
      <button class="btn" id="toolsBtn" onclick="toggleTools()">옵션 · 내보내기</button>
      <button class="btn" id="themeBtn" onclick="toggleTheme()">다크 모드</button>
    </div>
  </div>

  <!-- 접이식 옵션 · 업종 보정 · 파일 도구 (기본 숨김으로 화면 정돈) -->
  <div id="toolsDrawer" class="tools-drawer no-print">
    <div class="tools-row">
      <span class="tools-lbl">분석 모드</span>
      <button class="chip" id="mode_general" onclick="setEntityMode('general')">일반 기업 (v2.2)</button>
      <button class="chip" id="mode_financial" onclick="setEntityMode('financial')">금융 (은행·보험·증권)</button>
      <button class="chip" id="mode_bdc" onclick="setEntityMode('bdc')">BDC (RIC)</button>
      <button class="chip" id="mode_reit" onclick="setEntityMode('reit')">리츠 (REITs)</button>
    </div>
    <div class="tools-row">
      <span class="tools-lbl">업종 보정</span>
      <button class="chip" id="tag_saas" onclick="toggleTag('saas')">구독·SaaS (이연수익 제외 유동비율)</button>
      <button class="chip" id="tag_cyclical" onclick="toggleTag('cyclical')">반도체·경기민감 (사이클 평균 참고)</button>
      <button class="chip" id="tag_commodity" onclick="toggleTag('commodity')">원자재·E&amp;P (유지 CapEx 중심)</button>
    </div>
    <div class="tools-row">
      <span class="tools-lbl">파일 · 점검</span>
      <button class="btn" onclick="openRedFlagEditorInModal()">Red Flag 수동 점검</button>
      <button class="btn" onclick="exportCurrentJson()">JSON 저장</button>
      <label class="btn" style="margin:0;">
        JSON 불러오기
        <input type="file" accept=".json,application/json" style="display:none;" onchange="importJsonFile(event)" />
      </label>
      <button class="btn" onclick="window.print()">PDF / 인쇄</button>
      <button class="btn" onclick="resetAllData()">초기화</button>
    </div>
  </div>

  <!-- 특수 업종 자동 전환 안내 -->
  <div id="specialModeBanner" class="notice-bar" style="display:none;"></div>

  <!-- Red Flag 최상단 경고 -->
  <div id="redFlagBanner" class="redflag-bar" style="display:none;"></div>

  <!-- 5개 핵심 탭 -->
  <div class="nav-tabs no-print">
    <button class="nav-tab" id="nav_tab1" onclick="switchTab('tab1')">요약</button>
    <button class="nav-tab" id="nav_tab2" onclick="switchTab('tab2')">10대 핵심 판정표</button>
    <button class="nav-tab" id="nav_tab3" onclick="switchTab('tab3')">밸류 · 환원 · 리스크</button>
    <button class="nav-tab" id="nav_tab4" onclick="switchTab('tab4')">회계 착시 · 추적 KPI</button>
    <button class="nav-tab" id="nav_tab5" onclick="switchTab('tab5')">종목 비교</button>
  </div>

  <div id="pane_tab1" class="tab-pane"></div>
  <div id="pane_tab2" class="tab-pane" style="display:none;"></div>
  <div id="pane_tab3" class="tab-pane" style="display:none;"></div>
  <div id="pane_tab4" class="tab-pane" style="display:none;"></div>
  <div id="pane_tab5" class="tab-pane" style="display:none;"></div>
</div>

<!-- 행 클릭 상세 드로어 -->
<div id="detailDrawer" class="drawer-box no-print">
  <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
    <strong id="drawerTitle" style="font-size:15px;">항목 상세</strong>
    <button class="btn" onclick="closeDrawer()">닫기</button>
  </div>
  <div id="drawerBody"></div>
</div>

<!-- 붙여넣기 모달 -->
<div id="pasteModal" class="backdrop no-print" onclick="if(event.target===this)closePasteModal()">
  <div class="modal-box">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
      <strong style="font-size:16px;">분석 텍스트 · JSON 붙여넣기</strong>
      <button class="btn" onclick="closePasteModal()">닫기</button>
    </div>
    <p style="margin:0 0 12px; font-size:13px; color:var(--muted);">
      v2.2 마크다운 판정표(<code>| 항목 | 기준 | ... |</code>) 또는 JSON을 붙여넣으면 모든 탭과 차트가 즉시 갱신됩니다. 미입력 필드는 임의 추정하지 않고 <code>확인 불가</code>로 유지합니다.
    </p>
    <div style="display:flex; gap:6px; margin-bottom:10px; flex-wrap:wrap;">
      <button class="btn" onclick="fillSchemaSample('json')">JSON 예시 채우기</button>
      <button class="btn" onclick="fillSchemaSample('md')">마크다운 표 예시 채우기</button>
    </div>
    <textarea id="pasteTextarea" class="code-area" placeholder="여기에 v2.2 JSON 또는 마크다운 판정표를 붙여넣으세요..."></textarea>
    <div id="pasteMsg" style="font-size:12.5px; margin-top:8px; color:var(--primary);"></div>
    <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:14px;">
      <button class="btn" onclick="applyPasteData(true)">비교 종목으로 추가</button>
      <button class="btn primary" onclick="applyPasteData(false)">현재 종목에 반영</button>
    </div>
  </div>
</div>

<!-- 사업부 믹스 모달 -->
<div id="segModal" class="backdrop no-print" onclick="if(event.target===this)closeSegModal()">
  <div class="modal-box" style="width:min(500px,95vw);">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
      <strong style="font-size:15.5px;">핵심 사업부 매출 비중</strong>
      <button class="btn" onclick="closeSegModal()">닫기</button>
    </div>
    <div id="segModalBody"></div>
  </div>
</div>

<script>
const INITIAL_COMPANIES = {safe_json};
let state = {{
  companies: JSON.parse(JSON.stringify(INITIAL_COMPANIES)),
  activeIdx: 0,
  activeTab: "{init_tab}",
  showNonGaap: false,
  toolsOpen: false,
  theme: "light"
}};

try {{
  const savedTheme = localStorage.getItem("v22_theme");
  if (savedTheme === "dark" || savedTheme === "light") {{
    state.theme = savedTheme;
    document.documentElement.setAttribute("data-theme", savedTheme);
  }}
}} catch(e) {{}}

function esc(s) {{
  if (s === null || s === undefined) return "";
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}}

function curCo() {{
  if (!state.companies.length) return null;
  if (state.activeIdx >= state.companies.length) state.activeIdx = 0;
  return state.companies[state.activeIdx];
}}

function activeRows(co) {{
  if (!co || !co.scorecards) return [];
  const m = co.active_mode || co.auto_mode || "general";
  return co.scorecards[m] || co.scorecards.general || [];
}}

function statusBadge(st) {{
  if (st === "pass") return '<span class="pill p-pass">충족</span>';
  if (st === "warn") return '<span class="pill p-warn">조건부</span>';
  if (st === "fail") return '<span class="pill p-fail">미충족</span>';
  return '<span class="pill p-unk">확인 불가</span>';
}}

function calcCountsAndReliability(co) {{
  const rows = activeRows(co);
  let pass = 0, warn = 0, fail = 0, unkStatus = 0, unkIncluded = 0;
  rows.forEach(r => {{
    if (r.status === "pass") pass++;
    else if (r.status === "warn") warn++;
    else if (r.status === "fail") fail++;
    else unkStatus++;
    const txtJoin = [r.ttm, r.cagr, ...(r.fy || [])].join(" ");
    if (r.status === "unknown" || r.has_unknown_sub || txtJoin.includes("확인 불가")) unkIncluded++;
  }});
  let relLabel = "높음", relClass = "p-pass";
  if (unkIncluded >= 4) {{ relLabel = "낮음"; relClass = "p-fail"; }}
  else if (unkIncluded >= 2) {{ relLabel = "보통"; relClass = "p-warn"; }}
  return {{ total: rows.length, pass, warn, fail, unkStatus, unkIncluded, relLabel, relClass }};
}}

function modeLabel(m) {{
  if (m === "financial") return "금융 전용";
  if (m === "bdc") return "BDC 전용";
  if (m === "reit") return "리츠 전용";
  return "일반 기업 v2.2";
}}

function toggleTools() {{
  state.toolsOpen = !state.toolsOpen;
  document.getElementById("toolsDrawer").className = "tools-drawer no-print" + (state.toolsOpen ? " open" : "");
  document.getElementById("toolsBtn").className = "btn" + (state.toolsOpen ? " active" : "");
}}

function toggleTheme() {{
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  try {{ localStorage.setItem("v22_theme", state.theme); }} catch(e) {{}}
  renderAll();
}}

function switchTab(t) {{ state.activeTab = t; renderAll(); }}
function selectCompany(idx) {{ state.activeIdx = idx; renderAll(); }}

function setEntityMode(m) {{
  const co = curCo();
  if (!co) return;
  co.active_mode = m;
  if (m !== "general" && !co.mode_banner) {{
    if (m === "financial") co.mode_banner = "은행·보험·증권은 고객 예금·준비금이 부채로 계상되어 일반 부채비율·FCF 기준을 적용할 수 없으므로 ROE·PBR·NIM·CET1·NPL 전용 기준을 사용합니다.";
    if (m === "bdc") co.mode_banner = "BDC(RIC)는 투자수익 90%+ 의무배당 구조이므로 일반 FCF 대신 주당 NII 커버리지·NAV·Non-Accrual·PIK·규제 D/E 기준을 사용합니다.";
    if (m === "reit") co.mode_banner = "리츠(REITs)는 감가상각 비중이 커 GAAP 순이익이 왜곡되므로 FFO/AFFO·LTV·이자보상·만기구조 전용 기준을 사용합니다.";
  }}
  renderAll();
}}

function toggleTag(tag) {{
  const co = curCo();
  if (!co) return;
  co.tags = co.tags || [];
  const i = co.tags.indexOf(tag);
  if (i >= 0) co.tags.splice(i, 1);
  else co.tags.push(tag);
  renderAll();
}}

function createBlankCompany(tkr, nm) {{
  const mkUnk = (id, num, name, crit) => ({{
    id, num, name, criteria: crit,
    fy: ["확인 불가", "확인 불가", "확인 불가", "확인 불가"],
    cagr: "확인 불가", ttm: "확인 불가",
    status: "unknown", has_unknown_sub: true,
    formula: "v2.2 표준 산식", footnote: "데이터 미입력 상태", raw_note: ""
  }});
  return {{
    schema_version: "v2.2", ticker: tkr, name: nm,
    as_of_date: new Date().toISOString().slice(0, 10),
    currency: "USD", trade_currency: "USD", unit_label: "$B · $M / 조·억 원",
    fiscal_month: 12, fiscal_month_label: "확인 불가", sector: "미입력", industry: "",
    auto_mode: "general", active_mode: "general", mode_banner: "", tags: [],
    fy_headers: ["FY-3", "FY-2", "FY-1", "FY0"], ttm_header: "TTM/분기말",
    red_flags: {{ rf1_credit_reg: false, rf1_note: "확인 불가", rf2_off_bs: false, rf2_pct_of_equity: null, rf2_note: "확인 불가", rf3_debt_payout: false, rf3_note: "확인 불가" }},
    insights: ["데이터가 입력되지 않았습니다. 상단 [데이터 붙여넣기]를 눌러 반영해 주세요."],
    charts: {{ labels: ["FY-3","FY-2","FY-1","FY0","TTM"], revenue:[null,null,null,null,null], opm_gaap:[null,null,null,null,null], opm_nongaap:[null,null,null,null,null], fcf_basic:[null,null,null,null,null], fcf_ex_sbc:[null,null,null,null,null], net_debt_ebitda:[null,null,null,null,null] }},
    segments: [],
    scorecards: {{
      general: [
        mkUnk("g1","①","ROE(평균자본) & ROIC","ROE ≥12% · ROIC ≥8~11%"),
        mkUnk("g2","②","영업이익률 (GAAP / 조정)","≥12%"),
        mkUnk("g3","③","매출 성장 & 핵심 사업부 믹스","3Y CAGR ≥6%"),
        mkUnk("g4","④","희석주식 수 변화 & 주당 괴리","3Y ≤+1.5%"),
        mkUnk("g5","⑤","부채비율 & 차입금 D/E","부채 ≤150%"),
        mkUnk("g6","⑥","순부채/EBITDA · 이자보상 · 신용등급","≤2.5x · ≥5x"),
        mkUnk("g7","⑦","유동비율 · 당좌비율","≥150% / ≥100%"),
        mkUnk("g8","⑧","OCF vs 당기순이익","OCF/NI ≥90%"),
        mkUnk("g9","⑨","기본 FCF & SBC 차감 FCF","양(+) & 성장"),
        mkUnk("g10","⑩","현금흐름 부호 패턴","(+ / - / -)")
      ],
      financial: [], bdc: [], reit: []
    }},
    valuation: {{ basis: "확인 불가", forward_pe: null, trailing_pe: null, ev_ebitda: null, fcf_yield: null, div_yield: null, pbr: null, peer_median: {{}} }},
    overlay12: {{ cash_div_fmt:"확인 불가", buyback_fmt:"확인 불가", total_return_fmt:"확인 불가", fcf_fmt:"확인 불가", return_of_fcf_pct:null, sh_yield_mcap_pct:null, goodwill_fmt:"확인 불가", equity_fmt:"확인 불가", goodwill_to_eq_pct:null, lease_fmt:"확인 불가", lease_to_eq_pct:null, off_bs_commit_fmt:"확인 불가", off_bs_to_eq_pct:null }},
    guidance_risks: [], distortions: [], tracking_kpis: []
  }};
}}

function svgDonut(pass, warn, fail, unk) {{
  const total = Math.max(pass + warn + fail + unk, 1);
  const r = 38, c = 2 * Math.PI * r;
  const segs = [
    {{ v: pass, col: "#00b894" }},
    {{ v: warn, col: "#f59f00" }},
    {{ v: fail, col: "#f04452" }},
    {{ v: unk,  col: "#cbd5e1" }}
  ];
  let offset = 0, circles = "";
  segs.forEach(s => {{
    if (s.v <= 0) return;
    const len = (s.v / total) * c;
    circles += `<circle cx="48" cy="48" r="${{r}}" fill="none" stroke="${{s.col}}" stroke-width="10" stroke-dasharray="${{len.toFixed(2)}} ${{(c - len).toFixed(2)}}" stroke-dashoffset="${{(-offset).toFixed(2)}}" transform="rotate(-90 48 48)" />`;
    offset += len;
  }});
  return `<svg width="96" height="96" viewBox="0 0 96 96" aria-label="판정 요약 도넛">
    <circle cx="48" cy="48" r="${{r}}" fill="none" stroke="var(--surface-soft)" stroke-width="10" />
    ${{circles}}
    <text x="48" y="52" text-anchor="middle" font-size="16" font-weight="800" fill="var(--ink)">${{pass}}/${{total}}</text>
  </svg>`;
}}

function fmtCompactMoney(v, ccy) {{
  if (v === null || v === undefined || !isFinite(v)) return "확인 불가";
  const s = v < 0 ? "-" : "";
  const a = Math.abs(v);
  if (ccy === "KRW") {{
    if (a >= 1e12) return s + (a / 1e12).toFixed(1) + "조";
    if (a >= 1e8) return s + Math.round(a / 1e8).toLocaleString() + "억";
    return s + Math.round(a).toLocaleString();
  }}
  if (a >= 1e12) return s + "$" + (a / 1e12).toFixed(2) + "T";
  if (a >= 1e9) return s + "$" + (a / 1e9).toFixed(1) + "B";
  if (a >= 1e6) return s + "$" + (a / 1e6).toFixed(0) + "M";
  return s + "$" + Math.round(a).toLocaleString();
}}

/* 토스 스타일 KPI + 스파크라인 카드 */
function sparkCard(title, labels, seriesA, seriesB, fmtFn, subNote) {{
  const ptsA = (seriesA || []).map((v, i) => (v !== null && v !== undefined && isFinite(v)) ? {{ i, v: Number(v) }} : null).filter(Boolean);
  const ptsB = (seriesB || []).map((v, i) => (v !== null && v !== undefined && isFinite(v)) ? {{ i, v: Number(v) }} : null).filter(Boolean);
  const latestTxt = ptsA.length ? fmtFn(ptsA[ptsA.length - 1].v) : "확인 불가";

  if (!ptsA.length && !ptsB.length) {{
    return `<div class="card">
      <div style="font-size:12.5px; color:var(--muted); font-weight:600;">${{esc(title)}}</div>
      <div style="font-size:20px; font-weight:800; margin:6px 0 18px; color:var(--muted);">확인 불가</div>
      <div style="font-size:11.5px; color:var(--muted);">공시 시계열 미제공</div>
    </div>`;
  }}

  const allV = [...ptsA.map(p => p.v), ...ptsB.map(p => p.v)];
  let minV = Math.min(...allV), maxV = Math.max(...allV);
  if (maxV === minV) {{ maxV += 1; minV -= 1; }}
  const W = 230, H = 64, padX = 8, padY = 10;
  const n = Math.max((labels || []).length, 2);
  const xAt = i => padX + (i / (n - 1)) * (W - padX * 2);
  const yAt = v => padY + (1 - (v - minV) / (maxV - minV)) * (H - padY * 2);

  const mkLine = (pts, col, dash) => {{
    if (!pts.length) return "";
    const d = pts.map((p, idx) => `${{idx === 0 ? 'M' : 'L'}} ${{xAt(p.i).toFixed(1)}} ${{yAt(p.v).toFixed(1)}}`).join(" ");
    const last = pts[pts.length - 1];
    return `<path d="${{d}}" fill="none" stroke="${{col}}" stroke-width="2.2" stroke-linecap="round" ${{dash ? 'stroke-dasharray="3 3"' : ''}} />
            <circle cx="${{xAt(last.i).toFixed(1)}}" cy="${{yAt(last.v).toFixed(1)}}" r="3.5" fill="${{col}}" />`;
  }};

  return `<div class="card">
    <div style="font-size:12.5px; color:var(--muted); font-weight:600;">${{esc(title)}}</div>
    <div class="num" style="font-size:21px; font-weight:800; text-align:left; margin:4px 0 8px;">${{esc(latestTxt)}}</div>
    <svg width="100%" height="${{H}}" viewBox="0 0 ${{W}} ${{H}}">
      ${{mkLine(ptsA, "#3182f6", false)}}
      ${{mkLine(ptsB, "#00b894", true)}}
    </svg>
    <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--muted); margin-top:2px;">
      <span>${{esc((labels || [])[0] || '')}}</span>
      <span>${{esc(subNote || (labels || [])[(labels || []).length - 1] || 'TTM')}}</span>
    </div>
  </div>`;
}}

function renderTopBars(co) {{
  if (!co) return;
  const st = calcCountsAndReliability(co);
  const m = co.active_mode || co.auto_mode || "general";

  const pillsHtml = state.companies.map((c, idx) =>
    `<button class="co-pill ${{idx === state.activeIdx ? 'active' : ''}}" onclick="selectCompany(${{idx}})">${{esc(c.name)}} <span style="opacity:0.7; font-weight:500;">${{esc(c.ticker)}}</span></button>`
  ).join("");
  const badgesHtml = `<span class="pill p-unk">${{esc(modeLabel(m))}}</span><span class="pill ${{st.relClass}}">데이터 신뢰도 ${{st.relLabel}}</span>`;
  document.getElementById("companyPills").innerHTML = pillsHtml + badgesHtml;
  document.getElementById("themeBtn").textContent = state.theme === "light" ? "다크 모드" : "라이트 모드";

  ["general", "financial", "bdc", "reit"].forEach(k => {{
    const el = document.getElementById("mode_" + k);
    if (el) el.className = "chip" + (m === k ? " on" : "");
  }});
  ["saas", "cyclical", "commodity"].forEach(t => {{
    const el = document.getElementById("tag_" + t);
    if (el) el.className = "chip" + ((co.tags || []).includes(t) ? " on" : "");
  }});

  const sb = document.getElementById("specialModeBanner");
  if (m !== "general" && co.mode_banner) {{
    sb.style.display = "block";
    sb.textContent = co.mode_banner;
  }} else {{
    sb.style.display = "none";
  }}

  const rf = co.red_flags || {{}};
  const triggered = [];
  if (rf.rf1_credit_reg) triggered.push(`신용등급 하향·내부통제·규제 조사: ${{esc(rf.rf1_note)}}`);
  if (rf.rf2_off_bs || (rf.rf2_pct_of_equity !== null && rf.rf2_pct_of_equity >= 50)) {{
    const pctTxt = rf.rf2_pct_of_equity !== null ? ` (자본 대비 ${{Number(rf.rf2_pct_of_equity).toFixed(1)}}%)` : "";
    triggered.push(`과도한 부외 보증·구매약정${{esc(pctTxt)}}: ${{esc(rf.rf2_note)}}`);
  }}
  if (rf.rf3_debt_payout) triggered.push(`FCF 100% 초과 차입 주주환원 지속: ${{esc(rf.rf3_note)}}`);

  const rfb = document.getElementById("redFlagBanner");
  if (triggered.length) {{
    rfb.style.display = "block";
    rfb.innerHTML = `<div style="font-weight:800; font-size:14px; margin-bottom:4px;">Red Flag 경고 (${{triggered.length}}건) — 점수와 무관하게 최우선 점검 필요</div>
      <ul style="margin:0; padding-left:18px; font-size:13px;">${{triggered.map(t => `<li>${{t}}</li>`).join("")}}</ul>`;
  }} else {{
    rfb.style.display = "none";
  }}

  const tab2Lbl = m === "general" ? "10대 핵심 판정표" : `${{modeLabel(m)}} 판정표`;
  document.getElementById("nav_tab2").textContent = tab2Lbl;

  ["tab1", "tab2", "tab3", "tab4", "tab5"].forEach(tk => {{
    document.getElementById("nav_" + tk).className = "nav-tab" + (state.activeTab === tk ? " active" : "");
    document.getElementById("pane_" + tk).style.display = (state.activeTab === tk ? "block" : "none");
  }});
}}

function renderTab1(co) {{
  const st = calcCountsAndReliability(co);
  const ch = co.charts || {{}};
  const m = co.active_mode || co.auto_mode || "general";

  document.getElementById("pane_tab1").innerHTML = `
    <div class="grid-2">
      <div class="card" style="display:flex; flex-direction:column; justify-content:space-between;">
        <div class="sec-title">
          <span>핵심 기준 통과 현황</span>
          <span style="font-size:12px; color:var(--muted); font-weight:500;">확인불가 포함 ${{st.unkIncluded}}/${{st.total}}개</span>
        </div>
        <div style="display:flex; align-items:center; gap:20px; margin:4px 0;">
          ${{svgDonut(st.pass, st.warn, st.fail, st.unkStatus)}}
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px 18px; flex:1;">
            <div><div style="font-size:12px; color:var(--muted);">충족</div><div class="num" style="font-size:19px; font-weight:800; text-align:left; color:var(--pass-fg);">${{st.pass}}</div></div>
            <div><div style="font-size:12px; color:var(--muted);">조건부</div><div class="num" style="font-size:19px; font-weight:800; text-align:left; color:var(--warn-fg);">${{st.warn}}</div></div>
            <div><div style="font-size:12px; color:var(--muted);">미충족</div><div class="num" style="font-size:19px; font-weight:800; text-align:left; color:var(--fail-fg);">${{st.fail}}</div></div>
            <div><div style="font-size:12px; color:var(--muted);">확인 불가</div><div class="num" style="font-size:19px; font-weight:800; text-align:left; color:var(--muted);">${{st.unkStatus}}</div></div>
          </div>
        </div>
        <div style="font-size:12px; color:var(--muted); margin-top:10px;">
          기준일 ${{esc(co.as_of_date)}} · ${{esc(co.fiscal_month_label)}} · 단위 ${{esc(co.unit_label)}}
        </div>
      </div>

      <div class="card-soft">
        <div class="sec-title"><span>핵심 요약</span><span style="font-size:12px; color:var(--muted); font-weight:500;">${{esc(co.sector)}}</span></div>
        <ul style="margin:0; padding-left:18px; display:flex; flex-direction:column; gap:9px; font-size:13.8px; color:var(--ink-2);">
          ${{(co.insights || []).slice(0, 3).map(line => `<li>${{esc(line)}}</li>`).join("")}}
        </ul>
      </div>
    </div>

    <div class="grid-5">
      ${{sparkCard("매출 추이", ch.labels, ch.revenue, null, v => fmtCompactMoney(v, co.currency), "TTM")}}
      ${{sparkCard("영업이익률", ch.labels, ch.opm_gaap, ch.opm_nongaap, v => v.toFixed(1) + "%", "GAAP 기준")}}
      ${{sparkCard("잉여현금흐름 (FCF)", ch.labels, ch.fcf_basic, ch.fcf_ex_sbc, v => fmtCompactMoney(v, co.currency), "점선: SBC 차감")}}
      ${{sparkCard("순부채 / EBITDA", ch.labels, ch.net_debt_ebitda, null, v => v < 0 ? "순현금" : v.toFixed(2) + "x", "2.5x 이하 권장")}}
      ${{(function() {{
        const icTxt = ch.interest_coverage_txt || "";
        const icArr = ch.interest_coverage || [];
        const hasPts = icArr.some(v => v !== null && v !== undefined && isFinite(v));
        if (hasPts) {{
          const sub = icTxt === "N/A(충족)" ? "순현금·이자수익 우위 (≥5x 충족)" : "5x 이상 안전 (EBIT÷이자)";
          return sparkCard("이자보상배율", ch.labels, icArr, null, v => v >= 100 ? "100x+" : v.toFixed(1) + "x", sub);
        }}
        const disp = icTxt || "확인 불가";
        const col = disp === "N/A(충족)" ? "var(--pass-fg)" : (disp.includes("적자") ? "var(--fail-fg)" : "var(--muted)");
        const sub = disp === "N/A(충족)" ? "순현금·순이자수익 우위 (충족)" : (disp.includes("적자") ? "영업적자 — 이자상환 위험" : "이자비용 미분리");
        return `<div class="card">
          <div style="font-size:12px; color:var(--muted); font-weight:600;">이자보상배율 (EBIT÷이자)</div>
          <div style="font-size:19px; font-weight:800; margin:6px 0 18px; color:${{col}};">${{esc(disp)}}</div>
          <div style="font-size:11px; color:var(--muted);">${{esc(sub)}}</div>
        </div>`;
      }})()}}
    </div>
  `;
}}

function renderTab2(co) {{
  const m = co.active_mode || co.auto_mode || "general";
  const rows = activeRows(co);
  const hdrs = co.fy_headers || ["FY-3", "FY-2", "FY-1", "FY0"];

  let rowsHtml = "";
  rows.forEach((r, idx) => {{
    const fyCells = (r.fy || ["-", "-", "-", "-"]).map((cell, ci) => {{
      if (r.id === "g2" && state.showNonGaap && r.fy_nongaap) {{
        const ng = r.fy_nongaap[ci];
        const ngTxt = (ng !== null && ng !== undefined && isFinite(ng)) ? Number(ng).toFixed(1) + "%" : "미입력";
        return `<td class="num"><div>${{esc(cell)}}</div><div style="font-size:11.5px; color:var(--primary);">조정 ${{esc(ngTxt)}}</div></td>`;
      }}
      return `<td class="num">${{esc(cell)}}</td>`;
    }}).join("");

    const mixBtn = r.id === "g3"
      ? ` <button class="btn no-print" style="padding:2px 7px; font-size:11px; margin-left:4px;" onclick="event.stopPropagation(); openSegModal();">사업부 비중</button>`
      : "";

    rowsHtml += `<tr onclick="openRowDrawer(${{idx}})">
      <td><div style="font-weight:700; color:var(--ink);">${{esc(r.num)}} ${{esc(r.name)}}${{mixBtn}}</div></td>
      <td>${{esc(r.criteria)}}</td>
      ${{fyCells}}
      <td class="num">${{esc(r.cagr)}}</td>
      <td class="num" style="font-weight:600;">${{esc(r.ttm)}}</td>
      <td>${{statusBadge(r.status)}}</td>
    </tr>`;

    if (r.id === "g7" && ((co.tags || []).includes("saas") || r.saas_cr_ttm !== null)) {{
      const sFy = (r.saas_cr_fy || [null,null,null,null]).map(v => `<td class="num">${{v !== null && v !== undefined ? Number(v).toFixed(0) + '%' : '확인 불가'}}</td>`).join("");
      const sTtm = (r.saas_cr_ttm !== null && r.saas_cr_ttm !== undefined) ? Number(r.saas_cr_ttm).toFixed(1) + "%" : "확인 불가";
      rowsHtml += `<tr class="aux-row" onclick="openRowDrawer(${{idx}})">
        <td style="padding-left:22px;">SaaS 이연수익 제외 유동비율</td>
        <td>선수금 제외 ≥150%</td>
        ${{sFy}}
        <td class="num">구독 보정</td>
        <td class="num">${{esc(sTtm)}}</td>
        <td><span class="pill p-unk">보조</span></td>
      </tr>`;
    }}
  }});

  const topCtrl = m === "general" ? `
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
      <span style="font-size:13px; color:var(--muted);">행을 클릭하면 산식과 각주를 보고 주석 수치(신용등급·Non-GAAP 등)를 직접 입력할 수 있습니다.</span>
      <div class="actions no-print">
        <button class="btn ${{state.showNonGaap ? 'active' : ''}}" onclick="state.showNonGaap=!state.showNonGaap; renderTab2(curCo());">Non-GAAP 동시 표기</button>
      </div>
    </div>` : `<div style="font-size:13px; color:var(--muted); margin-bottom:12px;">행을 클릭하면 산식 확인 및 IR·주석 수치 입력이 가능합니다.</div>`;

  document.getElementById("pane_tab2").innerHTML = `
    ${{topCtrl}}
    <div class="table-wrap">
      <table class="sc" aria-label="핵심 판정표">
        <thead>
          <tr>
            <th>항목</th>
            <th>기준</th>
            <th>${{esc(hdrs[0])}}</th>
            <th>${{esc(hdrs[1])}}</th>
            <th>${{esc(hdrs[2])}}</th>
            <th>${{esc(hdrs[3])}}</th>
            <th>3년 변화 / CAGR</th>
            <th>${{esc(co.ttm_header || 'TTM/분기말')}}</th>
            <th>판정</th>
          </tr>
        </thead>
        <tbody>${{rowsHtml}}</tbody>
      </table>
    </div>
  `;
}}

function getPeerMedian(co, key) {{
  const manual = co.valuation && co.valuation.peer_median && co.valuation.peer_median[key];
  if (manual !== null && manual !== undefined && isFinite(manual)) return Number(manual);
  if (state.companies.length >= 2) {{
    const vals = state.companies
      .map(c => c.valuation ? c.valuation[key] : null)
      .filter(v => v !== null && v !== undefined && isFinite(v))
      .map(Number).sort((a, b) => a - b);
    if (vals.length >= 2) {{
      const mid = Math.floor(vals.length / 2);
      return Number((vals.length % 2 ? vals[mid] : (vals[mid - 1] + vals[mid]) / 2).toFixed(2));
    }}
  }}
  return null;
}}

function renderTab3(co) {{
  const v = co.valuation || {{}};
  const o12 = co.overlay12 || {{}};
  const valItems = [
    {{ k: "forward_pe", lbl: "Forward P/E", unit: "배" }},
    {{ k: "ev_ebitda",  lbl: "EV / EBITDA", unit: "배" }},
    {{ k: "fcf_yield",  lbl: "FCF 수익률",   unit: "%" }},
    {{ k: "div_yield",  lbl: "배당수익률",   unit: "%" }}
  ];

  const barsHtml = valItems.map(it => {{
    const myV = (v[it.k] !== null && v[it.k] !== undefined && isFinite(v[it.k])) ? Number(v[it.k]) : null;
    const pmV = getPeerMedian(co, it.k);
    const mx = Math.max(myV || 0, pmV || 0, 1);
    const wMy = myV !== null ? Math.min(Math.max((myV / mx) * 100, 3), 100) : 0;
    const wPm = pmV !== null ? Math.min(Math.max((pmV / mx) * 100, 3), 100) : 0;
    return `<div style="margin-bottom:14px;">
      <div style="display:flex; justify-content:space-between; font-size:13px; margin-bottom:5px;">
        <span style="font-weight:600;">${{esc(it.lbl)}}</span>
        <span class="num"><b>${{myV !== null ? myV.toFixed(2) + it.unit : '확인 불가'}}</b> <span style="color:var(--muted);">· 피어 ${{pmV !== null ? pmV.toFixed(2) + it.unit : '미입력'}}</span></span>
      </div>
      <div style="display:flex; flex-direction:column; gap:4px;">
        <div class="bar-track"><div class="bar-fill" style="width:${{wMy}}%; background:var(--primary);"></div></div>
        ${{pmV !== null ? `<div class="bar-track" style="height:5px;"><div class="bar-fill" style="width:${{wPm}}%; background:#94a3b8;"></div></div>` : ''}}
      </div>
    </div>`;
  }}).join("");

  const retPct = (o12.return_of_fcf_pct !== null && o12.return_of_fcf_pct !== undefined && isFinite(o12.return_of_fcf_pct)) ? Number(o12.return_of_fcf_pct) : null;
  const retCol = retPct === null ? "#94a3b8" : (retPct > 100 ? "#f04452" : (retPct > 80 ? "#f59f00" : "#00b894"));

  const risksHtml = (co.guidance_risks || []).slice(0, 3).map(rc => {{
    const cls = rc.level === "위험" ? "p-fail" : (rc.level === "주의" ? "p-warn" : "p-unk");
    return `<div class="card">
      <div class="sec-title" style="font-size:14px;"><span>${{esc(rc.title)}}</span><span class="pill ${{cls}}">${{esc(rc.level)}}</span></div>
      <div style="font-size:13.2px; color:var(--ink-2);">${{esc(rc.body)}}</div>
    </div>`;
  }}).join("");

  document.getElementById("pane_tab3").innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="sec-title"><span>밸류에이션</span><span class="pill p-unk">${{esc(v.basis || 'GAAP 동일기준')}}</span></div>
        ${{barsHtml}}
      </div>

      <div class="card">
        <div class="sec-title"><span>현금 주주환원 · 영업권 · 부외약정</span><span class="pill p-unk">현금유출 기준</span></div>
        <div style="margin-bottom:16px;">
          <div style="display:flex; justify-content:space-between; font-size:13px; margin-bottom:6px;">
            <span>현금배당(${{esc(o12.cash_div_fmt)}}) + 자사주(${{esc(o12.buyback_fmt)}}) ÷ FCF</span>
            <b class="num">${{retPct !== null ? retPct.toFixed(1) + '%' : '확인 불가'}}</b>
          </div>
          <div class="bar-track" style="height:10px;"><div class="bar-fill" style="width:${{retPct !== null ? Math.min(retPct, 100) : 0}}%; background:${{retCol}};"></div></div>
          <div style="font-size:12px; color:var(--muted); margin-top:5px;">
            시가총액 대비 총환원수익률: <b class="num">${{o12.sh_yield_mcap_pct !== null && o12.sh_yield_mcap_pct !== undefined ? o12.sh_yield_mcap_pct + '%' : '확인 불가'}}</b>
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div class="card-soft" style="padding:14px;">
            <div style="font-size:12px; color:var(--muted);">영업권·무형자산 / 자본</div>
            <div class="num" style="font-size:18px; font-weight:800; text-align:left; margin:4px 0 2px;">
              ${{o12.goodwill_to_eq_pct !== null && o12.goodwill_to_eq_pct !== undefined ? o12.goodwill_to_eq_pct.toFixed(1) + '%' : '확인 불가'}}
            </div>
            <div style="font-size:11.5px; color:var(--muted);">${{esc(o12.goodwill_fmt)}}</div>
          </div>
          <div class="card-soft" style="padding:14px;">
            <div style="font-size:12px; color:var(--muted);">부외 약정 / 자본</div>
            <div class="num" style="font-size:18px; font-weight:800; text-align:left; margin:4px 0 2px;">
              ${{o12.off_bs_to_eq_pct !== null && o12.off_bs_to_eq_pct !== undefined ? Number(o12.off_bs_to_eq_pct).toFixed(1) + '%' : '확인 불가'}}
            </div>
            <div style="font-size:11.5px; color:var(--muted);">리스 ${{esc(o12.lease_fmt)}}</div>
          </div>
        </div>
      </div>
    </div>

    <div style="font-weight:700; font-size:14.5px; margin:18px 0 10px;">가이던스 및 향후 2~3년 구조적 리스크</div>
    <div class="grid-3">${{risksHtml}}</div>
  `;
}}

function renderTab4(co) {{
  const rows = activeRows(co);
  const weakRows = rows.filter(r => r.status === "warn" || r.status === "fail");
  const weakSummary = weakRows.length
    ? weakRows.map(r => `<li><b>${{esc(r.num)}} ${{esc(r.name)}}</b>: ${{esc(r.ttm)}} — ${{esc(r.footnote)}}</li>`).join("")
    : "<li>현재 미충족·조건부로 분류된 항목이 없습니다.</li>";

  const accHtml = (co.distortions || []).map((d, i) => {{
    const cls = (d.status === "주의" || d.status === "위험") ? "p-warn" : "p-pass";
    return `<details class="acc" ${{i === 0 ? 'open' : ''}}>
      <summary><span>${{esc(d.title)}}</span><span class="pill ${{cls}}">${{esc(d.status)}}</span></summary>
      <div class="acc-body">${{esc(d.body)}}</div>
    </details>`;
  }}).join("");

  const kpiHtml = (co.tracking_kpis || []).slice(0, 3).map(k => {{
    const cls = k.status === "양호" ? "p-pass" : (k.status === "위험" ? "p-fail" : "p-warn");
    return `<div class="card">
      <div class="sec-title" style="font-size:14px;"><span>${{esc(k.name)}}</span><span class="pill ${{cls}}">${{esc(k.status)}}</span></div>
      <div style="font-size:20px; font-weight:800; margin:6px 0;" class="num" style="text-align:left;">${{esc(k.current)}}</div>
      <div style="font-size:12.5px; color:var(--muted);">목표 기준: ${{esc(k.target)}}</div>
    </div>`;
  }}).join("");

  document.getElementById("pane_tab4").innerHTML = `
    <div style="font-weight:700; font-size:14.5px; margin:0 0 10px;">향후 2~4개 분기 추적 KPI</div>
    <div class="grid-3">${{kpiHtml}}</div>
    <div style="font-weight:700; font-size:14.5px; margin:18px 0 10px;">회계 왜곡 · 착시 점검</div>
    <details class="acc" open>
      <summary><span>조건부 · 미충족 항목 요약 (${{weakRows.length}}건)</span><span class="pill p-unk">요약</span></summary>
      <div class="acc-body"><ul style="margin:0; padding-left:18px; display:flex; flex-direction:column; gap:6px;">${{weakSummary}}</ul></div>
    </details>
    ${{accHtml}}
  `;
}}

function checkTtmModeRequired(cos) {{
  if (!cos || cos.length < 2) return false;
  for (let i = 0; i < cos.length; i++) {{
    for (let j = i + 1; j < cos.length; j++) {{
      const diff = Math.abs(Number(cos[i].fiscal_month || 12) - Number(cos[j].fiscal_month || 12));
      if (Math.min(diff, 12 - diff) >= 3) return true;
    }}
  }}
  return false;
}}

function renderTab5() {{
  const cos = state.companies;
  if (cos.length < 2) {{
    document.getElementById("pane_tab5").innerHTML = `
      <div class="card-soft" style="text-align:center; padding:36px 20px;">
        <div style="font-size:15.5px; font-weight:700; margin-bottom:6px;">비교할 종목을 2개 이상 불러와 주세요</div>
        <p style="color:var(--muted); font-size:13.5px; margin:0 0 16px;">
          위 입력창에 쉼표로 종목을 함께 입력(예: <code>SK하이닉스, 삼성전자</code> 또는 <code>MSFT, AAPL</code>)하면 핵심 10대 판정과 밸류에이션을 나란히 비교합니다.
        </p>
        <button class="btn primary" onclick="openPasteModal()">데이터 붙여넣기로 비교 종목 추가</button>
      </div>`;
    return;
  }}

  const needTtm = checkTtmModeRequired(cos);
  const ttmBanner = needTtm
    ? `<div class="notice-bar" style="background:var(--primary-soft); color:var(--primary);">
        TTM 기준 비교 모드 자동 적용 — 비교 종목 간 결산월이 3개월 이상 차이(${{cos.map(c => `${{esc(c.name)}} ${{esc(c.fiscal_month_label)}}`).join(" · ")}})나므로 최근 12개월(TTM) 기준으로 비교합니다.
      </div>`
    : "";

  const colHdrs = cos.map(c => `<th style="text-align:right;">${{esc(c.name)}}<br/><span style="font-weight:500; opacity:0.8;">${{esc(c.ticker)}} · ${{esc(c.fiscal_month_label)}}</span></th>`).join("");
  const baseMode = cos[0].active_mode || cos[0].auto_mode || "general";
  const baseRows = cos[0].scorecards[baseMode] || cos[0].scorecards.general || [];

  let compRows = `<tr>
    <td><b>충족 현황 · 데이터 신뢰도</b></td>
    <td>핵심 기준 요약</td>
    ${{cos.map(c => {{
      const s = calcCountsAndReliability(c);
      return `<td class="num"><b>충족 ${{s.pass}} · 조건부 ${{s.warn}} · 미충족 ${{s.fail}}</b><br/><span class="pill ${{s.relClass}}" style="margin-top:4px;">신뢰도 ${{s.relLabel}}</span></td>`;
    }}).join("")}}
  </tr>`;

  baseRows.forEach((br, rIdx) => {{
    const cells = cos.map(c => {{
      const cRows = c.scorecards[baseMode] || c.scorecards.general || [];
      const cr = cRows[rIdx];
      if (!cr) return `<td class="num"><span class="pill p-unk">업종 상이</span></td>`;
      const valTxt = needTtm ? cr.ttm : `${{cr.ttm}} (${{cr.cagr}})`;
      return `<td class="num"><div style="margin-bottom:4px;">${{esc(valTxt)}}</div>${{statusBadge(cr.status)}}</td>`;
    }}).join("");
    compRows += `<tr><td><b>${{esc(br.num)}} ${{esc(br.name)}}</b></td><td>${{esc(br.criteria)}}</td>${{cells}}</tr>`;
  }});

  [
    {{ k: "forward_pe", lbl: "Forward P/E", u: "배" }},
    {{ k: "ev_ebitda",  lbl: "EV / EBITDA", u: "배" }},
    {{ k: "fcf_yield",  lbl: "FCF 수익률",   u: "%" }},
    {{ k: "div_yield",  lbl: "배당수익률",   u: "%" }}
  ].forEach(vk => {{
    compRows += `<tr class="aux-row">
      <td><b>${{esc(vk.lbl)}}</b></td><td>밸류에이션</td>
      ${{cos.map(c => {{
        const vv = c.valuation ? c.valuation[vk.k] : null;
        return `<td class="num"><b>${{(vv !== null && vv !== undefined && isFinite(vv)) ? Number(vv).toFixed(2) + vk.u : '확인 불가'}}</b></td>`;
      }}).join("")}}
    </tr>`;
  }});

  document.getElementById("pane_tab5").innerHTML = `
    ${{ttmBanner}}
    <div class="table-wrap">
      <table class="sc" aria-label="종목 비교표">
        <thead><tr><th>항목</th><th>기준</th>${{colHdrs}}</tr></thead>
        <tbody>${{compRows}}</tbody>
      </table>
    </div>`;
}}

let currentDrawerIdx = null;
function openRowDrawer(idx) {{
  const co = curCo();
  const r = activeRows(co)[idx];
  if (!r) return;
  currentDrawerIdx = idx;
  document.getElementById("drawerTitle").textContent = `${{r.num}} ${{r.name}}`;

  let extraInputs = "";
  if (r.id === "g2") {{
    extraInputs = `<div style="margin-top:10px;"><label style="font-size:12px; color:var(--muted);">조정(Non-GAAP) 영업이익률(%)</label>
      <input id="dr_nongaap" class="inp" style="margin-top:4px;" type="number" step="0.1" value="${{r.ttm_nongaap !== null && r.ttm_nongaap !== undefined ? r.ttm_nongaap : ''}}" placeholder="예: 28.5" /></div>`;
  }} else if (r.id === "g6") {{
    extraInputs = `<div style="margin-top:10px;"><label style="font-size:12px; color:var(--muted);">신용등급 (Moody's / S&amp;P / Fitch)</label>
      <input id="dr_rating" class="inp" style="margin-top:4px;" type="text" value="${{esc(r.credit_rating || '')}}" placeholder="예: S&P AA-" /></div>`;
  }}

  document.getElementById("drawerBody").innerHTML = `
    <div style="margin-bottom:12px;">${{statusBadge(r.status)}} <span style="font-size:12.5px; color:var(--muted); margin-left:6px;">기준: ${{esc(r.criteria)}}</span></div>
    <div class="card-soft" style="padding:14px; margin-bottom:12px;">
      <div style="font-size:11.5px; color:var(--muted); font-weight:700;">산식</div>
      <div style="font-size:13px; margin-top:4px;">${{esc(r.formula)}}</div>
    </div>
    <div class="card" style="padding:14px; margin-bottom:14px;">
      <div style="font-size:11.5px; color:var(--muted); font-weight:700;">각주 · 참고</div>
      <div style="font-size:13px; margin-top:4px;">${{esc(r.footnote)}}</div>
      ${{r.raw_note ? `<div style="font-size:12px; color:var(--muted); margin-top:6px;">${{esc(r.raw_note)}}</div>` : ''}}
    </div>
    <div class="card" style="padding:14px;">
      <div style="font-size:13px; font-weight:700; margin-bottom:8px;">주석 수치 직접 보정</div>
      <label style="font-size:12px; color:var(--muted);">최근값 표기</label>
      <input id="dr_ttm" class="inp" style="margin:4px 0 10px;" type="text" value="${{esc(r.ttm)}}" />
      <label style="font-size:12px; color:var(--muted);">각주 메모</label>
      <input id="dr_fn" class="inp" style="margin:4px 0 10px;" type="text" value="${{esc(r.footnote)}}" />
      <label style="font-size:12px; color:var(--muted);">판정</label>
      <select id="dr_st" class="inp" style="margin-top:4px;">
        <option value="pass" ${{r.status==='pass'?'selected':''}}>충족</option>
        <option value="warn" ${{r.status==='warn'?'selected':''}}>조건부</option>
        <option value="fail" ${{r.status==='fail'?'selected':''}}>미충족</option>
        <option value="unknown" ${{r.status==='unknown'?'selected':''}}>확인 불가</option>
      </select>
      ${{extraInputs}}
      <button class="btn primary" style="width:100%; margin-top:14px; padding:10px;" onclick="saveRowDrawer()">저장</button>
    </div>`;
  document.getElementById("detailDrawer").classList.add("open");
}}
function closeDrawer() {{ document.getElementById("detailDrawer").classList.remove("open"); }}

function saveRowDrawer() {{
  const co = curCo();
  const r = activeRows(co)[currentDrawerIdx];
  if (!r) return;
  r.ttm = document.getElementById("dr_ttm").value.trim() || "확인 불가";
  r.footnote = document.getElementById("dr_fn").value.trim();
  r.status = document.getElementById("dr_st").value;
  r.has_unknown_sub = (r.status === "unknown" || r.ttm.includes("확인 불가"));
  if (r.id === "g2" && document.getElementById("dr_nongaap")) {{
    const ngv = parseFloat(document.getElementById("dr_nongaap").value);
    if (isFinite(ngv)) {{
      r.ttm_nongaap = ngv;
      r.ttm = `GAAP ${{r.ttm_gaap !== null ? r.ttm_gaap.toFixed(1) + '%' : '-'}} | 조정 ${{ngv.toFixed(1)}}%`;
      if (co.charts && co.charts.opm_nongaap) co.charts.opm_nongaap[4] = ngv;
      state.showNonGaap = true;
    }}
  }}
  if (r.id === "g6" && document.getElementById("dr_rating")) {{
    const rt = document.getElementById("dr_rating").value.trim();
    if (rt) {{ r.credit_rating = rt; r.cagr = `신용등급: ${{rt}}`; r.has_unknown_sub = false; }}
  }}
  closeDrawer();
  renderAll();
}}

function openSegModal() {{
  const co = curCo();
  if (!co) return;
  const segs = co.segments || [];
  let chartHtml = `<div class="card-soft" style="padding:14px; font-size:13px; color:var(--muted); margin-bottom:12px;">공시 사업부별 매출 비중이 미입력 상태입니다. 아래에 입력하면 즉시 시각화됩니다.</div>`;
  if (segs.length) {{
    const cols = ["#3182f6", "#00b894", "#f59f00", "#7048e8", "#f04452", "#8b95a1"];
    const sum = segs.reduce((a, b) => a + Number(b.pct || 0), 0) || 100;
    const bar = segs.map((s, i) => `<div style="width:${{(s.pct / sum * 100).toFixed(1)}}%; background:${{cols[i % cols.length]}};"></div>`).join("");
    const leg = segs.map((s, i) => `<div style="display:flex; justify-content:space-between; font-size:13px; padding:5px 0; border-bottom:1px solid var(--line);">
      <span><span style="color:${{cols[i % cols.length]}};">●</span> ${{esc(s.name)}}</span><b class="num">${{Number(s.pct).toFixed(1)}}%</b></div>`).join("");
    chartHtml = `<div style="display:flex; height:14px; border-radius:999px; overflow:hidden; margin-bottom:12px;">${{bar}}</div><div style="margin-bottom:12px;">${{leg}}</div>`;
  }}
  const curTxt = segs.map(s => `${{s.name}}: ${{s.pct}}`).join("\\n");
  document.getElementById("segModalBody").innerHTML = `
    ${{chartHtml}}
    <textarea id="segInputArea" class="code-area" style="min-height:100px;" placeholder="예:\nHBM·DRAM: 68\nNAND: 28\n기타: 4">${{esc(curTxt)}}</textarea>
    <div style="display:flex; justify-content:flex-end; margin-top:10px;"><button class="btn primary" onclick="saveSegments()">저장</button></div>`;
  document.getElementById("segModal").classList.add("open");
}}
function closeSegModal() {{ document.getElementById("segModal").classList.remove("open"); }}
function saveSegments() {{
  const co = curCo();
  const out = [];
  (document.getElementById("segInputArea").value || "").split(/\\r?\\n/).forEach(ln => {{
    const m = ln.match(/^([^:|]+)[:|]\\s*([0-9.]+)/);
    if (m) out.push({{ name: m[1].trim(), pct: parseFloat(m[2]) }});
  }});
  co.segments = out;
  openSegModal();
  renderAll();
}}

function openPasteModal() {{ document.getElementById("pasteMsg").textContent = ""; document.getElementById("pasteModal").classList.add("open"); }}
function closePasteModal() {{ document.getElementById("pasteModal").classList.remove("open"); }}

function fillSchemaSample(kind) {{
  const co = curCo();
  if (kind === "json") {{
    document.getElementById("pasteTextarea").value = JSON.stringify({{
      schema_version: "v2.2",
      ticker: co ? co.ticker : "EXAMPLE",
      name: co ? co.name : "예시기업",
      credit_rating: "S&P AA- (Stable)",
      off_bs_pct_of_equity: 18.5,
      off_bs_commit_fmt: "$4.2B (구매약정)",
      red_flags: {{ rf1_credit_reg: false, rf2_off_bs: false, rf3_debt_payout: false }},
      nongaap_opm_ttm: null,
      segments: [{{ name: "주력사업부", pct: 70 }}, {{ name: "기타", pct: 30 }}],
      insights: ["핵심 수익성 요약", "현금흐름 및 레버리지 요약", "밸류에이션 및 추적 KPI 요약"]
    }}, null, 2);
  }} else {{
    document.getElementById("pasteTextarea").value = [
      "| 항목 | 기준 | FY-3 | FY-2 | FY-1 | FY0 | 3년 CAGR | TTM/분기말 | 판정 |",
      "|---|---|---|---|---|---|---|---|---|",
      "| ① ROE(평균자본) & ROIC | ROE ≥12% | 14.2% | 15.1% | 16.8% | 18.4% | +4.2%p | ROE 18.9% / ROIC 14.5% | 충족 |",
      "| ⑥ 순부채/EBITDA · 이자보상 · 신용등급 | ≤2.5x · ≥5x | 순현금 | 순현금 | 순현금 | 순현금 | 신용등급: S&P AA | 순현금 · N/A(충족) | 충족 |"
    ].join("\\n");
  }}
}}

function openRedFlagEditorInModal() {{
  const co = curCo();
  if (!co) return;
  document.getElementById("pasteTextarea").value = JSON.stringify({{
    ticker: co.ticker, name: co.name, red_flags: co.red_flags,
    off_bs_pct_of_equity: co.overlay12 ? co.overlay12.off_bs_to_eq_pct : null,
    off_bs_commit_fmt: co.overlay12 ? co.overlay12.off_bs_commit_fmt : "확인 불가"
  }}, null, 2);
  document.getElementById("pasteMsg").textContent = "Red Flag 항목을 수정한 뒤 [현재 종목에 반영]을 누르세요.";
  document.getElementById("pasteModal").classList.add("open");
}}

function parseStatusToken(txt) {{
  const t = (txt || "").toLowerCase();
  if (t.includes("✅") || (t.includes("충족") && !t.includes("미충족"))) return "pass";
  if (t.includes("❌") || t.includes("미충족") || t.includes("위험")) return "fail";
  if (t.includes("🟡") || t.includes("조건부") || t.includes("주의")) return "warn";
  return "unknown";
}}

function applyPasteData(asNewCompany) {{
  const raw = (document.getElementById("pasteTextarea").value || "").trim();
  if (!raw) return;
  const msgEl = document.getElementById("pasteMsg");
  try {{
    const cleaned = raw.replace(/^```(?:json)?/i, "").replace(/```$/, "").trim();
    if (cleaned.startsWith("{{") || cleaned.startsWith("[")) {{
      const parsed = JSON.parse(cleaned);
      if (Array.isArray(parsed)) {{ state.companies = parsed; state.activeIdx = 0; }}
      else if (parsed.scorecards) {{
        if (asNewCompany) {{ state.companies.push(parsed); state.activeIdx = state.companies.length - 1; }}
        else {{ state.companies[state.activeIdx] = parsed; }}
      }} else {{
        let target = asNewCompany ? createBlankCompany(parsed.ticker || "CUSTOM", parsed.name || parsed.ticker || "신규기업") : curCo();
        if (asNewCompany) {{ state.companies.push(target); state.activeIdx = state.companies.length - 1; }}
        if (parsed.name) target.name = parsed.name;
        if (parsed.ticker) target.ticker = parsed.ticker;
        if (parsed.insights) target.insights = parsed.insights;
        if (parsed.segments) target.segments = parsed.segments;
        if (parsed.red_flags) target.red_flags = Object.assign(target.red_flags || {{}}, parsed.red_flags);
        if (parsed.off_bs_pct_of_equity !== undefined && target.overlay12) {{
          target.overlay12.off_bs_to_eq_pct = parsed.off_bs_pct_of_equity;
          target.red_flags.rf2_pct_of_equity = parsed.off_bs_pct_of_equity;
          if (Number(parsed.off_bs_pct_of_equity) >= 50) target.red_flags.rf2_off_bs = true;
        }}
        if (parsed.off_bs_commit_fmt && target.overlay12) {{
          target.overlay12.off_bs_commit_fmt = parsed.off_bs_commit_fmt;
          target.red_flags.rf2_note = parsed.off_bs_commit_fmt;
        }}
        const gRows = activeRows(target);
        if (parsed.credit_rating) {{
          const r6 = gRows.find(x => x.id === "g6");
          if (r6) {{ r6.credit_rating = parsed.credit_rating; r6.cagr = "신용등급: " + parsed.credit_rating; r6.has_unknown_sub = false; }}
        }}
        if (parsed.nongaap_opm_ttm !== null && parsed.nongaap_opm_ttm !== undefined) {{
          const r2 = gRows.find(x => x.id === "g2");
          if (r2) {{
            r2.ttm_nongaap = Number(parsed.nongaap_opm_ttm);
            r2.ttm = `GAAP ${{r2.ttm_gaap !== null ? r2.ttm_gaap.toFixed(1) + '%' : '-'}} | 조정 ${{r2.ttm_nongaap.toFixed(1)}}%`;
            state.showNonGaap = true;
          }}
        }}
      }}
      closePasteModal();
      if (state.companies.length >= 2 && asNewCompany) state.activeTab = "tab5";
      renderAll();
      return;
    }}
  }} catch(err) {{}}

  const lines = raw.split(/\\r?\\n/).filter(l => l.includes("|"));
  let target = asNewCompany ? createBlankCompany("MD_PASTE", "붙여넣기 기업") : curCo();
  if (asNewCompany) {{ state.companies.push(target); state.activeIdx = state.companies.length - 1; }}
  const rows = activeRows(target);
  let matched = 0;
  lines.forEach(ln => {{
    if (/^\\s*\\|?[\\s:-]+\\|/.test(ln)) return;
    const cols = ln.replace(/^\\|/, "").replace(/\\|$/, "").split("|").map(c => c.trim());
    if (cols.length < 4 || cols[0] === "항목") return;
    const head = cols[0];
    let row = rows.find(r => head.includes(r.num) || head.toLowerCase().includes(r.name.slice(0, 4).toLowerCase()));
    if (!row && matched < rows.length && /^[①-⑩0-9]/.test(head)) row = rows[matched];
    if (row) {{
      if (cols.length >= 9) {{
        row.criteria = cols[1] || row.criteria;
        row.fy = [cols[2], cols[3], cols[4], cols[5]];
        row.cagr = cols[6];
        row.ttm = cols[7];
        row.status = parseStatusToken(cols[8]);
      }} else {{
        row.ttm = cols[cols.length - 2] || row.ttm;
        row.status = parseStatusToken(cols[cols.length - 1]);
      }}
      row.has_unknown_sub = (row.status === "unknown" || row.ttm.includes("확인 불가"));
      matched++;
    }}
  }});
  if (matched > 0) {{ closePasteModal(); renderAll(); }}
  else {{ msgEl.textContent = "인식 가능한 JSON 또는 마크다운 표 형식이 아닙니다. [예시 채우기]를 참고해 주세요."; }}
}}

function exportCurrentJson() {{
  const payload = state.companies.length > 1 ? state.companies : curCo();
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: "application/json" }});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `v22_${{curCo() ? curCo().ticker : 'research'}}_${{new Date().toISOString().slice(0,10)}}.json`;
  a.click();
}}

function importJsonFile(ev) {{
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = e => {{ document.getElementById("pasteTextarea").value = String(e.target.result || ""); applyPasteData(false); }};
  reader.readAsText(file);
}}

function resetAllData() {{
  state.companies = JSON.parse(JSON.stringify(INITIAL_COMPANIES));
  state.activeIdx = 0;
  state.showNonGaap = false;
  renderAll();
}}

function renderAll() {{
  const co = curCo();
  if (!co) return;
  renderTopBars(co);
  renderTab1(co);
  renderTab2(co);
  renderTab3(co);
  renderTab4(co);
  renderTab5();
}}

renderAll();
</script>
</body>
</html>"""
