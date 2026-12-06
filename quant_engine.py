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


# ─────────────────────────────────────────────────────────────────────────────
# 5. 종목별 5년 자본 방어 백테스트 (단순보유 vs 월간 매크로 비중방어 vs 월간 200일선 방어)
#    - 미래참조 완전 차단 (t-1 시그널 -> t 수익) · 편도 0.1%(왕복 0.2%) 거래비용 반영
#    - 일간 잦은 손절(휩소)을 막기 위해 월말 리밸런싱 기준(Meb Faber 방식) 적용
# ─────────────────────────────────────────────────────────────────────────────
def compute_stock_defense_backtest(
    hist_long: pd.DataFrame,
    macro_score_series: pd.Series | None = None,
    is_kr: bool = False,
    bench_series: pd.Series | None = None,
    bench_name: str = "",
) -> dict:
    if hist_long is None or hist_long.empty or "Close" not in hist_long.columns:
        return {"ok": False}

    df = hist_long.copy()
    closes = pd.to_numeric(df["Close"], errors="coerce").dropna()
    if len(closes) < 120:
        return {"ok": False}

    try:
        closes.index = pd.to_datetime(closes.index).tz_localize(None)
    except Exception:
        closes.index = pd.to_datetime(closes.index)
    closes = closes[~closes.index.duplicated(keep="last")].sort_index()

    # 200일선 워밍업(데이터가 260일 미만이면 60일선으로 자동 조정)
    ma_win = 200 if len(closes) >= 260 else 60
    ma_s = closes.rolling(ma_win).mean()
    valid_idx = ma_s.dropna().index
    if len(valid_idx) < 60:
        return {"ok": False}

    # 최근 5년(최대 ~1260 거래일) 평가 구간
    c_eval = closes.loc[valid_idx].tail(1260)
    ma_eval = ma_s.loc[c_eval.index]
    n_yrs = max((c_eval.index[-1] - c_eval.index[0]).days / 365.25, 0.5)
    period_label = f"{c_eval.index[0].strftime('%Y-%m')} ~ {c_eval.index[-1].strftime('%Y-%m')} (약 {n_yrs:.1f}년)"

    rf = 0.032 if is_kr else 0.040
    cash_daily = (1.0 + rf * 0.6) ** (1.0 / 252.0) - 1.0  # 보수적 현금 대피 수익(단기채·파킹통장)
    fee_oneway = 0.001

    def _sim(pos_raw: pd.Series) -> dict:
        pos = pos_raw.shift(1).fillna(1.0)
        ret = c_eval.pct_change().fillna(0.0)
        tr = pos.diff().abs().fillna(0.0)
        sr = pos * ret + (1.0 - pos) * cash_daily - tr * fee_oneway
        eq = (1.0 + sr).cumprod()
        tot = (eq.iloc[-1] - 1.0) * 100.0
        cagr = (eq.iloc[-1] ** (1.0 / n_yrs) - 1.0) * 100.0
        dd = (eq / eq.cummax() - 1.0) * 100.0
        mdd = float(dd.min())
        ann_vol = float(sr.std() * np.sqrt(252.0) * 100.0) if sr.std() > 0 else 0.0
        sharpe = ((float(sr.mean()) * 252.0 - rf * 0.6) / (float(sr.std()) * np.sqrt(252.0))) if sr.std() > 0 else 0.0
        trades = int((tr > 0.01).sum())
        return {
            "tot": round(tot, 1),
            "cagr": round(cagr, 1),
            "mdd": round(mdd, 1),
            "vol": round(ann_vol, 1),
            "sharpe": round(sharpe, 2),
            "trades": trades,
            "eq_s": eq,
            "eq_pct": (eq - 1.0) * 100.0,
            "dd_pct": dd,
        }

    # 전략 1: 단순 보유 (Buy & Hold)
    res_bh = _sim(pd.Series(1.0, index=c_eval.index))

    # 전략 2: 월간 200일선 추세 방어 (월말 종가 >= MA200 보유 / 이탈 시 현금 대피)
    try:
        c_m = c_eval.resample("ME").last().reindex(c_eval.index, method="ffill").bfill()
        ma_m = ma_eval.resample("ME").last().reindex(c_eval.index, method="ffill").bfill()
    except Exception:
        c_m = c_eval.resample("M").last().reindex(c_eval.index, method="ffill").bfill()
        ma_m = ma_eval.resample("M").last().reindex(c_eval.index, method="ffill").bfill()
    sig_m200 = (c_m >= ma_m).astype(float)
    res_m200 = _sim(sig_m200)

    # 전략 3: 월간 매크로 비중 방어 (19년 검증 4대 매크로 신호등 월말 리밸런싱: 100/75/50/20%)
    has_macro_bt = False
    res_macro = None
    if macro_score_series is not None and not macro_score_series.empty:
        ms = macro_score_series.copy()
        try:
            ms.index = pd.to_datetime(ms.index).tz_localize(None)
        except Exception:
            pass
        try:
            ms_m = ms.resample("ME").last().reindex(c_eval.index, method="ffill").bfill()
        except Exception:
            ms_m = ms.resample("M").last().reindex(c_eval.index, method="ffill").bfill()
        if ms_m.notna().sum() >= 60:
            w_macro = ms_m.round().map({4: 1.0, 3: 1.0, 2: 0.75, 1: 0.50, 0: 0.20}).fillna(0.75)
            res_macro = _sim(w_macro)
            has_macro_bt = True

    # ── 하락장(Bear Market) 실증 분석: ① 이 종목 최악 폭락기(고점→저점) ② 2022 글로벌 하락장
    def _seg_ret(eq_s: pd.Series, start_dt, end_dt) -> float | None:
        sub = eq_s.loc[start_dt:end_dt]
        if len(sub) < 2 or float(sub.iloc[0]) <= 0:
            return None
        return round((float(sub.iloc[-1]) / float(sub.iloc[0]) - 1.0) * 100.0, 1)

    def _recovery_needed(loss_pct: float | None) -> float | None:
        if loss_pct is None or loss_pct >= 0 or loss_pct <= -99.0:
            return None
        frac = abs(loss_pct) / 100.0
        return round((1.0 / (1.0 - frac) - 1.0) * 100.0, 0)

    dd_bh = res_bh["dd_pct"]
    trough_dt = dd_bh.idxmin()
    peak_dt = res_bh["eq_s"].loc[:trough_dt].idxmax()
    worst_period_str = f"{peak_dt.strftime('%Y.%m')}~{trough_dt.strftime('%Y.%m')}"

    for r_obj in [res_bh, res_m200] + ([res_macro] if res_macro else []):
        w_ret = _seg_ret(r_obj["eq_s"], peak_dt, trough_dt)
        b22_ret = _seg_ret(r_obj["eq_s"], "2022-01-01", "2022-12-31")
        r_obj["worst_ret"] = w_ret if w_ret is not None else r_obj["mdd"]
        r_obj["bear_2022"] = b22_ret
        r_obj["remain_10m"] = round(1000.0 * (1.0 + r_obj["worst_ret"] / 100.0))  # 1,000만원 -> 최악 구간 잔고(만원)
        r_obj["need_recov"] = _recovery_needed(r_obj["worst_ret"])

    # 오늘 기준 방어 상태 시그널
    cur_above_ma = bool(c_eval.iloc[-1] >= ma_eval.iloc[-1])
    if cur_above_ma:
        curr_defense_signal = f"🟢 장기 추세선({ma_win}일선) 상회 · 정상 보유/분할 구간"
    else:
        curr_defense_signal = f"🔴 장기 추세선({ma_win}일선) 하회 · 현금 방어/관망 구간"

    # 하락장 기준 정직한 자동 해석 (실제 최악 폭락기와 2022 하락장에서 얼마나 덜 녹았는지 중심!)
    best_def_name = f"월간 {ma_win}일선 방어"
    best_def_obj = res_m200
    if res_macro and res_macro["worst_ret"] > res_m200["worst_ret"]:
        best_def_name = "월간 매크로 비중방어"
        best_def_obj = res_macro

    saved_worst = round(best_def_obj["worst_ret"] - res_bh["worst_ret"], 1)
    recov_bh_txt = f" (원금 회복에 **+{res_bh['need_recov']:.0f}%** 상승 필요)" if res_bh.get("need_recov") else ""
    recov_def_txt = f" (원금 회복 `+{best_def_obj['need_recov']:.0f}%`)" if best_def_obj.get("need_recov") else ""
    b22_extra = ""
    if res_bh.get("bear_2022") is not None and best_def_obj.get("bear_2022") is not None and res_bh["bear_2022"] < -5.0:
        b22_extra = f" *(2022년 글로벌 하락장: 단순보유 `{res_bh['bear_2022']:+.1f}%` vs {best_def_name} `{best_def_obj['bear_2022']:+.1f}%`)*"

    if saved_worst >= 3.0:
        verdict = (
            f"💥 **하락장 방어 실증 (`{worst_period_str}` 최악 폭락기):** 방어 없이 버텼으면 **`{res_bh['worst_ret']:.1f}%`** 손실{recov_bh_txt}이었지만, "
            f"**{best_def_name}** 적용 시 **`{best_def_obj['worst_ret']:.1f}%`**(**`+{saved_worst:.1f}%p` 손실 방어**{recov_def_txt})로 계좌 붕괴를 막았습니다.{b22_extra}"
        )
    else:
        verdict = (
            f"💥 **하락장 분석 (`{worst_period_str}` 최악 폭락기):** 단순보유 `{res_bh['worst_ret']:.1f}%` vs {best_def_name} `{best_def_obj['worst_ret']:.1f}%`입니다. "
            f"단기 급락 폭이 큰 종목이므로 추세 방어와 함께 **계좌 비중 축소·분할 매수**를 반드시 병행해야 합니다.{b22_extra}"
        )

    chart_cols = {
        "단순 보유 (B&H)": res_bh["eq_pct"],
        f"월간 {ma_win}일선 방어": res_m200["eq_pct"],
    }
    dd_cols = {
        "단순 보유 (B&H)": res_bh["dd_pct"],
        f"월간 {ma_win}일선 방어": res_m200["dd_pct"],
    }
    if has_macro_bt and res_macro is not None:
        chart_cols["월간 매크로 비중방어"] = res_macro["eq_pct"]
        dd_cols["월간 매크로 비중방어"] = res_macro["dd_pct"]

    eq_df = pd.DataFrame(chart_cols).reset_index()
    eq_df = eq_df.rename(columns={eq_df.columns[0]: "날짜"})
    dd_df = pd.DataFrame(dd_cols).reset_index()
    dd_df = dd_df.rename(columns={dd_df.columns[0]: "날짜"})

    def _row_dict(name: str, obj: dict, trades_str: str) -> dict:
        return {
            "전략": name,
            f"최악 하락장 ({worst_period_str})": f"{obj['worst_ret']:+.1f}%",
            "1천만원 최악 잔고": f"{obj['remain_10m']:,}만원",
            "원금회복 필요": f"+{obj['need_recov']:.0f}%" if obj.get("need_recov") else "-",
            "2022 폭락장": f"{obj['bear_2022']:+.1f}%" if obj.get("bear_2022") is not None else "-",
            "5년 누적수익": f"{obj['tot']:+.1f}%",
            "매매 횟수": trades_str,
        }

    summary_rows = [
        _row_dict("단순 보유 (방어 없음)", res_bh, "1회"),
        _row_dict(f"📉 월간 {ma_win}일선 추세 방어", res_m200, f"{res_m200['trades']}회"),
    ]
    if has_macro_bt and res_macro is not None:
        summary_rows.insert(1, _row_dict("🛡️ 월간 매크로 비중 방어 (100~20%)", res_macro, f"{res_macro['trades']}회"))

    # ── 시장 지수(S&P 500 / 코스피) 대비 상대강도(RS) 및 5년 벤치마크 비교 (Jegadeesh-Titman / Antonacci)
    bench_label = bench_name or ("코스피 지수" if is_kr else "S&P 500 지수")
    bench_info: dict = {"ok": False, "name": bench_label}
    if bench_series is not None and not bench_series.empty:
        bs = pd.to_numeric(bench_series, errors="coerce").dropna()
        try:
            bs.index = pd.to_datetime(bs.index).tz_localize(None)
        except Exception:
            pass
        bs_al = bs.reindex(c_eval.index, method="ffill").dropna()
        if len(bs_al) >= 60:
            b_eq = bs_al / float(bs_al.iloc[0])
            b_tot = round((float(b_eq.iloc[-1]) - 1.0) * 100.0, 1)
            b_cagr = round((float(b_eq.iloc[-1]) ** (1.0 / n_yrs) - 1.0) * 100.0, 1)
            b_dd = (b_eq / b_eq.cummax() - 1.0) * 100.0
            b_mdd = round(float(b_dd.min()), 1)
            b_w = _seg_ret(b_eq, peak_dt, trough_dt)
            b_22 = _seg_ret(b_eq, "2022-01-01", "2022-12-31")
            b_worst = b_w if b_w is not None else b_mdd
            b_rem = round(1000.0 * (1.0 + b_worst / 100.0))
            b_rec = _recovery_needed(b_worst)
            # 12M - 1M 상대강도 (종목 12M-1M 수익률 - 지수 12M-1M 수익률)
            rs_12_1 = None
            if len(c_eval) >= 252 and len(bs_al) >= 252:
                st_m12_1 = (float(c_eval.iloc[-22]) / float(c_eval.iloc[-252]) - 1.0) * 100.0
                bm_m12_1 = (float(bs_al.iloc[-22]) / float(bs_al.iloc[-252]) - 1.0) * 100.0
                rs_12_1 = round(st_m12_1 - bm_m12_1, 1)
            alpha_5y = round(res_bh["tot"] - b_tot, 1)
            alpha_cagr = round(res_bh["cagr"] - b_cagr, 1)
            if alpha_cagr >= 2.0 and (rs_12_1 is None or rs_12_1 >= 0):
                rs_badge = f"🟢 시장 주도주 ({bench_label} 대비 연 {alpha_cagr:+.1f}%p 초과)"
            elif alpha_cagr >= 0:
                rs_badge = f"🔵 장기 지수 우위 (최근 12M-1M {rs_12_1:+.1f}%p)" if rs_12_1 is not None else f"🔵 {bench_label} 소폭 우위"
            else:
                rs_badge = f"🟠 지수 대비 열위 ({bench_label}보다 연 {alpha_cagr:+.1f}%p 부진 · ETF 검토)"

            bench_info = {
                "ok": True,
                "name": bench_label,
                "tot": b_tot,
                "cagr": b_cagr,
                "mdd": b_mdd,
                "worst_ret": b_worst,
                "bear_2022": b_22,
                "alpha_5y": alpha_5y,
                "alpha_cagr": alpha_cagr,
                "rs_12_1": rs_12_1,
                "rs_badge": rs_badge,
                "eq_s": b_eq.reindex(c_eval.index, method="ffill").bfill(),
            }
            summary_rows.append({
                "전략": f"📌 비교 기준: {bench_label} ETF",
                f"최악 하락장 ({worst_period_str})": f"{b_worst:+.1f}%",
                "1천만원 최악 잔고": f"{b_rem:,}만원",
                "원금회복 필요": f"+{b_rec:.0f}%" if b_rec else "-",
                "2022 폭락장": f"{b_22:+.1f}%" if b_22 is not None else "-",
                "5년 누적수익": f"{b_tot:+.1f}%",
                "매매 횟수": "1회",
            })
            eq_df[f"비교: {bench_label}"] = ((b_eq.reindex(c_eval.index, method="ffill") - 1.0) * 100.0).values

    return {
        "ok": True,
        "period_label": period_label,
        "worst_period_str": worst_period_str,
        "ma_win": ma_win,
        "years": round(n_yrs, 1),
        "bh": res_bh,
        "m200": res_m200,
        "macro_bt": res_macro,
        "has_macro_bt": has_macro_bt,
        "bench": bench_info,
        "curr_defense_signal": curr_defense_signal,
        "verdict": verdict,
        "summary_df": pd.DataFrame(summary_rows),
        "eq_df": eq_df,
        "dd_df": dd_df,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 6. 내 포트폴리오 진짜 분산 & 상관계수 5년 시뮬레이터 (Markowitz 1952 · Brinson 1986)
#    - 내가 고른 2~5개 종목의 상관계수(착각 분산/몰빵 경보)
#    - 주식 100% vs 주식 70% + 안전자산(금 GLD 15% + 미국채 IEF 15%) vs S&P 500(SPY) 5년 비교
# ─────────────────────────────────────────────────────────────────────────────
def compute_portfolio_simulation(tickers_with_names: list[tuple[str, str]]) -> dict:
    """2~5개 종목의 상관계수 행렬과 5년 월간 리밸런싱 분산 백테스트(안전자산 30% 혼합 비교 포함)"""
    import yfinance as yf

    clean_pairs = []
    seen = set()
    for tk, nm in tickers_with_names:
        t = str(tk or "").strip().upper()
        if t and t not in seen:
            seen.add(t)
            clean_pairs.append((t, str(nm or t).strip()))
    if len(clean_pairs) < 2:
        return {"ok": False, "reason": "최소 2개 이상의 종목이 필요합니다."}

    stock_tks = [t for t, _ in clean_pairs[:5]]
    name_map = {t: nm for t, nm in clean_pairs[:5]}
    all_tks = list(dict.fromkeys(stock_tks + ["GLD", "IEF", "SPY"]))

    try:
        raw = yf.download(all_tks, period="5y", progress=False, auto_adjust=True)
        if not isinstance(raw, pd.DataFrame) or raw.empty:
            return {"ok": False, "reason": "시세 데이터를 불러오지 못했습니다."}
        if isinstance(raw.columns, pd.MultiIndex) and "Close" in raw.columns.get_level_values(0):
            px = raw["Close"].sort_index().ffill()
        elif "Close" in raw.columns:
            px = raw[["Close"]].sort_index().ffill()
        else:
            return {"ok": False, "reason": "종가 컬럼을 찾을 수 없습니다."}
    except Exception:
        return {"ok": False, "reason": "시세 일괄 조회 중 오류가 발생했습니다."}

    avail_stocks = [t for t in stock_tks if t in px.columns and px[t].dropna().shape[0] >= 120]
    if len(avail_stocks) < 2:
        return {"ok": False, "reason": "5년 일봉 데이터가 충분한 종목이 2개 미만입니다."}

    use_cols = list(dict.fromkeys(avail_stocks + [c for c in ("GLD", "IEF", "SPY") if c in px.columns and px[c].dropna().shape[0] >= 120]))
    sub_px = px[use_cols].dropna()
    if len(sub_px) < 120:
        return {"ok": False, "reason": "종목 간 공통 거래 기간이 부족합니다."}
    try:
        sub_px.index = pd.to_datetime(sub_px.index).tz_localize(None)
    except Exception:
        pass

    rets = sub_px.pct_change().dropna()
    n_yrs = max((rets.index[-1] - rets.index[0]).days / 365.25, 0.5)
    period_label = f"{rets.index[0].strftime('%Y-%m')} ~ {rets.index[-1].strftime('%Y-%m')} (약 {n_yrs:.1f}년)"

    # 1) 종목 간 상관계수 분석 (착각 분산 vs 진짜 분산 판별)
    corr_raw = rets[avail_stocks].corr()
    n_st = len(avail_stocks)
    avg_corr = float((corr_raw.values.sum() - n_st) / (n_st * (n_st - 1)))
    disp_names = [name_map.get(t, t) for t in avail_stocks]
    corr_disp = corr_raw.copy()
    corr_disp.index = disp_names
    corr_disp.columns = disp_names
    corr_disp = corr_disp.round(2)

    # 최대 상관계수 쌍(집중 위험) 함께 점검해 '평균의 함정' 방지
    max_corr = -1.0
    max_pair_a, max_pair_b = "", ""
    c_vals = corr_disp.values
    for i in range(n_st):
        for j in range(i + 1, n_st):
            cv = float(c_vals[i, j])
            if cv > max_corr:
                max_corr = cv
                max_pair_a, max_pair_b = disp_names[i], disp_names[j]
    max_pair_str = f"{max_pair_a}↔{max_pair_b}" if max_pair_a else ""

    if avg_corr >= 0.55:
        corr_verdict = f"🚨 착각 분산 경보 (평균 상관계수 {avg_corr:.2f} — 같은 방향으로 함께 떨어지는 사실상 몰빵 구조!)"
    elif max_corr >= 0.65:
        corr_verdict = (
            f"🟡 부분 집중 주의 (평균 상관계수 {avg_corr:.2f} · ⚠️ 최대 동조 쌍: "
            f"{max_pair_str} {max_corr:.2f} — 두 종목은 하락장에 동시 급락 위험)"
        )
    elif avg_corr >= 0.30:
        corr_verdict = f"🟡 보통 분산 (평균 상관계수 {avg_corr:.2f} — 이종 업종 또는 금·미국채 추가 시 방어력 향상)"
    else:
        corr_verdict = f"🟢 우수한 진짜 분산 (평균 상관계수 {avg_corr:.2f} · 최대 쌍 {max_corr:.2f} — 하락장에서 서로 완충 작용 우수)"

    # 2) 월간 리밸런싱 포트폴리오 시뮬레이터
    def _sim_port(cols: list[str], weights: list[float]) -> dict:
        w = np.array(weights, dtype=float)
        w = w / w.sum()
        sr_mat = rets[cols].values
        dates = rets.index
        eq = [1.0]
        cur_w = w.copy()
        for i in range(len(dates)):
            dr = sr_mat[i]
            pr = float(np.dot(cur_w, dr))
            eq.append(eq[-1] * (1.0 + pr))
            cur_w = cur_w * (1.0 + dr)
            s_w = cur_w.sum()
            if s_w > 0:
                cur_w = cur_w / s_w
            if i + 1 < len(dates) and dates[i].month != dates[i + 1].month:
                cur_w = w.copy()
        eq_s = pd.Series(eq[1:], index=dates)
        pr_s = eq_s.pct_change().dropna()
        tot = (float(eq_s.iloc[-1]) - 1.0) * 100.0
        cagr = (float(eq_s.iloc[-1]) ** (1.0 / n_yrs) - 1.0) * 100.0
        dd = (eq_s / eq_s.cummax() - 1.0) * 100.0
        mdd = float(dd.min())
        vol = float(pr_s.std() * np.sqrt(252.0) * 100.0) if pr_s.std() > 0 else 0.0
        sharpe = ((float(pr_s.mean()) * 252.0 - 0.03) / (float(pr_s.std()) * np.sqrt(252.0))) if pr_s.std() > 0 else 0.0
        b22 = eq_s.loc["2022-01-01":"2022-12-31"]
        r22 = round((float(b22.iloc[-1]) / float(b22.iloc[0]) - 1.0) * 100.0, 1) if len(b22) >= 20 else None
        rem10m = round(1000.0 * (1.0 + mdd / 100.0))
        return {
            "tot": round(tot, 1),
            "cagr": round(cagr, 1),
            "mdd": round(mdd, 1),
            "vol": round(vol, 1),
            "sharpe": round(sharpe, 2),
            "bear_2022": r22,
            "remain_10m": rem10m,
            "eq_pct": (eq_s - 1.0) * 100.0,
            "dd_pct": dd,
        }

    p_stocks = _sim_port(avail_stocks, [1.0] * len(avail_stocks))
    has_safe = ("GLD" in sub_px.columns) and ("IEF" in sub_px.columns)
    p_safe = (
        _sim_port(avail_stocks + ["GLD", "IEF"], [0.70 / len(avail_stocks)] * len(avail_stocks) + [0.15, 0.15])
        if has_safe
        else None
    )
    p_spy = _sim_port(["SPY"], [1.0]) if "SPY" in sub_px.columns else None

    rows = [
        {
            "포트폴리오": f"내 선택 종목 ({len(avail_stocks)}개 동일비중 · 주식 100%)",
            "연평균(CAGR)": f"{p_stocks['cagr']:+.1f}%",
            "최대낙폭(MDD)": f"{p_stocks['mdd']:.1f}%",
            "1천만원 최악잔고": f"{p_stocks['remain_10m']:,}만원",
            "2022 폭락장": f"{p_stocks['bear_2022']:+.1f}%" if p_stocks["bear_2022"] is not None else "-",
            "연 변동성": f"{p_stocks['vol']:.1f}%",
            "샤프비율": f"{p_stocks['sharpe']:.2f}",
        }
    ]
    eq_cols = {"내 종목 100%": p_stocks["eq_pct"]}
    dd_cols = {"내 종목 100%": p_stocks["dd_pct"]}

    if p_safe is not None:
        rows.append({
            "포트폴리오": "🛡️ 내 종목 70% + 안전자산(금15%·미국채15%)",
            "연평균(CAGR)": f"{p_safe['cagr']:+.1f}%",
            "최대낙폭(MDD)": f"{p_safe['mdd']:.1f}%",
            "1천만원 최악잔고": f"{p_safe['remain_10m']:,}만원",
            "2022 폭락장": f"{p_safe['bear_2022']:+.1f}%" if p_safe["bear_2022"] is not None else "-",
            "연 변동성": f"{p_safe['vol']:.1f}%",
            "샤프비율": f"{p_safe['sharpe']:.2f}",
        })
        eq_cols["내 종목 70% + 금·국채 30%"] = p_safe["eq_pct"]
        dd_cols["내 종목 70% + 금·국채 30%"] = p_safe["dd_pct"]

    if p_spy is not None:
        rows.append({
            "포트폴리오": "📌 기준: S&P 500 ETF (SPY 단독)",
            "연평균(CAGR)": f"{p_spy['cagr']:+.1f}%",
            "최대낙폭(MDD)": f"{p_spy['mdd']:.1f}%",
            "1천만원 최악잔고": f"{p_spy['remain_10m']:,}만원",
            "2022 폭락장": f"{p_spy['bear_2022']:+.1f}%" if p_spy["bear_2022"] is not None else "-",
            "연 변동성": f"{p_spy['vol']:.1f}%",
            "샤프비율": f"{p_spy['sharpe']:.2f}",
        })
        eq_cols["S&P 500 (SPY)"] = p_spy["eq_pct"]
        dd_cols["S&P 500 (SPY)"] = p_spy["dd_pct"]

    eq_df = pd.DataFrame(eq_cols).reset_index()
    eq_df = eq_df.rename(columns={eq_df.columns[0]: "날짜"})
    dd_df = pd.DataFrame(dd_cols).reset_index()
    dd_df = dd_df.rename(columns={dd_df.columns[0]: "날짜"})

    return {
        "ok": True,
        "period_label": period_label,
        "avg_corr": round(avg_corr, 2),
        "max_corr": round(max_corr, 2),
        "max_pair": max_pair_str,
        "corr_verdict": corr_verdict,
        "corr_df": corr_disp,
        "summary_df": pd.DataFrame(rows),
        "p_stocks": p_stocks,
        "p_safe": p_safe,
        "p_spy": p_spy,
        "eq_df": eq_df,
        "dd_df": dd_df,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 7. 초보자용 1,000만 원 손실 확률 · 본전 회복 기간 · 분할 매수 실전 시뮬레이션
#    - 실제 과거 모든 진입일 롤링 실측 (1년·3년 손실 확률, 1년 내 -20%↑ 급락 확률)
#    - 최악 고점 진입 시 본전 회복까지 걸린 최장 물림 기간 (개월 / 미회복 경보)
#    - 1,000회 연속 블록 부트스트랩 (20거래일 블록으로 폭락장 연속성 보존)
#    - 한 번에 몰빵 vs 6개월 분할 매수 vs 매크로·200일선 방어 vs 지수 ETF 동일 기준 비교
# ─────────────────────────────────────────────────────────────────────────────
def _calc_underwater_duration(eq_s: pd.Series) -> tuple[float, bool, str]:
    """고점 대비 본전 회복까지 걸린 최장 물림 기간(개월), 현재 미회복 여부, 구간 문자열"""
    s = pd.to_numeric(eq_s, errors="coerce").dropna()
    if len(s) < 5:
        return 0.0, False, "-"
    cummax = s.cummax()
    is_under = s < (cummax * 0.999)
    max_days = 0
    best_start = None
    best_end = None
    cur_start = None
    still_under = False

    idx = s.index
    for i, dt in enumerate(idx):
        if bool(is_under.iloc[i]):
            if cur_start is None:
                cur_start = idx[max(i - 1, 0)]
            days = (dt - cur_start).days
            if days > max_days:
                max_days = days
                best_start = cur_start
                best_end = dt
                still_under = (i == len(idx) - 1)
        else:
            if cur_start is not None:
                days = (dt - cur_start).days
                if days > max_days:
                    max_days = days
                    best_start = cur_start
                    best_end = dt
                    still_under = False
                cur_start = None

    cur_peak_dt = s.idxmax()
    if float(s.iloc[-1]) < float(s.max()) * 0.999:
        cur_days = (idx[-1] - cur_peak_dt).days
        if cur_days >= max_days:
            max_days = cur_days
            best_start = cur_peak_dt
            best_end = idx[-1]
            still_under = True

    months = round(max_days / 30.44, 1)
    if best_start is not None and best_end is not None and max_days >= 15:
        p_str = f"{best_start.strftime('%Y.%m')}~{'현재 미회복' if still_under else best_end.strftime('%Y.%m')}"
    else:
        p_str = "-"
    return months, still_under, p_str


def _rolling_equity_stats(eq_s: pd.Series, horizon_days: int = 252) -> dict:
    """임의 전략 자산곡선(eq_s) 기준: 실제 1년 롤링 손실확률 · 1년 내 -20% 급락확률 · 최악 1년 잔고 · 최장 물림기간"""
    s = pd.to_numeric(eq_s, errors="coerce").dropna()
    uw_m, uw_unrec, uw_str = _calc_underwater_duration(s)
    arr = s.values.astype(float)
    n = len(arr)
    if n < horizon_days + 10:
        dd_min = float((s / s.cummax() - 1.0).min()) if len(s) >= 2 else 0.0
        return {
            "has_rolling": False,
            "loss_1y": None,
            "drop20_1y": None,
            "worst_10m": round(1000.0 * (1.0 + dd_min)),
            "uw_months": uw_m,
            "uw_unrec": uw_unrec,
            "uw_str": uw_str,
        }

    finals, mins = [], []
    step = 5 if n > 400 else 2
    for t in range(0, n - horizon_days, step):
        seg = arr[t:t + horizon_days + 1]
        if seg[0] <= 0:
            continue
        path = (seg / seg[0]) * 1000.0
        finals.append(path[-1])
        mins.append(float(np.min(path)))

    f_arr = np.array(finals, dtype=float)
    m_arr = np.array(mins, dtype=float)
    # 전체 구간 최악 낙폭 기준 1,000만원 잔고도 함께 계산(장기 하락장 포함)
    full_dd_min = float((s / s.cummax() - 1.0).min())
    worst_10m_full = round(1000.0 * (1.0 + full_dd_min))
    return {
        "has_rolling": True,
        "loss_1y": round(float(np.mean(f_arr < 1000.0) * 100.0), 1),
        "drop20_1y": round(float(np.mean(m_arr <= 800.0) * 100.0), 1),
        "worst_10m": min(round(float(np.min(m_arr))), worst_10m_full),
        "worst_1y_10m": round(float(np.min(m_arr))),
        "p10_1y": round(float(np.percentile(f_arr, 10))),
        "p50_1y": round(float(np.percentile(f_arr, 50))),
        "uw_months": uw_m,
        "uw_unrec": uw_unrec,
        "uw_str": uw_str,
    }


def _rolling_6m_dca_stats(closes: pd.Series, horizon_days: int = 252) -> dict:
    """1,000만 원을 6개월간 매월 1/6씩 나눠 투자했을 때의 실제 과거 롤링 방어력 실측"""
    s = pd.to_numeric(closes, errors="coerce").dropna()
    arr = s.values.astype(float)
    n = len(arr)
    if n < horizon_days + 10:
        return {"has_rolling": False}

    cash_d = (1.0 + 0.025) ** (1.0 / 252.0) - 1.0  # 미투입 현금 보수적 파킹금리 연 2.5%
    step_days = (0, 21, 42, 63, 84, 105)
    finals, mins = [], []
    step = 5 if n > 400 else 2
    for t in range(0, n - horizon_days, step):
        seg = arr[t:t + horizon_days + 1]
        if seg[0] <= 0:
            continue
        cash = 1000.0
        shares = 0.0
        tranche = 1000.0 / 6.0
        min_v = 1000.0
        for d in range(len(seg)):
            if d > 0:
                cash *= (1.0 + cash_d)
            if d in step_days:
                buy_amt = min(tranche, cash)
                shares += buy_amt / seg[d]
                cash -= buy_amt
            cur_v = cash + shares * seg[d]
            if cur_v < min_v:
                min_v = cur_v
        finals.append(cash + shares * seg[-1])
        mins.append(min_v)

    f_arr = np.array(finals, dtype=float)
    m_arr = np.array(mins, dtype=float)
    return {
        "has_rolling": True,
        "loss_1y": round(float(np.mean(f_arr < 1000.0) * 100.0), 1),
        "drop20_1y": round(float(np.mean(m_arr <= 800.0) * 100.0), 1),
        "worst_10m": round(float(np.min(m_arr))),
        "p10_1y": round(float(np.percentile(f_arr, 10))),
        "p50_1y": round(float(np.percentile(f_arr, 50))),
    }


def _block_bootstrap_1y(daily_rets: np.ndarray, n_sims: int = 1000, block_len: int = 20, horizon: int = 252) -> dict:
    """20거래일(약 1개월) 연속 블록 부트스트랩 1,000회 — 폭락장 연속성을 보존한 1년 후 예상 잔고 분포"""
    n = len(daily_rets)
    if n < block_len + 15:
        return {"ok": False}
    rng = np.random.default_rng(42)
    n_blocks = int(np.ceil(horizon / block_len))
    starts = rng.integers(0, n - block_len + 1, size=(n_sims, n_blocks))
    offsets = np.arange(block_len)
    idx_mat = starts[:, :, None] + offsets[None, None, :]
    sim_rets = daily_rets[idx_mat].reshape(n_sims, -1)[:, :horizon]
    paths = np.cumprod(1.0 + sim_rets, axis=1)
    finals = paths[:, -1] * 1000.0
    mins = np.min(paths, axis=1) * 1000.0
    return {
        "ok": True,
        "n_sims": n_sims,
        "p10": round(float(np.percentile(finals, 10))),
        "p50": round(float(np.percentile(finals, 50))),
        "p90": round(float(np.percentile(finals, 90))),
        "loss_prob": round(float(np.mean(finals < 1000.0) * 100.0), 1),
        "drop20_prob": round(float(np.mean(mins <= 800.0) * 100.0), 1),
        "worst10_intra": round(float(np.percentile(mins, 10))),
    }


def compute_beginner_risk_simulation(
    hist_long: pd.DataFrame,
    stock_bt: dict | None = None,
) -> dict:
    """
    초보자 눈높이 1,000만 원 실전 시뮬레이션:
    - 과거 모든 1년/3년 롤링 구간 실측 + 1,000회 블록 부트스트랩
    - 한 번에 몰빵 vs 6개월 분할 매수 vs 매크로 비중조절 vs 추세선 방어 vs 지수 ETF 동일 비교
    """
    if hist_long is None or hist_long.empty or "Close" not in hist_long.columns:
        return {"ok": False}

    closes = pd.to_numeric(hist_long["Close"], errors="coerce").dropna()
    if len(closes) < 80:
        return {"ok": False}
    try:
        closes.index = pd.to_datetime(closes.index).tz_localize(None)
    except Exception:
        closes.index = pd.to_datetime(closes.index)
    closes = closes[~closes.index.duplicated(keep="last")].sort_index()

    # 최근 5년(최대 ~1,260거래일) 기준 + 3년 롤링은 전체 보유기간(최대 6년) 활용
    c5 = closes.tail(1260)
    rets5 = c5.pct_change().dropna()
    if len(rets5) < 40:
        return {"ok": False}

    n_yrs = max((c5.index[-1] - c5.index[0]).days / 365.25, 0.3)

    # 1) 단순 보유(몰빵) & 6개월 분할 매수 실제 롤링 실측
    bh_eq_use = stock_bt["bh"]["eq_s"] if (stock_bt and stock_bt.get("ok")) else (c5 / float(c5.iloc[0]))
    ls_stats = _rolling_equity_stats(bh_eq_use, horizon_days=252)
    dca_stats = _rolling_6m_dca_stats(c5, horizon_days=252)
    bs = _block_bootstrap_1y(rets5.values.astype(float), n_sims=1000, block_len=20, horizon=252)

    # 3년 장기 보유 시 실제 손실 확률 (데이터가 3년+ 존재할 때)
    loss_3y_pct = None
    if len(closes) >= 780:
        r3y = closes.pct_change(756).dropna()
        if len(r3y) >= 20:
            loss_3y_pct = round(float((r3y < 0).mean() * 100.0), 1)

    # 1년 손실 확률 / -20% 급락 확률 대표값 (롤링 실측 우선, 데이터 1년 미만이면 부트스트랩 보완)
    loss_1y_pct = ls_stats["loss_1y"] if ls_stats["has_rolling"] else (bs["loss_prob"] if bs.get("ok") else None)
    drop20_ls_pct = ls_stats["drop20_1y"] if ls_stats["has_rolling"] else (bs["drop20_prob"] if bs.get("ok") else None)
    drop20_dca_pct = dca_stats["drop20_1y"] if dca_stats.get("has_rolling") else None

    def _fmt_uw(m: float, unrec: bool) -> str:
        if m <= 0.5:
            return "거의 없음"
        base = f"최대 {m:.0f}개월" if m < 24 else f"최대 {m / 12.0:.1f}년({m:.0f}개월)"
        return f"🚨 {base} (아직 미회복)" if unrec else base

    def _fmt_pct(v) -> str:
        return f"{v:.1f}%" if v is not None else "데이터 부족"

    # 2) 초보자용 통합 비교표 생성 (전문용어 제로!)
    sim_rows = []
    # ① 한 번에 몰빵
    sim_rows.append({
        "투자 방법 (1,000만 원 기준)": "① 한 번에 몰빵 (방어 없음)",
        "1년 뒤 손실 확률": _fmt_pct(loss_1y_pct),
        "1년 내 -20%↑ 폭락 확률": _fmt_pct(drop20_ls_pct),
        "최악 폭락 시 남은 돈": f"{ls_stats['worst_10m']:,}만 원",
        "본전 회복 걸린 기간": _fmt_uw(ls_stats["uw_months"], ls_stats["uw_unrec"]),
    })

    # ② 6개월 분할 매수 (매달 1/6씩)
    if dca_stats.get("has_rolling"):
        sim_rows.append({
            "투자 방법 (1,000만 원 기준)": "② 6개월 분할 매수 (매달 167만 원씩)",
            "1년 뒤 손실 확률": _fmt_pct(dca_stats["loss_1y"]),
            "1년 내 -20%↑ 폭락 확률": _fmt_pct(dca_stats["drop20_1y"]),
            "최악 폭락 시 남은 돈": f"{dca_stats['worst_10m']:,}만 원",
            "본전 회복 걸린 기간": "분할 진입으로 고점 물림 완화",
        })

    # ③ 매크로 신호 비중 조절 (100~20%)
    macro_stats = None
    if stock_bt and stock_bt.get("ok") and stock_bt.get("has_macro_bt") and stock_bt.get("macro_bt"):
        macro_stats = _rolling_equity_stats(stock_bt["macro_bt"]["eq_s"], horizon_days=252)
        sim_rows.append({
            "투자 방법 (1,000만 원 기준)": "③ 시장 위험할 때 현금 대피 (매크로 방어)",
            "1년 뒤 손실 확률": _fmt_pct(macro_stats["loss_1y"]),
            "1년 내 -20%↑ 폭락 확률": _fmt_pct(macro_stats["drop20_1y"]),
            "최악 폭락 시 남은 돈": f"{macro_stats['worst_10m']:,}만 원",
            "본전 회복 걸린 기간": _fmt_uw(macro_stats["uw_months"], macro_stats["uw_unrec"]),
        })

    # ④ 장기 추세선(200일선) 방어
    m200_stats = None
    if stock_bt and stock_bt.get("ok") and stock_bt.get("m200"):
        m200_stats = _rolling_equity_stats(stock_bt["m200"]["eq_s"], horizon_days=252)
        sim_rows.append({
            "투자 방법 (1,000만 원 기준)": "④ 하락 추세(장기선 이탈) 시 현금 대피",
            "1년 뒤 손실 확률": _fmt_pct(m200_stats["loss_1y"]),
            "1년 내 -20%↑ 폭락 확률": _fmt_pct(m200_stats["drop20_1y"]),
            "최악 폭락 시 남은 돈": f"{m200_stats['worst_10m']:,}만 원",
            "본전 회복 걸린 기간": _fmt_uw(m200_stats["uw_months"], m200_stats["uw_unrec"]),
        })

    # ⑤ 안전 대안: 지수 ETF
    bench_stats = None
    if stock_bt and stock_bt.get("ok") and stock_bt.get("bench", {}).get("ok") and stock_bt["bench"].get("eq_s") is not None:
        bm = stock_bt["bench"]
        bench_stats = _rolling_equity_stats(bm["eq_s"], horizon_days=252)
        sim_rows.append({
            "투자 방법 (1,000만 원 기준)": f"📌 비교: {bm['name']} ETF만 샀다면",
            "1년 뒤 손실 확률": _fmt_pct(bench_stats["loss_1y"]),
            "1년 내 -20%↑ 폭락 확률": _fmt_pct(bench_stats["drop20_1y"]),
            "최악 폭락 시 남은 돈": f"{bench_stats['worst_10m']:,}만 원",
            "본전 회복 걸린 기간": _fmt_uw(bench_stats["uw_months"], bench_stats["uw_unrec"]),
        })

    # 3) 초보자 쉬운 요약 결론 (돈과 확률로 직관 번역!)
    takeaways = []
    if drop20_ls_pct is not None:
        if drop20_ls_pct >= 40.0:
            risk_word = "매우 거칠어 초보자가 버티기 힘든 종목"
        elif drop20_ls_pct >= 20.0:
            risk_word = "흔들림이 꽤 커서 몰빵하면 위험한 종목"
        else:
            risk_word = "상대적으로 흔들림이 완만한 편인 종목"
        takeaways.append(
            f"1,000만 원을 한 번에 넣으면 1년 안에 `-20%` 이상 큰 폭락을 겪을 확률이 **{drop20_ls_pct:.1f}%** — **{risk_word}**입니다."
        )

    if dca_stats.get("has_rolling") and drop20_ls_pct is not None and drop20_dca_pct is not None:
        diff_d20 = round(drop20_ls_pct - drop20_dca_pct, 1)
        diff_bal = dca_stats["worst_10m"] - ls_stats["worst_10m"]
        if diff_d20 >= 2.0 or diff_bal >= 20:
            takeaways.append(
                f"**6개월 분할 매수** 전략을 쓰면 `-20%` 급락 확률이 **{drop20_ls_pct:.1f}% → {drop20_dca_pct:.1f}%** (`-{max(diff_d20, 0):.1f}%p`)로 줄고, "
                f"최악 시점 잔고도 **{ls_stats['worst_10m']:,}만 원 → {dca_stats['worst_10m']:,}만 원**으로 지켰습니다."
            )

    if ls_stats["uw_unrec"] and ls_stats["uw_months"] >= 18:
        takeaways.append(
            f"🚨 **장기 물림 경보:** 과거 고점 이후 **{ls_stats['uw_months']:.0f}개월째 본전을 회복하지 못했습니다.** "
            "'많이 떨어졌으니 싸다'는 이유만으로 물타기하면 위험합니다."
        )
    elif ls_stats["uw_months"] >= 12:
        takeaways.append(
            f"⏳ 과거 최악의 날 물렸을 때 본전 찾는 데 **최대 {ls_stats['uw_months']:.0f}개월** 걸렸습니다. 최소 **{max(2, int(np.ceil(ls_stats['uw_months'] / 12.0)))}년 이상 안 쓸 여유자금**으로만 접근하세요."
        )

    if bs.get("ok"):
        takeaways.append(
            f"🎲 **1,000회 모의 시뮬레이션(1년 뒤 1,000만 원):** 운 나쁜 하위 10% **`{bs['p10']:,}만 원`** · 보통(중간) **`{bs['p50']:,}만 원`** · 운 좋은 상위 10% **`{bs['p90']:,}만 원`**"
        )

    return {
        "ok": True,
        "years": round(n_yrs, 1),
        "loss_1y_pct": loss_1y_pct,
        "loss_3y_pct": loss_3y_pct,
        "drop20_ls_pct": drop20_ls_pct,
        "drop20_dca_pct": drop20_dca_pct,
        "worst_10m_ls": ls_stats["worst_10m"],
        "worst_10m_dca": dca_stats.get("worst_10m"),
        "uw_months": ls_stats["uw_months"],
        "uw_unrec": ls_stats["uw_unrec"],
        "uw_str": ls_stats["uw_str"],
        "bootstrap": bs,
        "sim_df": pd.DataFrame(sim_rows),
        "takeaways": takeaways,
    }
