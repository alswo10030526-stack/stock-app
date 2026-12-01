from __future__ import annotations

import json
import math
import re
import urllib.request

import numpy as np
import pandas as pd
import yfinance as yf

NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
}


def _safe_float(v) -> float | None:
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
        s = str(v).replace(",", "").replace("+", "").replace("%", "").strip()
        if not s or s in ("-", "N/A", "nan", "None"):
            return None
        f = float(s)
        return f if math.isfinite(f) else None
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 1. 매크로 선행지표 "시장 날씨" (미국 10년물 금리 · VIX · 원/달러 · 크레딧 HYG/IEF)
# ─────────────────────────────────────────────────────────────────────────────
def _yf_last_and_change(symbol: str, period: str = "1mo") -> tuple[float | None, float | None]:
    try:
        h = yf.Ticker(symbol).history(period=period)
        if isinstance(h, pd.DataFrame) and not h.empty and "Close" in h.columns:
            closes = h["Close"].dropna()
            if len(closes) >= 2:
                last_v = float(closes.iloc[-1])
                first_v = float(closes.iloc[0])
                chg_pct = ((last_v - first_v) / abs(first_v) * 100.0) if first_v != 0 else None
                return last_v, chg_pct
            if len(closes) == 1:
                return float(closes.iloc[-1]), None
    except Exception:
        pass
    return None, None


def _naver_usdkrw_fallback() -> float | None:
    try:
        url = "https://m.stock.naver.com/front-api/marketIndex/productDetail?category=exchange&reutersCode=FX_USDKRW"
        req = urllib.request.Request(url, headers=NAVER_HEADERS)
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        val = (d.get("result") or {}).get("calcPrice") or (d.get("result") or {}).get("closePrice")
        return _safe_float(val)
    except Exception:
        return None


def _naver_foreign_1m_chg(reuters_code: str) -> float | None:
    from datetime import datetime, timedelta
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=35)
    candidates = [reuters_code] if "." in reuters_code else [
        reuters_code,
        f"{reuters_code}.O",
        f"{reuters_code}.K",
        f"{reuters_code}.N",
        f"{reuters_code}.A",
    ]
    for code in candidates:
        try:
            url = (
                f"https://api.stock.naver.com/chart/foreign/item/{code}/day"
                f"?startDateTime={start_dt.strftime('%Y%m%d')}0000&endDateTime={end_dt.strftime('%Y%m%d')}0000"
            )
            req = urllib.request.Request(url, headers=NAVER_HEADERS)
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                bars = json.loads(resp.read().decode("utf-8"))
            if isinstance(bars, list) and len(bars) >= 2:
                c0 = _safe_float(bars[0].get("closePrice"))
                c1 = _safe_float(bars[-1].get("closePrice"))
                if c0 and c1 and c0 > 0:
                    return (c1 / c0 - 1.0) * 100.0
        except Exception:
            continue
    return None


