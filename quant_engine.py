from __future__ import annotations

import math
import numpy as np
import pandas as pd


def _extract_series_sorted(df: pd.DataFrame | None, candidates: list[str]) -> pd.Series:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.Series(dtype=float)
    imap = {str(i).strip().lower(): i for i in df.index}
    for name in candidates:
        k = name.strip().lower()
        if k in imap:
            raw = df.loc[imap[k]]
            if isinstance(raw, pd.DataFrame):
                raw = raw.iloc[0]
            rec = {}
            for col in sorted(raw.index, key=lambda c: str(c)[:10]):
                v = pd.to_numeric(raw[col], errors="coerce")
                if pd.notna(v) and math.isfinite(float(v)):
                    rec[str(col)[:10]] = float(v)
            return pd.Series(rec, dtype=float)
    return pd.Series(dtype=float)


def _score_band(val: float | None, lo: float, hi: float, higher_is_better: bool = True) -> float | None:
    if val is None or pd.isna(val) or not math.isfinite(float(val)):
        return None
    v = float(val)
    if hi == lo:
        return 50.0
    if higher_is_better:
        ratio = (v - lo) / (hi - lo)
    else:
        ratio = (hi - v) / (hi - lo)
    return round(min(max(ratio, 0.0), 1.0) * 100.0, 1)