def fetch_macro_weather() -> dict:
    """글로벌 매크로 선행지표 4종 수집 + 시장 환경(날씨) 판정 (Yahoo + 네이버 클라우드 폴백)"""
    us10y, us10y_chg = _yf_last_and_change("^TNX", "1mo")
    vix, vix_chg = _yf_last_and_change("^VIX", "1mo")
    usdkrw, fx_chg = _yf_last_and_change("KRW=X", "1mo")
    if usdkrw is None:
        usdkrw = _naver_usdkrw_fallback()

    credit_chg = None
    try:
        hyg = yf.Ticker("HYG").history(period="1mo")["Close"].dropna()
        ief = yf.Ticker("IEF").history(period="1mo")["Close"].dropna()
        common = hyg.index.intersection(ief.index)
        if len(common) >= 2:
            ratio = hyg.loc[common] / ief.loc[common]
            credit_chg = (float(ratio.iloc[-1]) / float(ratio.iloc[0]) - 1.0) * 100.0
    except Exception:
        pass
    if credit_chg is None:
        hyg_c = _naver_foreign_1m_chg("HYG")
        ief_c = _naver_foreign_1m_chg("IEF")
        if hyg_c is not None and ief_c is not None:
            credit_chg = hyg_c - ief_c

    risk_flags = 0
    if us10y is not None and us10y >= 4.7:
        risk_flags += 1
    if vix is not None and vix >= 25.0:
        risk_flags += 1
    if usdkrw is not None and usdkrw >= 1420.0:
        risk_flags += 1
    if credit_chg is not None and credit_chg <= -1.5:
        risk_flags += 1

    if vix is not None and vix >= 30.0:
        regime = "🌪️ 극단적 공포장 (역발상 분할매수 관찰)"
        regime_desc = "VIX가 30을 넘어 공포 심리가 극대화된 구간입니다. 현금 비중을 유지하며 초우량주 분할 접근이 유리합니다."
    elif risk_flags >= 2:
        regime = "🟠 매크로 경계 장세 (리스크 방어 우선)"
        regime_desc = "고금리·고환율 또는 신용 위축 신호가 겹쳐 있습니다. 부채가 적고 현금흐름이 강한 방어주 비중을 높여야 합니다."
    elif risk_flags == 1:
        regime = "🌤️ 중립 · 선별 장세"
        regime_desc = "일부 거시 변수의 압박이 있으나 시장 전체 충격 단계는 아닙니다. 실적 상향 주도주 중심 선별 대응이 적합합니다."
    else:
        regime = "☀️ 매크로 우호적 장세"
        regime_desc = "금리·변동성·크레딧 지표가 안정권입니다. 성장성과 수익성이 검증된 우량주 보유에 우호적인 환경입니다."

    return {
        "us10y": us10y,
        "us10y_chg": us10y_chg,
        "vix": vix,
        "vix_chg": vix_chg,
        "usdkrw": usdkrw,
        "fx_chg": fx_chg,
        "credit_chg": credit_chg,
        "regime": regime,
        "regime_desc": regime_desc,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. 기술적 선행 타이밍 (RSI 14일 · 200일선 · 거래량 급증) + Beta 직접 계산 폴백
# ─────────────────────────────────────────────────────────────────────────────
def compute_technical_signals(hist_1y: pd.DataFrame) -> dict:
    if hist_1y is None or hist_1y.empty or "Close" not in hist_1y.columns:
        return {"ok": False}

    df = hist_1y.copy()
    closes = pd.to_numeric(df["Close"], errors="coerce").dropna()
    if len(closes) < 20:
        return {"ok": False}

    price = float(closes.iloc[-1])
    ma20 = float(closes.rolling(20).mean().iloc[-1])
    ma60 = float(closes.rolling(60).mean().iloc[-1]) if len(closes) >= 60 else None
    ma200 = float(closes.rolling(200).mean().iloc[-1]) if len(closes) >= 180 else None

    # 14일 RSI (Wilder EMA)
    delta = closes.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi_series = 100.0 - (100.0 / (1.0 + rs))
    rsi_val = float(rsi_series.iloc[-1]) if pd.notna(rsi_series.iloc[-1]) else 50.0

    # 거래량 비율 (최근 5일 평균 / 20일 평균)
    vol_ratio = None
    if "Volume" in df.columns:
        vols = pd.to_numeric(df["Volume"], errors="coerce").dropna()
        if len(vols) >= 20 and float(vols.tail(20).mean()) > 0:
            vol_ratio = float(vols.tail(5).mean()) / float(vols.tail(20).mean())

    dist_ma200 = ((price - ma200) / ma200 * 100.0) if (ma200 and ma200 > 0) else None
    dist_ma20 = ((price - ma20) / ma20 * 100.0) if ma20 > 0 else None

    if rsi_val >= 72:
        rsi_badge = "🔴 단기 과매수 (추격 주의)"
    elif rsi_val >= 60:
        rsi_badge = "🟢 강세 모멘텀 구간"
    elif rsi_val <= 30:
        rsi_badge = "🟢 단기 과매도 (역발상 관찰)"
    elif rsi_val <= 40:
        rsi_badge = "🟡 눌림목 · 약세 구간"
    else:
        rsi_badge = "⚪ 중립 구간"

    if ma200 is not None:
        if price > ma200 and (ma60 is None or ma60 > ma200):
            trend_badge = "📈 장기 상승 추세 (200일선 상회)"
        elif price > ma200:
            trend_badge = "↗️ 반등 시도 (200일선 돌파)"
        elif price < ma200 and (ma60 is not None and ma60 < ma200):
            trend_badge = "📉 장기 하락 추세 (200일선 하회)"
        else:
            trend_badge = "⚖️ 200일선 부근 방향성 탐색"
    else:
        trend_badge = "📈 단기 상승 우위" if price >= ma20 else "📉 단기 조정 구간"

    # 종합 타이밍 요약
    if rsi_val >= 72:
        timing_summary = "단기 과열(RSI 72↑) 구간으로 일괄 추격 매수보다 눌림목 분할 접근이 안전합니다."
    elif rsi_val <= 32 and (dist_ma200 is None or dist_ma200 > -25):
        timing_summary = "단기 과매도(RSI 32↓) 구간으로 펀더멘털이 탄탄하다면 분할 매집을 검토할 구간입니다."
    elif ma200 is not None and price > ma200 and 45 <= rsi_val <= 65:
        timing_summary = "장기 상승 추세(200일선 위)를 유지하면서도 과열되지 않은 건강한 추세 구간입니다."
    elif ma200 is not None and price < ma200:
        timing_summary = "200일선 아래 약세 구간입니다. 실적 추정치 반등과 수급 전환 확인 후 접근이 유리합니다."
    else:
        timing_summary = "단기 과열·침체 신호가 없는 중립 구간으로 기업 가치와 실적 추세 중심으로 판단하세요."

    return {
        "ok": True,
        "rsi": round(rsi_val, 1),
        "rsi_badge": rsi_badge,
        "ma20": ma20,
        "ma60": ma60,
        "ma200": ma200,
        "dist_ma20": round(dist_ma20, 1) if dist_ma20 is not None else None,
        "dist_ma200": round(dist_ma200, 1) if dist_ma200 is not None else None,
        "vol_ratio": round(vol_ratio, 2) if vol_ratio is not None else None,
        "trend_badge": trend_badge,
        "timing_summary": timing_summary,
    }


def estimate_beta_from_history(hist_1y: pd.DataFrame, is_kr: bool) -> float | None:
    """Yahoo info['beta'] 누락 시 1년 일봉 수익률과 지수(KOSPI / S&P500)로 베타 직접 산출"""
    if hist_1y is None or hist_1y.empty or "Close" not in hist_1y.columns or len(hist_1y) < 40:
        return None
    try:
        bench_sym = "^KS11" if is_kr else "^GSPC"
        bh = yf.Ticker(bench_sym).history(period="1y")
        if bh is None or bh.empty or "Close" not in bh.columns:
            return None
        s_ret = pd.to_numeric(hist_1y["Close"], errors="coerce").pct_change().dropna()
        b_ret = pd.to_numeric(bh["Close"], errors="coerce").pct_change().dropna()
        s_ret.index = pd.to_datetime(s_ret.index).tz_localize(None).normalize()
        b_ret.index = pd.to_datetime(b_ret.index).tz_localize(None).normalize()
        joined = pd.concat([s_ret.rename("s"), b_ret.rename("b")], axis=1).dropna()
        if len(joined) < 30:
            return None
        var_b = float(joined["b"].var())
        if var_b <= 0:
            return None
        beta = float(joined["s"].cov(joined["b"]) / var_b)
        return round(beta, 2) if (-3.0 < beta < 6.0) else None
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 3. 애널리스트 EPS 추정치 변화 (EPS Revision — 월가 최강 선행지표)
# ─────────────────────────────────────────────────────────────────────────────
def analyze_eps_revisions(
    eps_trend_df: pd.DataFrame | None,
    eps_rev_df: pd.DataFrame | None,
    broker_targets_df: pd.DataFrame | None = None,
    price: float | None = None,
) -> dict:
    rows = []
    chg_90d_0y = None
    chg_30d_0y = None
    up30_tot = 0
    down30_tot = 0

    period_map = {"0q": "이번 분기(0Q)", "+1q": "다음 분기(+1Q)", "0y": "올해(0Y)", "+1y": "내년(+1Y)"}

    if eps_trend_df is not None and isinstance(eps_trend_df, pd.DataFrame) and not eps_trend_df.empty:
        for idx, r in eps_trend_df.iterrows():
            pkey = str(idx).strip().lower()
            cur = _safe_float(r.get("current"))
            d7 = _safe_float(r.get("7daysAgo"))
            d30 = _safe_float(r.get("30daysAgo"))
            d90 = _safe_float(r.get("90daysAgo"))
            if cur is None:
                continue
            chg30 = ((cur - d30) / abs(d30) * 100.0) if (d30 is not None and d30 != 0) else None
            chg90 = ((cur - d90) / abs(d90) * 100.0) if (d90 is not None and d90 != 0) else None
            if pkey == "0y":
                chg_30d_0y = chg30
                chg_90d_0y = chg90
            rows.append({
                "기간": period_map.get(pkey, pkey),
                "90일 전": round(d90, 2) if d90 is not None else None,
                "30일 전": round(d30, 2) if d30 is not None else None,
                "7일 전": round(d7, 2) if d7 is not None else None,
                "현재 추정 EPS": round(cur, 2),
                "30일 변화": f"{chg30:+.1f}%" if chg30 is not None else "-",
                "90일 변화": f"{chg90:+.1f}%" if chg90 is not None else "-",
            })

    if eps_rev_df is not None and isinstance(eps_rev_df, pd.DataFrame) and not eps_rev_df.empty:
        for idx, r in eps_rev_df.iterrows():
            pkey = str(idx).strip().lower()
            if pkey in ("0y", "+1y"):
                u = _safe_float(r.get("upLast30days")) or 0
                d = _safe_float(r.get("downLast30days")) or 0
                up30_tot += int(u)
                down30_tot += int(d)

    if rows:
        score_sig = 0
        if chg_90d_0y is not None:
            if chg_90d_0y >= 3.0: score_sig += 2
            elif chg_90d_0y >= 1.2: score_sig += 1
            elif chg_90d_0y <= -3.0: score_sig -= 2
            elif chg_90d_0y <= -1.2: score_sig -= 1

        tot_rev30 = up30_tot + down30_tot
        if tot_rev30 >= 5:
            up_ratio = up30_tot / tot_rev30
            if up_ratio >= 0.65:
                score_sig += 2
            elif up_ratio <= 0.35:
                score_sig -= 2
        elif up30_tot > down30_tot and up30_tot >= 2:
            score_sig += 1
        elif down30_tot > up30_tot and down30_tot >= 2:
            score_sig -= 1

        if score_sig >= 2:
            verdict = "📈 실적 추정치 상향 추세 (강한 선행 호재)"
            desc = f"애널리스트들이 올해·내년 예상 EPS를 높여 잡고 있습니다 (최근 30일 상향 {up30_tot}건 vs 하향 {down30_tot}건)."
        elif score_sig <= -2:
            verdict = "📉 실적 추정치 하향 추세 (선행 경계)"
            desc = f"애널리스트들이 실적 눈높이를 낮추고 있습니다 (최근 30일 상향 {up30_tot}건 vs 하향 {down30_tot}건)."
        else:
            verdict = "➡️ 실적 추정치 보합 · 유지"
            desc = f"최근 실적 추정치 변동이 크지 않습니다 (최근 30일 상향 {up30_tot}건 vs 하향 {down30_tot}건)."

        return {
            "ok": True,
            "mode": "eps",
            "verdict": verdict,
            "desc": desc,
            "chg_30d_0y": chg_30d_0y,
            "chg_90d_0y": chg_90d_0y,
            "up30": up30_tot,
            "down30": down30_tot,
            "df": pd.DataFrame(rows),
        }

    # 폴백: 국내/해외 증권사 목표가 괴리율 기반 선행 분위기
    if broker_targets_df is not None and not broker_targets_df.empty and price and price > 0:
        valid = broker_targets_df["목표주가_숫자"].dropna() if "목표주가_숫자" in broker_targets_df.columns else pd.Series(dtype=float)
        if not valid.empty:
            above_cnt = int((valid > price).sum())
            avg_up = (float(valid.mean()) - price) / price * 100.0
            verdict = "📈 증권사 목표가 우호적" if avg_up >= 15 else ("➡️ 증권사 목표가 중립" if avg_up >= 0 else "📉 현재가가 목표가 상회(부담)")
            desc = f"최근 리포트 {len(valid)}개사 중 {above_cnt}개사가 현재가 이상 목표가를 제시했습니다 (평균 괴리 {avg_up:+.1f}%)."
            return {"ok": True, "mode": "broker_fallback", "verdict": verdict, "desc": desc, "df": pd.DataFrame()}

    return {"ok": False, "verdict": "⚪ 추정치 변화 데이터 없음", "desc": "무료 API에서 EPS 추정치 변동 이력을 제공하지 않습니다.", "df": pd.DataFrame()}


# ─────────────────────────────────────────────────────────────────────────────
# 4. 재고자산 & 분기 마진 변화율 조기경보 (실적 꺾임 선행 탐지)
# ─────────────────────────────────────────────────────────────────────────────
def _extract_row_series(df: pd.DataFrame, names: list[str]) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    imap = {str(i).strip().lower(): i for i in df.index}
    for nm in names:
        key = nm.strip().lower()
        if key in imap:
            raw = df.loc[imap[key]]
            if isinstance(raw, pd.DataFrame):
                raw = raw.iloc[0]
            rec = {}
            for col in sorted(raw.index, key=lambda c: str(c)[:10]):
                v = pd.to_numeric(raw[col], errors="coerce")
                if pd.notna(v):
                    rec[str(col)[:10]] = float(v)
            return pd.Series(rec, dtype=float)
    return pd.Series(dtype=float)


def analyze_inventory_and_margin_alert(
    q_fin: pd.DataFrame, q_bs: pd.DataFrame, fin: pd.DataFrame, bs: pd.DataFrame
) -> dict:
    """분기 매출총이익률·영업이익률 추세 및 재고 증가율 vs 매출 증가율 선행 경보"""
    q_rev = _extract_row_series(q_fin, ["Total Revenue", "Operating Revenue", "Revenue"])
    q_gp = _extract_row_series(q_fin, ["Gross Profit"])
    q_op = _extract_row_series(q_fin, ["Operating Income", "EBIT"])
    q_inv = _extract_row_series(q_bs, ["Inventory", "Inventories"])

    # 분기 마진 변화 (최근 분기 vs 직전 분기)
    gpm_curr, gpm_prev, gpm_diff = None, None, None
    opm_curr, opm_prev, opm_diff = None, None, None
    q_dates = sorted(set(q_rev.index) & (set(q_gp.index) | set(q_op.index)))
    if len(q_dates) >= 2:
        d_cur, d_prv = q_dates[-1], q_dates[-2]
        if q_rev.get(d_cur, 0) > 0 and q_rev.get(d_prv, 0) > 0:
            if d_cur in q_gp.index and d_prv in q_gp.index:
                gpm_curr = q_gp[d_cur] / q_rev[d_cur] * 100.0
                gpm_prev = q_gp[d_prv] / q_rev[d_prv] * 100.0
                gpm_diff = gpm_curr - gpm_prev
            if d_cur in q_op.index and d_prv in q_op.index:
                opm_curr = q_op[d_cur] / q_rev[d_cur] * 100.0
                opm_prev = q_op[d_prv] / q_rev[d_prv] * 100.0
                opm_diff = opm_curr - opm_prev

    # 재고 증가율 vs 매출 증가율 (분기 우선, 없으면 연간)
    inv_yoy, rev_yoy_cmp = None, None
    if len(q_inv) >= 2 and len(q_rev) >= 2:
        idx_prev = -5 if len(q_inv) >= 5 else -2
        if q_inv.iloc[idx_prev] > 0:
            inv_yoy = (q_inv.iloc[-1] - q_inv.iloc[idx_prev]) / q_inv.iloc[idx_prev] * 100.0
        r_prev_idx = -5 if len(q_rev) >= 5 else -2
        if q_rev.iloc[r_prev_idx] > 0:
            rev_yoy_cmp = (q_rev.iloc[-1] - q_rev.iloc[r_prev_idx]) / q_rev.iloc[r_prev_idx] * 100.0
    else:
        a_inv = _extract_row_series(bs, ["Inventory", "Inventories"])
        a_rev = _extract_row_series(fin, ["Total Revenue", "Operating Revenue", "Revenue"])
        if len(a_inv) >= 2 and len(a_rev) >= 2 and a_inv.iloc[-2] > 0 and a_rev.iloc[-2] > 0:
            inv_yoy = (a_inv.iloc[-1] - a_inv.iloc[-2]) / a_inv.iloc[-2] * 100.0
            rev_yoy_cmp = (a_rev.iloc[-1] - a_rev.iloc[-2]) / a_rev.iloc[-2] * 100.0

    margin_badge = "⚪ 분기 마진 데이터 부족"
    if gpm_diff is not None:
        if gpm_diff >= 1.0:
            margin_badge = f"🟢 분기 매출총이익률 확대 ({gpm_diff:+.1f}%p QoQ)"
        elif gpm_diff <= -1.5:
            margin_badge = f"🔴 분기 매출총이익률 축소 경보 ({gpm_diff:+.1f}%p QoQ)"
        else:
            margin_badge = f"🟡 분기 매출총이익률 안정 ({gpm_diff:+.1f}%p QoQ)"
    elif opm_diff is not None:
        if opm_diff >= 1.0:
            margin_badge = f"🟢 분기 영업이익률 확대 ({opm_diff:+.1f}%p QoQ)"
        elif opm_diff <= -1.5:
            margin_badge = f"🔴 분기 영업이익률 축소 경보 ({opm_diff:+.1f}%p QoQ)"
        else:
            margin_badge = f"🟡 분기 영업이익률 안정 ({opm_diff:+.1f}%p QoQ)"

    inv_badge = "⚪ 재고 항목 없음 (서비스·플랫폼·금융 업종)"
    inv_gap = None
    if inv_yoy is not None and rev_yoy_cmp is not None:
        inv_gap = inv_yoy - rev_yoy_cmp
        if inv_gap >= 15.0 and inv_yoy > 10.0:
            inv_badge = f"🔴 재고 누적 경보 (재고 {inv_yoy:+.1f}% vs 매출 {rev_yoy_cmp:+.1f}%)"
        elif inv_gap >= 5.0 and inv_yoy > 5.0:
            inv_badge = f"🟠 재고 소폭 증가 관찰 (재고 {inv_yoy:+.1f}% vs 매출 {rev_yoy_cmp:+.1f}%)"
        else:
            inv_badge = f"🟢 재고 회전 건전 (재고 {inv_yoy:+.1f}% vs 매출 {rev_yoy_cmp:+.1f}%)"

    return {
        "ok": (gpm_diff is not None or opm_diff is not None or inv_yoy is not None),
        "gpm_curr": gpm_curr,
        "gpm_diff": gpm_diff,
        "opm_curr": opm_curr,
        "opm_diff": opm_diff,
        "inv_yoy": inv_yoy,
        "rev_yoy_cmp": rev_yoy_cmp,
        "inv_gap": inv_gap,
        "margin_badge": margin_badge,
        "inv_badge": inv_badge,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 5. 스마트머니 수급 (국내 외국인·기관 15거래일 / 미국 내부자 매매)
# ─────────────────────────────────────────────────────────────────────────────
def fetch_kr_supply_trend(code6: str) -> dict:
    """국내 종목 최근 15거래일 외국인·기관 순매수 추이 (네이버 공식 무료 API)"""
    items = []
    for url in (
        f"https://m.stock.naver.com/api/stock/{code6}/trend?pageSize=15&page=1",
        f"https://m.stock.naver.com/api/stock/{code6}/integration",
    ):
        try:
            req = urllib.request.Request(url, headers=NAVER_HEADERS)
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and data:
                items = data
                break
            if isinstance(data, dict) and data.get("dealTrendInfos"):
                items = data["dealTrendInfos"]
                break
        except Exception:
            continue

    if not items:
        return {"ok": False, "df": pd.DataFrame()}

    rows = []
    for it in items[:15]:
        dt_raw = str(it.get("bizdate") or "")
        dt_fmt = f"{dt_raw[:4]}-{dt_raw[4:6]}-{dt_raw[6:8]}" if len(dt_raw) == 8 else dt_raw
        f_buy = _safe_float(it.get("foreignerPureBuyQuant"))
        o_buy = _safe_float(it.get("organPureBuyQuant"))
        f_hold = _safe_float(it.get("foreignerHoldRatio"))
        rows.append({
            "날짜": dt_fmt,
            "외국인(주)": int(f_buy) if f_buy is not None else 0,
            "기관(주)": int(o_buy) if o_buy is not None else 0,
            "외국인 보유율(%)": f_hold,
        })

    df = pd.DataFrame(rows).sort_values("날짜").reset_index(drop=True)
    f_sum = int(df["외국인(주)"].sum())
    o_sum = int(df["기관(주)"].sum())
    f_5d = int(df["외국인(주)"].tail(5).sum())
    o_5d = int(df["기관(주)"].tail(5).sum())

    if f_5d > 0 and o_5d > 0:
        verdict = "🟢 외국인 · 기관 쌍끌이 매수 (강한 수급 선행)"
    elif f_5d > 0:
        verdict = "🔵 외국인 순매수 우위"
    elif o_5d > 0:
        verdict = "🔵 기관 순매수 우위"
    elif f_5d < 0 and o_5d < 0:
        verdict = "🔴 외국인 · 기관 동반 매도 (수급 경계)"
    else:
        verdict = "⚪ 수급 혼조 · 중립"

    return {
        "ok": True,
        "days": len(df),
        "foreign_sum": f_sum,
        "organ_sum": o_sum,
        "foreign_5d": f_5d,
        "organ_5d": o_5d,
        "verdict": verdict,
        "df": df,
    }


def parse_us_insider_activity(ins_df: pd.DataFrame | None) -> dict:
    """미국 종목 내부자(CEO·임원) 최근 매수/매도 내역 분석"""
    if ins_df is None or not isinstance(ins_df, pd.DataFrame) or ins_df.empty:
        return {"ok": False, "df": pd.DataFrame()}

    rows = []
    buy_cnt, sell_cnt = 0, 0
    for _, r in ins_df.head(15).iterrows():
        txt = str(r.get("Text") or r.get("Transaction") or "").strip()
        txt_l = txt.lower()
        if "purchase" in txt_l or "buy" in txt_l:
            kind = "🟢 매수 (Buy)"
            buy_cnt += 1
        elif "sale" in txt_l or "sell" in txt_l:
            kind = "🔴 매도 (Sale)"
            sell_cnt += 1
        else:
            kind = "⚪ 부여/기타"
        dt_val = r.get("Start Date")
        dt_str = str(dt_val)[:10] if pd.notna(dt_val) else "-"
        val = _safe_float(r.get("Value"))
        sh = _safe_float(r.get("Shares"))
        rows.append({
            "날짜": dt_str,
            "임원": str(r.get("Insider") or "-"),
            "직책": str(r.get("Position") or "-"),
            "구분": kind,
            "주식수": f"{int(sh):,}" if sh else "-",
            "금액(USD)": f"${val:,.0f}" if (val and val > 0) else "-",
        })

    if buy_cnt >= 2 and buy_cnt >= sell_cnt:
        verdict = f"🟢 내부자 직접 매수 신호 (매수 {buy_cnt}건 / 매도 {sell_cnt}건)"
    elif buy_cnt >= 1:
        verdict = f"🔵 내부자 매수 포착 (매수 {buy_cnt}건 / 매도 {sell_cnt}건)"
    elif sell_cnt >= 5:
        verdict = f"🟠 임원 매도 집중 (매수 0건 / 매도 {sell_cnt}건 — 스톡옵션 행사 여부 확인)"
    else:
        verdict = f"⚪ 특이 내부자 매수 없음 (매수 {buy_cnt}건 / 매도 {sell_cnt}건)"

    return {"ok": True, "buy_cnt": buy_cnt, "sell_cnt": sell_cnt, "verdict": verdict, "df": pd.DataFrame(rows[:10])}


# ─────────────────────────────────────────────────────────────────────────────
# 6. 자체 적정주가 (멀티플 밴드 + 간이 5년 FCF DCF) & 안전마진(%)
# ─────────────────────────────────────────────────────────────────────────────
def compute_fair_value_band(
    metrics: dict, info: dict, forecast: dict | None = None, sector: str = "", industry: str = ""
) -> dict:
    """업종별 특성을 반영한 멀티플·배당할인(DDM)·5년 FCF DCF 내재가치 범위 및 안전마진(%) 산출"""
    price = metrics.get("price")
    mcap = metrics.get("mcap")
    ccy = metrics.get("currency") or "USD"
    same_ccy = metrics.get("same_ccy", True)

    if not price or price <= 0:
        return {"ok": False}

    si = f"{sector} {industry}".lower()
    is_reit = any(k in si for k in ("reit", "real estate", "리츠", "부동산"))
    is_bank = any(k in si for k in ("bank", "financial", "insurance", "금융", "은행", "보험", "증권"))
    gm_ref = metrics.get("ttm_gm") or metrics.get("avg_gm") or 0.0
    pe_chk = metrics.get("pe")
    fpe_chk = metrics.get("f_pe")
    # 메모리·파운드리·전자하드웨어·완성차·조선·철강 등 경기민감 사이클주 구분
    # (반도체/전자하드웨어라도 시장이 저PER(trailing<12 또는 forward<8)로 평가하는 사이클 피크 구간은 사이클주 배수 적용)
    is_semi_cyclical = any(k in si for k in ("semiconductor", "consumer electronics", "electronic", "반도체", "전자")) and (
        gm_ref < 58.0
        or (pe_chk is not None and 0 < float(pe_chk) < 12.0)
        or (fpe_chk is not None and 0 < float(fpe_chk) < 8.0)
    )
    is_cyclical = (
        any(k in si for k in ("auto", "steel", "ship", "chemical", "oil", "energy", "자동차", "조선", "철강", "화학", "정유"))
        or is_semi_cyclical
    )
    is_mature_def = any(k in si for k in ("tobacco", "utilities", "telecom", "consumer defensive", "담배", "통신", "유틸리티"))

    shares = None
    if mcap and price > 0:
        shares = float(mcap) / float(price)
    elif info.get("sharesOutstanding"):
        shares = float(info["sharesOutstanding"])

    estimates: list[tuple[str, float, float, float]] = []

    # ── 모델 1: 업종별 보정 수익가치(PER) 또는 리츠 배당할인(DDM) ────────────
    if is_reit:
        div_y = metrics.get("div_yield_pct")
        if div_y and div_y > 0.5:
            dps = price * (float(div_y) / 100.0)
            # 리츠 배당할인모형(DDM): 요구수익률 8.5%, 배당성장률 3.0% 기준 (보수 9.2%, 낙관 7.8%)
            ddm_low = dps * 1.03 / (0.092 - 0.03)
            ddm_mid = dps * 1.03 / (0.085 - 0.03)
            ddm_high = dps * 1.03 / (0.078 - 0.03)
            estimates.append(("리츠 배당할인모형 (DDM · 요구수익 8.5%)", ddm_low, ddm_mid, ddm_high))
    else:
        pe = metrics.get("pe")
        f_pe = metrics.get("f_pe")
        # 사이클주·초고성장주의 단일 피크 Forward EPS 과대평가 방지를 위해 TTM·Forward 보수 블렌딩
        eps_ttm = (price / float(pe)) if (pe and pe > 0) else None
        eps_fwd = (price / float(f_pe)) if (f_pe and f_pe > 0) else None
        if is_cyclical and eps_ttm and eps_fwd:
            eps_base = min(eps_fwd, 0.55 * eps_ttm + 0.45 * eps_fwd)
        elif eps_ttm and eps_fwd and eps_fwd > eps_ttm * 1.45:
            eps_base = 0.40 * eps_ttm + 0.60 * eps_fwd
        else:
            eps_base = eps_fwd or eps_ttm
        if not eps_base and same_ccy and metrics.get("ttm_ni") and shares and shares > 0 and metrics["ttm_ni"] > 0:
            eps_base = float(metrics["ttm_ni"]) / shares

        if eps_base and eps_base > 0:
            roe = metrics.get("ttm_roe") or metrics.get("avg_roe") or 12.0
            g = metrics.get("rev_cagr") or metrics.get("rev_yoy") or 6.0
            if forecast and forecast.get("ok") and forecast["rev_trend"].get("cagr") is not None:
                g = forecast["rev_trend"]["cagr"]

            if is_bank:
                lo_cap, hi_cap, base_pe = 6.0, 10.5, 7.5
            elif is_cyclical:
                lo_cap, hi_cap, base_pe = 6.5, 11.5, 8.5
            elif is_mature_def:
                lo_cap, hi_cap, base_pe = 9.0, 16.5, 12.0
            else:
                lo_cap, hi_cap, base_pe = 11.0, 25.0, 14.0

            fair_pe_mid = base_pe + max(min(float(g) * 0.35, 8.0), -3.0) + max(min((float(roe) - 10.0) * 0.2, 4.0), -2.0)
            fair_pe_mid = max(min(fair_pe_mid, hi_cap), lo_cap)
            estimates.append((
                f"업종보정 적정 PER ({fair_pe_mid:.1f}배 기준)",
                eps_base * (fair_pe_mid * 0.85),
                eps_base * fair_pe_mid,
                eps_base * (fair_pe_mid * 1.15),
            ))

    # ── 모델 2: 간이 5년 FCF DCF 내재가치 ─────────────────────────────────────
    ttm_fcf = metrics.get("ttm_fcf")
    if same_ccy and ttm_fcf and ttm_fcf > 0 and shares and shares > 0 and not is_bank:
        fcf_per_share = float(ttm_fcf) / shares
        g_raw = 6.0
        if forecast and forecast.get("ok") and forecast["rev_trend"].get("cagr") is not None:
            g_raw = forecast["rev_trend"]["cagr"]
        elif metrics.get("rev_cagr") is not None:
            g_raw = metrics["rev_cagr"]
        if is_reit:
            # 리츠는 유상증자·M&A로 총매출이 커져도 주당 AFFO/배당 성장률은 연 2~4.5% 수준
            max_g = 0.045
        elif is_cyclical:
            max_g = 0.08
        elif is_mature_def:
            max_g = 0.10
        else:
            max_g = 0.20
        g5 = max(min(float(g_raw) / 100.0, max_g), 0.0)

        beta = metrics.get("beta") or 1.0
        wacc = max(min(0.045 + float(beta) * 0.048, 0.115), 0.080)
        tg = 0.025

        def _dcf_val(disc: float, gr: float) -> float:
            pv = 0.0
            cf = fcf_per_share
            for yr in range(1, 6):
                cf = cf * (1.0 + gr * (0.92 ** (yr - 1)))
                pv += cf / ((1.0 + disc) ** yr)
            tv = (cf * (1.0 + tg)) / max(disc - tg, 0.03)
            pv += tv / ((1.0 + disc) ** 5)
            return pv

        dcf_low = _dcf_val(wacc + 0.012, max(g5 * 0.8, 0.0))
        dcf_mid = _dcf_val(wacc, g5)
        dcf_high = _dcf_val(max(wacc - 0.01, 0.072), min(g5 * 1.15, max_g + 0.03))
        if dcf_mid > 0:
            estimates.append((
                f"5년 FCF DCF (할인율 {wacc*100:.1f}%, 성장 {g5*100:.1f}%)",
                dcf_low,
                dcf_mid,
                dcf_high,
            ))

    # ── 모델 3: 은행/가치주용 자산가치 적정 PBR (ROE/10 기준) ─────────────────
    pbr = metrics.get("pbr")
    roe_v = metrics.get("ttm_roe") or metrics.get("avg_roe")
    if pbr and pbr > 0 and roe_v and roe_v > 0 and (is_bank or not estimates):
        bps = price / float(pbr)
        fair_pbr = max(min(float(roe_v) / 10.0, 2.5 if is_bank else 4.0), 0.5)
        estimates.append((
            f"자산가치 적정 PBR ({fair_pbr:.2f}배 기준)",
            bps * fair_pbr * 0.85,
            bps * fair_pbr,
            bps * fair_pbr * 1.15,
        ))

    if not estimates:
        return {"ok": False}

    # 모델 간 괴리가 2.2배 이상이면 극단치 왜곡 방지를 위해 기하평균으로 보수적 통합
    mids = [e[2] for e in estimates if e[2] > 0]
    divergence_note = ""
    if len(mids) >= 2 and (max(mids) / min(mids)) >= 2.2:
        low_v = math.exp(sum(math.log(max(e[1], 1e-6)) for e in estimates) / len(estimates))
        mid_v = math.exp(sum(math.log(max(e[2], 1e-6)) for e in estimates) / len(estimates))
        high_v = math.exp(sum(math.log(max(e[3], 1e-6)) for e in estimates) / len(estimates))
        divergence_note = "※ 수익가치 모델과 현금흐름(DCF) 모델 간 괴리가 커 극단치 왜곡 방지를 위해 기하평균으로 보수 조정했습니다."
    else:
        low_v = sum(e[1] for e in estimates) / len(estimates)
        mid_v = sum(e[2] for e in estimates) / len(estimates)
        high_v = sum(e[3] for e in estimates) / len(estimates)

    margin_pct = (mid_v - price) / price * 100.0
    if margin_pct >= 20.0:
        verdict = f"🟢 저평가 구간 (추정 상승여력 {margin_pct:+.1f}%)"
    elif margin_pct >= 5.0:
        verdict = f"🔵 소폭 저평가 · 합리적 가격 ({margin_pct:+.1f}%)"
    elif margin_pct >= -12.0:
        verdict = f"🟡 적정가치 부근 ({margin_pct:+.1f}%)"
    else:
        verdict = f"🔴 고평가 프리미엄 구간 ({margin_pct:+.1f}%)"

    return {
        "ok": True,
        "currency": ccy,
        "low": low_v,
        "mid": mid_v,
        "high": high_v,
        "margin_pct": round(margin_pct, 1),
        "verdict": verdict,
        "divergence_note": divergence_note,
        "models": estimates,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 7. 업종 특성 안내 배지 & 상단 '5초 핵심 요약 진단' 생성기
# ─────────────────────────────────────────────────────────────────────────────
def detect_sector_characteristics(sector: str, industry: str) -> dict | None:
    s = f"{sector} {industry}".lower()
    if any(k in s for k in ("bank", "financial", "insurance", "은행", "금융", "보험", "증권")):
        return {
            "badge": "🏦 금융·은행 업종 특성 안내",
            "note": "금융업은 예수금·채권이 부채로 잡혀 차입금비율·유동비율·매출총이익률 점수가 구조적으로 낮게 나올 수 있습니다. PBR·ROE·배당수익률 위주로 해석하세요.",
        }
    if any(k in s for k in ("reit", "real estate", "리츠", "부동산")):
        return {
            "badge": "🏢 리츠(REITs) 업종 특성 안내",
            "note": "리츠는 부동산 매입 차입금과 감가상각 특성상 일반 PER·부채비율이 높게 표시됩니다. 배당수익률, FCF(AFFO) 지속성, 이자보상배율을 핵심으로 보세요.",
        }
    if any(k in s for k in ("auto", "semiconductor", "steel", "ship", "chemical", "energy", "반도체", "자동차", "조선", "화학", "철강")):
        return {
            "badge": "⚙️ 사이클·제조 업종 특성 안내",
            "note": "업황 사이클에 따라 이익과 PER이 크게 출렁입니다. '3~4년 평균 기준' 채점과 재고·분기 마진 선행지표를 함께 확인하세요.",
        }
    if any(k in s for k in ("biotech", "drug", "pharma", "바이오", "제약")):
        return {
            "badge": "🧬 바이오·제약 업종 특성 안내",
            "note": "R&D 투자 비중이 큰 업종입니다. 순현금 보유 여력과 파이프라인 매출 성장, 현금흐름 지속성을 함께 점검하세요.",
        }
    return None


def build_5sec_summary(
    display_name: str,
    metrics: dict,
    all_results: list[dict],
    forecast: dict,
    tech: dict,
    fair_val: dict,
    eps_rev: dict,
) -> dict:
    avg_score = sum(r["score"] for r in all_results) / len(all_results) if all_results else 0.0
    risks = [r["risk_score"] for r in all_results if r.get("risk_score") is not None]
    avg_risk = sum(risks) / len(risks) if risks else None

    strengths: list[str] = []
    cautions: list[str] = []

    if avg_score >= 70:
        strengths.append(f"24인 전문가 종합 평균 **{avg_score:.1f}점**으로 최상위권 우량 체력")
    elif avg_score < 45:
        cautions.append(f"24인 전문가 종합 평균 **{avg_score:.1f}점**으로 다수 기준 미달")

    if avg_risk is not None:
        if avg_risk >= 70:
            strengths.append(f"🛡️ 리스크 방어 평균 **{avg_risk:.1f}점** — 고금리·하락장 내성 우수")
        elif avg_risk < 45:
            cautions.append(f"🛡️ 리스크 방어 평균 **{avg_risk:.1f}점** — 부채·현금흐름·변동성 점검 필요")

    if forecast.get("ok"):
        r_dir = forecast["rev_trend"].get("direction")
        if r_dir in ("strong_up", "up"):
            strengths.append(f"향후 3년 매출 **{forecast['rev_trend']['label']}**")
        elif r_dir == "down":
            cautions.append(f"향후 3년 매출 **{forecast['rev_trend']['label']}**")

    if eps_rev.get("ok") and eps_rev.get("mode") == "eps":
        if "상향" in eps_rev["verdict"]:
            strengths.append("선행지표 **애널리스트 EPS 추정치 상향 추세**")
        elif "하향" in eps_rev["verdict"]:
            cautions.append("선행지표 **애널리스트 EPS 추정치 하향 추세**")

    if fair_val.get("ok"):
        mp = fair_val["margin_pct"]
        if mp >= 15:
            strengths.append(f"자체 적정가 대비 **{mp:+.1f}% 저평가(안전마진 확보)**")
        elif mp <= -15:
            cautions.append(f"자체 적정가 대비 **{mp:+.1f}% 고평가 프리미엄 구간**")

    if tech.get("ok"):
        if tech["rsi"] >= 72:
            cautions.append(f"단기 **RSI {tech['rsi']} 과매수 구간** (분할 접근 권장)")
        elif tech["rsi"] <= 32:
            strengths.append(f"단기 **RSI {tech['rsi']} 과매도 눌림목** 구간")

    if metrics.get("ttm_roic") and metrics["ttm_roic"] >= 18 and len(strengths) < 2:
        strengths.append(f"높은 투하자본수익률(**ROIC {metrics['ttm_roic']:.1f}%**)")
    if metrics.get("dte_debt") and metrics["dte_debt"] >= 150 and len(cautions) < 2:
        cautions.append(f"높은 차입금비율(**Debt/Equity {metrics['dte_debt']:.1f}%**)")

    if not strengths:
        strengths.append("뚜렷한 초우량 지표보다는 중립적 펀더멘털 구간")
    if not cautions:
        cautions.append("치명적인 재무·밸류 경보 항목이 적고 전반적으로 균형 잡힌 상태")

    # 한 줄 종합 결론
    if avg_score >= 68 and (not fair_val.get("ok") or fair_val["margin_pct"] >= 0):
        headline = f"**{display_name}**은(는) 펀더멘털 체력과 가격 매력도가 함께 뒷받침되는 **핵심 관심 우량 구간**입니다."
    elif avg_score >= 68 and fair_val.get("ok") and fair_val["margin_pct"] < -12:
        headline = f"**{display_name}**은(는) 기업 체력은 최상급이나 현재가는 프리미엄이 반영되어 **조정 시 분할 매수 전략**이 유리합니다."
    elif avg_score >= 50:
        headline = f"**{display_name}**은(는) 강점과 리스크가 공존하는 **선별 관찰 구간**입니다. 선행지표(수급·EPS 변화) 추이를 함께 확인하세요."
    else:
        headline = f"**{display_name}**은(는) 다수 대가·리스크 기준에서 보수적 경고가 떠 있어 **실적 턴어라운드 확인 후 접근**이 안전합니다."

    return {
        "avg_score": round(avg_score, 1),
        "avg_risk": round(avg_risk, 1) if avg_risk is not None else None,
        "strengths": strengths[:3],
        "cautions": cautions[:3],
        "headline": headline,
    }