# ─────────────────────────────────────────────────────────────────────────────
# 1. 피오트로스키 F-Score (Piotroski 9-Point Financial Strength Score)
# ─────────────────────────────────────────────────────────────────────────────
def compute_piotroski_f_score(fin: pd.DataFrame, bs: pd.DataFrame, cf: pd.DataFrame) -> dict:
    ni_s = _extract_series_sorted(fin, ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"])
    rev_s = _extract_series_sorted(fin, ["Total Revenue", "Operating Revenue", "Revenue"])
    gp_s = _extract_series_sorted(fin, ["Gross Profit"])
    ocf_s = _extract_series_sorted(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    assets_s = _extract_series_sorted(bs, ["Total Assets"])
    ltd_s = _extract_series_sorted(bs, ["Long Term Debt", "Long Term Debt And Capital Lease Obligation", "Total Debt"])
    ca_s = _extract_series_sorted(bs, ["Current Assets", "Total Current Assets"])
    cl_s = _extract_series_sorted(bs, ["Current Liabilities", "Total Current Liabilities"])
    shares_s = _extract_series_sorted(bs, ["Ordinary Shares Number", "Share Issued", "Common Stock Shares Outstanding"])

    checks: list[dict] = []

    def _add(name: str, passed, detail: str):
        is_valid = (passed is not None) and (not pd.isna(passed))
        ok_bool = bool(passed) if is_valid else None
        checks.append({
            "항목": name,
            "판정": "✅ 통과 (+1)" if ok_bool is True else ("❌ 미달 (0)" if ok_bool is False else "⚪ 데이터 부족"),
            "점수": 1 if ok_bool is True else 0,
            "유효": is_valid,
            "근거": detail,
        })

    # 1. 당기순이익 > 0
    if not ni_s.empty:
        v = float(ni_s.iloc[-1])
        _add("1. 순이익 흑자 (NI > 0)", v > 0, "최근 연간 순이익 흑자" if v > 0 else "최근 연간 순이익 적자")
    else:
        _add("1. 순이익 흑자 (NI > 0)", None, "순이익 데이터 없음")

    # 2. 영업현금흐름 > 0
    if not ocf_s.empty:
        v = float(ocf_s.iloc[-1])
        _add("2. 영업현금흐름 흑자 (OCF > 0)", v > 0, "본업에서 실제 현금 유입" if v > 0 else "영업현금흐름 유출")
    else:
        _add("2. 영업현금흐름 흑자 (OCF > 0)", None, "현금흐름표 데이터 없음")

    # 3. ROA 전년 대비 개선
    common_roa = sorted(set(ni_s.index) & set(assets_s.index))
    if len(common_roa) >= 2 and assets_s[common_roa[-1]] > 0 and assets_s[common_roa[-2]] > 0:
        r1 = ni_s[common_roa[-1]] / assets_s[common_roa[-1]] * 100.0
        r0 = ni_s[common_roa[-2]] / assets_s[common_roa[-2]] * 100.0
        _add("3. 총자산이익률(ROA) 개선", r1 > r0, f"ROA {r0:.1f}% → {r1:.1f}%")
    else:
        _add("3. 총자산이익률(ROA) 개선", None, "2개년 이상 ROA 데이터 부족")

    # 4. 현금이익의 질 (OCF > Net Income)
    common_q = sorted(set(ocf_s.index) & set(ni_s.index))
    if common_q:
        dt = common_q[-1]
        ok = ocf_s[dt] > ni_s[dt]
        _add("4. 이익의 질 (OCF > 순이익)", ok, "회계 이익보다 실제 현금 유입이 큼" if ok else "장부 이익 대비 현금 유입이 적음")
    else:
        _add("4. 이익의 질 (OCF > 순이익)", None, "OCF/순이익 비교 불가")

    # 5. 장기부채비율 하락 (Debt/Assets 감소)
    common_lev = sorted(set(ltd_s.index) & set(assets_s.index))
    if len(common_lev) >= 2 and assets_s[common_lev[-1]] > 0 and assets_s[common_lev[-2]] > 0:
        l1 = ltd_s[common_lev[-1]] / assets_s[common_lev[-1]] * 100.0
        l0 = ltd_s[common_lev[-2]] / assets_s[common_lev[-2]] * 100.0
        _add("5. 부채 레버리지 축소", l1 <= l0, f"차입금/자산 {l0:.1f}% → {l1:.1f}%")
    else:
        _add("5. 부채 레버리지 축소", None, "2개년 차입금 데이터 부족")

    # 6. 유동비율 개선
    common_cr = sorted(set(ca_s.index) & set(cl_s.index))
    if len(common_cr) >= 2 and cl_s[common_cr[-1]] > 0 and cl_s[common_cr[-2]] > 0:
        c1 = ca_s[common_cr[-1]] / cl_s[common_cr[-1]]
        c0 = ca_s[common_cr[-2]] / cl_s[common_cr[-2]]
        _add("6. 유동비율 개선", c1 > c0, f"유동비율 {c0:.2f}배 → {c1:.2f}배")
    else:
        _add("6. 유동비율 개선", None, "2개년 유동자산/부채 부족")

    # 7. 주식수 희석 없음 (유상증자 없음)
    if len(shares_s) >= 2 and shares_s.iloc[-2] > 0:
        chg = (shares_s.iloc[-1] - shares_s.iloc[-2]) / shares_s.iloc[-2] * 100.0
        _add("7. 주식 희석 없음 (증자 없음)", chg <= 1.0, f"발행주식수 전년 대비 {chg:+.1f}%")
    else:
        _add("7. 주식 희석 없음 (증자 없음)", None, "발행주식수 시계열 없음")

    # 8. 매출총이익률(GPM) 개선
    common_gm = sorted(set(gp_s.index) & set(rev_s.index))
    if len(common_gm) >= 2 and rev_s[common_gm[-1]] > 0 and rev_s[common_gm[-2]] > 0:
        g1 = gp_s[common_gm[-1]] / rev_s[common_gm[-1]] * 100.0
        g0 = gp_s[common_gm[-2]] / rev_s[common_gm[-2]] * 100.0
        _add("8. 매출총이익률(GPM) 개선", g1 > g0, f"GPM {g0:.1f}% → {g1:.1f}%")
    else:
        _add("8. 매출총이익률(GPM) 개선", None, "2개년 매출총이익 부족")

    # 9. 총자산회전율 개선 (Revenue/Assets 상승)
    common_at = sorted(set(rev_s.index) & set(assets_s.index))
    if len(common_at) >= 2 and assets_s[common_at[-1]] > 0 and assets_s[common_at[-2]] > 0:
        t1 = rev_s[common_at[-1]] / assets_s[common_at[-1]]
        t0 = rev_s[common_at[-2]] / assets_s[common_at[-2]]
        _add("9. 자산회전율 개선", t1 > t0, f"매출/자산 {t0:.2f}회 → {t1:.2f}회")
    else:
        _add("9. 자산회전율 개선", None, "2개년 매출/자산 부족")

    score = sum(x["점수"] for x in checks)
    valid_cnt = sum(1 for x in checks if x["유효"])
    if valid_cnt < 4:
        return {"ok": False, "score": None, "valid_cnt": valid_cnt, "grade": "⚪ 산출 불가", "df": pd.DataFrame(checks)}

    norm9 = round((score / valid_cnt) * 9) if valid_cnt < 9 else score
    if norm9 >= 7:
        grade = f"🟢 최상위 우량 ({score}/{valid_cnt}점)"
    elif norm9 >= 4:
        grade = f"🟡 보통·안정 ({score}/{valid_cnt}점)"
    else:
        grade = f"🔴 재무 악화 경보 ({score}/{valid_cnt}점)"

    return {
        "ok": True,
        "score": score,
        "valid_cnt": valid_cnt,
        "norm9": norm9,
        "grade": grade,
        "df": pd.DataFrame([{k: v for k, v in x.items() if k != "유효"} for x in checks]),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. 알트만 Z-Score (Altman Z-Score — 기업 파산 예측 모델)
# ─────────────────────────────────────────────────────────────────────────────
def compute_altman_z_score(metrics: dict, fin: pd.DataFrame, bs: pd.DataFrame, sector: str = "", industry: str = "") -> dict:
    si = f"{sector} {industry}".lower()
    if any(k in si for k in ("bank", "financial", "insurance", "금융", "은행", "보험", "증권")):
        return {"ok": False, "z": None, "zone": "🏦 금융업 적용 제외 (예수금 구조 특성)"}
    if any(k in si for k in ("reit", "real estate", "리츠", "부동산")):
        return {"ok": False, "z": None, "zone": "🏢 리츠·부동산 적용 제외 (자산회전율 구조 특성)"}
    if any(k in si for k in ("utilities", "유틸리티", "전력", "가스")):
        return {"ok": False, "z": None, "zone": "⚡ 유틸리티 업종 적용 제외 (설비자산 구조 특성)"}

    assets_s = _extract_series_sorted(bs, ["Total Assets"])
    liab_s = _extract_series_sorted(bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    ca_s = _extract_series_sorted(bs, ["Current Assets", "Total Current Assets"])
    cl_s = _extract_series_sorted(bs, ["Current Liabilities", "Total Current Liabilities"])
    re_s = _extract_series_sorted(bs, ["Retained Earnings"])

    total_assets = float(assets_s.iloc[-1]) if not assets_s.empty else None
    total_liab = float(liab_s.iloc[-1]) if not liab_s.empty else None
    curr_a = float(ca_s.iloc[-1]) if not ca_s.empty else None
    curr_l = float(cl_s.iloc[-1]) if not cl_s.empty else None
    retained = float(re_s.iloc[-1]) if not re_s.empty else 0.0

    ebit = metrics.get("ttm_op")
    rev = metrics.get("ttm_rev")
    mcap = metrics.get("mcap") if metrics.get("same_ccy", True) else None

    if not total_assets or total_assets <= 0 or not total_liab or total_liab <= 0 or ebit is None or rev is None or not mcap:
        return {"ok": False, "z": None, "zone": "⚪ 재무 항목 부족 (산출 불가)"}

    wc = (curr_a - curr_l) if (curr_a is not None and curr_l is not None) else 0.0
    x1 = wc / total_assets
    x2 = retained / total_assets
    x3 = float(ebit) / total_assets
    x4 = float(mcap) / total_liab
    x5 = float(rev) / total_assets

    z = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5
    if z >= 2.99:
        zone = "🟢 안전 지대 (Safe Zone · 파산 위험 극히 낮음)"
    elif z >= 1.81:
        zone = "🟡 경계 지대 (Grey Zone · 부채·현금 점검)"
    else:
        zone = "🔴 부실 경보 (Distress Zone · 신용/재무 리스크 큼)"

    return {"ok": True, "z": round(z, 2), "zone": zone}


# ─────────────────────────────────────────────────────────────────────────────
# 3. 퀀트 리스크·수익률 통계 + ATR 손절/익절 + 1년 추세 전략 백테스트
# ─────────────────────────────────────────────────────────────────────────────
def compute_quant_price_stats(hist_1y: pd.DataFrame, is_kr: bool = False) -> dict:
    if hist_1y is None or hist_1y.empty or "Close" not in hist_1y.columns:
        return {"ok": False}

    df = hist_1y.copy()
    for col in ("Open", "High", "Low", "Close"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Close"])
    if len(df) < 35:
        return {"ok": False}

    closes = df["Close"]
    rets = closes.pct_change().dropna()
    if len(rets) < 25:
        return {"ok": False}

    rf_annual = 0.03 if is_kr else 0.04
    rf_daily = rf_annual / 252.0

    mean_d = float(rets.mean())
    std_d = float(rets.std())
    ann_ret = (float(closes.iloc[-1]) / float(closes.iloc[0])) ** (252.0 / max(len(rets), 1)) - 1.0
    ann_vol = std_d * math.sqrt(252.0)

    sharpe = ((mean_d - rf_daily) / std_d * math.sqrt(252.0)) if std_d > 0 else 0.0
    down_rets = rets[rets < rf_daily]
    down_std = float(down_rets.std()) if len(down_rets) >= 5 else std_d
    sortino = ((mean_d - rf_daily) / down_std * math.sqrt(252.0)) if down_std > 0 else 0.0

    # MDD & Underwater series
    cum_max = closes.cummax()
    dd_series = (closes / cum_max - 1.0) * 100.0
    mdd_pct = float(dd_series.min())

    # 95% 일간 VaR & CVaR (Expected Shortfall)
    var_95 = float(np.percentile(rets, 5)) * 100.0
    tail = rets[rets <= np.percentile(rets, 5)]
    cvar_95 = float(tail.mean()) * 100.0 if len(tail) > 0 else var_95

    win_rate = float((rets > 0).mean()) * 100.0

    # 12M-1M 모멘텀 (최근 21거래일 제외 수익률 — 학술 퀀트 핵심 팩터)
    if len(closes) > 25:
        mom_12_1 = (float(closes.iloc[-22]) / float(closes.iloc[0]) - 1.0) * 100.0
    else:
        mom_12_1 = (float(closes.iloc[-1]) / float(closes.iloc[0]) - 1.0) * 100.0
    mom_3m = (float(closes.iloc[-1]) / float(closes.iloc[max(-63, -len(closes))]) - 1.0) * 100.0
    mom_1m = (float(closes.iloc[-1]) / float(closes.iloc[max(-21, -len(closes))]) - 1.0) * 100.0

    # 14일 ATR (Average True Range)
    atr_14 = None
    atr_pct = None
    if "High" in df.columns and "Low" in df.columns and df["High"].notna().sum() >= 20:
        prev_close = closes.shift(1)
        tr = pd.concat([
            (df["High"] - df["Low"]).abs(),
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ], axis=1).max(axis=1)
        atr_val = tr.rolling(14).mean().iloc[-1]
        if pd.notna(atr_val) and float(atr_val) > 0:
            atr_14 = float(atr_val)
            atr_pct = (atr_14 / float(closes.iloc[-1])) * 100.0

    if atr_14 is None:
        atr_14 = float(closes.iloc[-1]) * std_d * 1.25
        atr_pct = (atr_14 / float(closes.iloc[-1])) * 100.0

    # 1년 간이 퀀트 백테스트: 단기(20/60일) & 중기(60/120일) 추세 전략 (미래참조 차단 + 편도 0.1% 거래비용 반영)
    bt_df = pd.DataFrame({"Close": closes}).copy()
    bt_df["ret"] = bt_df["Close"].pct_change().fillna(0.0)
    bt_df["ma20"] = bt_df["Close"].rolling(20).mean()
    bt_df["ma60"] = bt_df["Close"].rolling(60).mean()
    bt_df["ma120"] = bt_df["Close"].rolling(120).mean()

    sig_short = ((bt_df["Close"] > bt_df["ma20"]) | (bt_df["ma20"] > bt_df["ma60"])).astype(float)
    pos_short = sig_short.shift(1).fillna(0.0)  # 미래참조(Look-ahead bias) 엄격 차단

    sig_mid = (
        ((bt_df["Close"] > bt_df["ma60"]) | (bt_df["ma60"] > bt_df["ma120"]))
        if len(bt_df) >= 125
        else (bt_df["Close"] > bt_df["ma60"])
    ).astype(float)
    pos_mid = sig_mid.shift(1).fillna(0.0)

    bt_valid = bt_df.iloc[20:].copy() if len(bt_df) > 40 else bt_df.copy()
    ps_v = pos_short.loc[bt_valid.index]
    pm_v = pos_mid.loc[bt_valid.index]

    fee_rate = 0.001  # 편도 0.10% (왕복 0.20%) 거래비용 반영
    trades_short = int((ps_v.diff().abs().fillna(0.0) > 0).sum())
    trades_mid = int((pm_v.diff().abs().fillna(0.0) > 0).sum())
    net_ret_short = bt_valid["ret"] * ps_v - ps_v.diff().abs().fillna(0.0) * fee_rate
    net_ret_mid = bt_valid["ret"] * pm_v - pm_v.diff().abs().fillna(0.0) * fee_rate

    bt_valid["단순보유(Buy&Hold)"] = (1.0 + bt_valid["ret"]).cumprod() * 100.0 - 100.0
    bt_valid["퀀트추세전략"] = (1.0 + net_ret_short).cumprod() * 100.0 - 100.0
    bt_valid["중기추세전략(60/120)"] = (1.0 + net_ret_mid).cumprod() * 100.0 - 100.0

    bh_ret = float(bt_valid["단순보유(Buy&Hold)"].iloc[-1])
    qt_ret = float(bt_valid["퀀트추세전략"].iloc[-1])
    qm_ret = float(bt_valid["중기추세전략(60/120)"].iloc[-1])
    bh_eq = 1.0 + bt_valid["단순보유(Buy&Hold)"] / 100.0
    qt_eq = 1.0 + bt_valid["퀀트추세전략"] / 100.0
    qm_eq = 1.0 + bt_valid["중기추세전략(60/120)"] / 100.0
    bh_mdd = float((bh_eq / bh_eq.cummax() - 1.0).min()) * 100.0
    qt_mdd = float((qt_eq / qt_eq.cummax() - 1.0).min()) * 100.0
    qm_mdd = float((qm_eq / qm_eq.cummax() - 1.0).min()) * 100.0
    curr_signal = "🟢 매수/보유 시그널 (추세 우위)" if float(sig_short.iloc[-1]) > 0 else "🔴 현금 관망 시그널 (추세 이탈)"

    bt_chart_df = bt_valid[["단순보유(Buy&Hold)", "퀀트추세전략", "중기추세전략(60/120)"]].reset_index()
    bt_chart_df = bt_chart_df.rename(columns={bt_chart_df.columns[0]: "날짜"})
    bt_chart_df["날짜"] = pd.to_datetime(bt_chart_df["날짜"]).dt.tz_localize(None)

    dd_chart_df = dd_series.reset_index()
    dd_chart_df.columns = ["날짜", "낙폭(%)"]
    dd_chart_df["날짜"] = pd.to_datetime(dd_chart_df["날짜"]).dt.tz_localize(None)

    # 변동성 타겟팅 적정 비중 (연 변동성 15% 목표 기준, 최대 25% 캡)
    vol_target_weight = min(max((15.0 / max(ann_vol * 100.0, 5.0)) * 20.0, 3.0), 25.0)

    return {
        "ok": True,
        "price": float(closes.iloc[-1]),
        "ann_ret_pct": round(ann_ret * 100.0, 1),
        "ann_vol_pct": round(ann_vol * 100.0, 1),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "mdd_pct": round(mdd_pct, 1),
        "var_95": round(var_95, 2),
        "cvar_95": round(cvar_95, 2),
        "win_rate": round(win_rate, 1),
        "mom_12_1": round(mom_12_1, 1),
        "mom_3m": round(mom_3m, 1),
        "mom_1m": round(mom_1m, 1),
        "atr_14": atr_14,
        "atr_pct": round(atr_pct, 2),
        "stop_loss_2atr": max(float(closes.iloc[-1]) - 2.0 * atr_14, 0.0),
        "stop_loss_3atr": max(float(closes.iloc[-1]) - 3.0 * atr_14, 0.0),
        "take_profit_2r": float(closes.iloc[-1]) + 4.0 * atr_14,
        "take_profit_3r": float(closes.iloc[-1]) + 6.0 * atr_14,
        "vol_target_weight": round(vol_target_weight, 1),
        "bt_bh_ret": round(bh_ret, 1),
        "bt_qt_ret": round(qt_ret, 1),
        "bt_qm_ret": round(qm_ret, 1),
        "bt_bh_mdd": round(bh_mdd, 1),
        "bt_qt_mdd": round(qt_mdd, 1),
        "bt_qm_mdd": round(qm_mdd, 1),
        "bt_trades_short": trades_short,
        "bt_trades_mid": trades_mid,
        "curr_signal": curr_signal,
        "bt_chart_df": bt_chart_df,
        "dd_chart_df": dd_chart_df,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. 6대 팩터 멀티-팩터 퀀트 종합 모델 (Value · Quality · Momentum · LowVol · Growth · Safety)
# ─────────────────────────────────────────────────────────────────────────────
def compute_quant_multifactor(
    metrics: dict,
    p_stats: dict,
    f_score: dict,
    z_score: dict,
    forecast: dict,
    eps_rev: dict,
) -> dict:
    def _avg_valid(vals: list[float | None]) -> float | None:
        v = [float(x) for x in vals if x is not None and pd.notna(x)]
        return round(sum(v) / len(v), 1) if v else None

    # 1. Value (가치)
    s_val = _avg_valid([
        _score_band(metrics.get("fcf_yield"), 0.0, 8.0, True),
        _score_band(metrics.get("ev_ebitda"), 6.0, 28.0, False) if (metrics.get("ev_ebitda") or 0) > 0 else None,
        _score_band(metrics.get("pe"), 8.0, 38.0, False) if (metrics.get("pe") or 0) > 0 else None,
        _score_band(metrics.get("pbr"), 0.7, 6.0, False) if (metrics.get("pbr") or 0) > 0 else None,
    ])

    # 2. Quality (퀄리티)
    s_qual = _avg_valid([
        _score_band(metrics.get("ttm_roic") or metrics.get("avg_roic"), 4.0, 25.0, True),
        _score_band(metrics.get("ttm_roe") or metrics.get("avg_roe"), 5.0, 25.0, True),
        _score_band(metrics.get("ttm_gm") or metrics.get("avg_gm"), 15.0, 65.0, True),
        _score_band(metrics.get("ttm_cash_conv") or metrics.get("avg_cash_conv"), 30.0, 110.0, True),
    ])

    # 3. Momentum (12M-1M 모멘텀 + 3M + Sharpe)
    s_mom = None
    if p_stats.get("ok"):
        s_mom = _avg_valid([
            _score_band(p_stats.get("mom_12_1"), -25.0, 60.0, True),
            _score_band(p_stats.get("mom_3m"), -15.0, 30.0, True),
            _score_band(p_stats.get("sharpe"), -0.5, 2.0, True),
        ])

    # 4. Low Volatility (저변동성 · 낙폭 방어)
    s_vol = None
    if p_stats.get("ok"):
        s_vol = _avg_valid([
            _score_band(p_stats.get("ann_vol_pct"), 15.0, 55.0, False),
            _score_band(abs(p_stats.get("mdd_pct", -30.0)), 10.0, 50.0, False),
            _score_band(metrics.get("beta"), 0.6, 1.8, False),
        ])

    # 5. Growth & Revision (선행 성장 · EPS 추정치 상향)
    fc_cagr = forecast["rev_trend"].get("cagr") if (forecast and forecast.get("ok")) else None
    eps_90 = eps_rev.get("chg_90d_0y") if (eps_rev and eps_rev.get("ok") and eps_rev.get("mode") == "eps") else None
    s_grow = _avg_valid([
        _score_band(fc_cagr if fc_cagr is not None else metrics.get("rev_cagr"), -5.0, 28.0, True),
        _score_band(metrics.get("earn_growth"), -10.0, 30.0, True),
        _score_band(eps_90, -10.0, 15.0, True),
    ])

    # 6. Safety (F-Score + Z-Score + 부채/이자보상)
    f_pts = (f_score["norm9"] / 9.0 * 100.0) if (f_score and f_score.get("ok")) else None
    z_pts = _score_band(z_score.get("z"), 1.2, 4.5, True) if (z_score and z_score.get("ok")) else None
    s_safe = _avg_valid([
        f_pts,
        z_pts,
        _score_band(metrics.get("dte_debt"), 20.0, 180.0, False),
        _score_band(metrics.get("interest_cov"), 1.5, 12.0, True),
    ])

    factors = [
        {"팩터": "가치 (Value)", "점수": s_val, "비중": 0.18, "설명": "FCF수익률·EV/EBITDA·PER·PBR"},
        {"팩터": "퀄리티 (Quality)", "점수": s_qual, "비중": 0.22, "설명": "ROIC·ROE·매출총이익률·현금전환율"},
        {"팩터": "모멘텀 (12M-1M)", "점수": s_mom, "비중": 0.18, "설명": "12개월-1개월 순수 모멘텀·샤프비율"},
        {"팩터": "저변동성 (Low-Vol)", "점수": s_vol, "비중": 0.12, "설명": "연변동성·MDD·Beta 하방방어"},
        {"팩터": "성장·추정치 (Growth)", "점수": s_grow, "비중": 0.15, "설명": "향후 3년 성장·EPS 90일 상향"},
        {"팩터": "재무안전 (Safety)", "점수": s_safe, "비중": 0.15, "설명": "F-Score·Z-Score·부채·이자보상"},
    ]

    w_sum = sum(f["비중"] for f in factors if f["점수"] is not None)
    total_score = (
        round(sum(f["점수"] * f["비중"] for f in factors if f["점수"] is not None) / w_sum, 1)
        if w_sum > 0
        else 0.0
    )

    if total_score >= 78:
        grade = "S등급 (강력 퀀트 매수 상위권)"
    elif total_score >= 65:
        grade = "A등급 (우수 멀티팩터 종목)"
    elif total_score >= 52:
        grade = "B등급 (중립 · 팩터 선별)"
    elif total_score >= 38:
        grade = "C등급 (보수적 관찰)"
    else:
        grade = "D등급 (퀀트 비중 축소 권장)"

    return {
        "total_score": total_score,
        "grade": grade,
        "factors": factors,
        "df": pd.DataFrame([f for f in factors if f["점수"] is not None]),
    }
