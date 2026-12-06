from __future__ import annotations

import pandas as pd


def _is_valid_num(v) -> bool:
    return v is not None and not pd.isna(v)


def _fmt_w(w: float) -> str:
    if w <= 0:
        return "0%"
    if abs(w - round(w)) < 1e-6:
        return f"{int(round(w))}%"
    return f"{w:.1f}%"


def _fmt_px(v: float | None, ccy: str) -> str:
    if not _is_valid_num(v):
        return "-"
    val = float(v)
    if ccy == "KRW":
        return f"{val:,.0f}원"
    if ccy == "USD":
        return f"${val:,.2f}"
    if ccy == "JPY":
        return f"¥{val:,.0f}"
    return f"{val:,.2f} {ccy}"


def build_buy_decision(
    display_name: str,
    metrics: dict,
    all_results: list[dict],
    moat: dict,
    forecast: dict,
    tech: dict,
    fair_val: dict,
    eps_rev: dict,
    inv_margin_alert: dict,
    kr_supply: dict,
    us_insiders: dict,
    quant_f: dict,
    quant_z: dict,
    quant_p: dict,
    quant_mf: dict,
    macro: dict | None = None,
    target_mean: float | None = None,
    sector: str = "",
    industry: str = "",
    pead_info: dict | None = None,
) -> dict:
    """
    개인투자자 자본 보호 최우선(Capital Preservation First) 5대 관문 매수 의사결정 엔진.
    - 5대 관문(체력 · 미래선행 · 가격매력 · 타이밍/수급 · 변동성/리스크) 독립 판정
    - 치명적 결격 사유(Hard Red Flags) 발생 시 매수 적합 판정 원천 차단
    - 업종 특수성(리츠·은행·사이클 반도체) 보정 반영
    - 신호 충돌 자동 해석 + ATR/변동성 기반 분할매수·비중·손절 실행 플랜 산출
    """
    ccy = metrics.get("currency") or "USD"
    price = float(metrics["price"]) if _is_valid_num(metrics.get("price")) else None
    si = f"{sector} {industry}".lower()
    is_reit = any(k in si for k in ("reit", "real estate", "리츠", "부동산"))
    is_bank = any(k in si for k in ("bank", "financial", "insurance", "금융", "은행", "보험", "증권"))
    gm_ref = metrics.get("ttm_gm") or metrics.get("avg_gm") or 0.0
    pe_v = metrics.get("pe")
    fpe_v = metrics.get("f_pe")
    is_cyclical = any(
        k in si for k in ("auto", "steel", "ship", "chemical", "oil", "energy", "자동차", "조선", "철강", "화학", "정유")
    ) or (
        any(k in si for k in ("semiconductor", "반도체"))
        and (gm_ref < 58.0 or (_is_valid_num(pe_v) and 0 < float(pe_v) < 12.0) or (_is_valid_num(fpe_v) and 0 < float(fpe_v) < 8.0))
    )

    avg_score = sum(r["score"] for r in all_results) / len(all_results) if all_results else 0.0
    risks = [r["risk_score"] for r in all_results if r.get("risk_score") is not None]
    avg_risk = sum(risks) / len(risks) if risks else None

    f_ok = bool(quant_f and quant_f.get("ok") and (quant_f.get("valid_cnt") or 0) >= 5)
    f_score_v = quant_f.get("score") if f_ok else None
    f_valid_v = quant_f.get("valid_cnt") if f_ok else 0
    f_ratio = (float(f_score_v) / float(f_valid_v)) if (f_ok and f_valid_v > 0) else None

    z_ok = bool(quant_z and quant_z.get("ok") and _is_valid_num(quant_z.get("z")))
    z_val = float(quant_z["z"]) if z_ok else None

    ttm_op = metrics.get("ttm_op")
    ttm_ni = metrics.get("ttm_ni")
    loss_making = (
        not is_bank
        and _is_valid_num(ttm_op)
        and _is_valid_num(ttm_ni)
        and float(ttm_op) < 0
        and float(ttm_ni) < 0
    )

    # ── 0. 치명적 결격 사유 (Hard Red Flags) 탐지 ─────────────────────────────
    hard_red_flags: list[str] = []
    # 순현금(현금 > 총차입금, net_debt_ebitda <= 0) 기업은 제조업식 Altman Z-Score가 낮게 나와도 실제 파산 위험이 아니므로 오경보 차단
    nd_ebitda = metrics.get("net_debt_ebitda")
    net_cash_r = metrics.get("net_cash_ratio")
    is_net_cash = (
        (_is_valid_num(nd_ebitda) and float(nd_ebitda) <= 0.0)
        or (_is_valid_num(net_cash_r) and float(net_cash_r) > 0.0)
    )
    z_false_alarm = bool(z_ok and z_val < 1.81 and is_net_cash and (not f_ok or f_score_v >= 6))
    if z_ok and z_val < 1.81 and not z_false_alarm:
        hard_red_flags.append(f"🚨 알트만 Z-Score `{z_val:.2f}` (1.81 미만 · 파산/재무부실 경보 구간)")
    if f_ok and f_valid_v >= 6 and f_score_v <= 2:
        hard_red_flags.append(f"🚨 피오트로스키 F-Score `{f_score_v}/{f_valid_v}점` (수익성·재무건전성 심각 악화)")
    if loss_making:
        hard_red_flags.append("🚨 최근 12개월(TTM) 영업적자 · 당기순손실 동시 발생 (흑자전환 확인 전 투자 위험)")

    rev_dir = forecast["rev_trend"].get("direction") if (forecast and forecast.get("ok")) else "unknown"
    op_dir = forecast["op_trend"].get("direction") if (forecast and forecast.get("ok")) else "unknown"
    eps_is_up = bool(eps_rev and eps_rev.get("ok") and eps_rev.get("mode") == "eps" and "상향" in eps_rev.get("verdict", ""))
    eps_is_down = bool(eps_rev and eps_rev.get("ok") and eps_rev.get("mode") == "eps" and "하향" in eps_rev.get("verdict", ""))

    if eps_is_down and (rev_dir == "down" or op_dir == "down"):
        hard_red_flags.append("🚨 애널리스트 EPS 추정치 하향 + 향후 3년 실적 역성장 전망 (펀더멘털 훼손 진행 중)")

    # ── 1. 관문 ①: 기업 체력 · 재무 안전성 (Quality & Safety) ────────────────
    sector_adjust_note = ""
    if is_reit:
        div_y = float(metrics["div_yield_pct"]) if _is_valid_num(metrics.get("div_yield_pct")) else 0.0
        opm_v = float(metrics["ttm_opm"]) if _is_valid_num(metrics.get("ttm_opm")) else 0.0
        pts_reit = 0.0
        pts_reit += 30.0 if div_y >= 4.0 else (20.0 if div_y >= 2.5 else 5.0)
        pts_reit += 25.0 if opm_v >= 35.0 else (15.0 if opm_v >= 20.0 else 5.0)
        pts_reit += (f_ratio * 25.0) if f_ratio is not None else 12.5
        pts_reit += (avg_risk * 0.20) if avg_risk is not None else 10.0
        g1_score = round(pts_reit, 1)
        sector_adjust_note = "리츠(REIT) 업종 특성상 일반 24인 점수 대신 배당수익률·영업이익률·F-Score·리스크 방어 기준으로 보정 평가했습니다."
        if loss_making or (f_ok and f_score_v <= 2) or g1_score < 45:
            g1_st, g1_lbl = "fail", "🔴 체력 미달"
        elif g1_score >= 65 and div_y >= 3.0:
            g1_st, g1_lbl = "pass", "🟢 우량 리츠"
        else:
            g1_st, g1_lbl = "caution", "🟡 보통 · 선별"
        g1_ev = f"배당 {div_y:.1f}% · OPM {opm_v:.1f}% · F-Score {f_score_v}/{f_valid_v}" if f_ok else f"배당 {div_y:.1f}% · OPM {opm_v:.1f}%"
    elif is_bank:
        roe_v = metrics.get("ttm_roe") if _is_valid_num(metrics.get("ttm_roe")) else metrics.get("avg_roe")
        roe_f = float(roe_v) if _is_valid_num(roe_v) else 0.0
        moat_s = float(moat.get("score") or 0)
        pts_bank = 0.0
        pts_bank += 35.0 if roe_f >= 10.0 else (24.0 if roe_f >= 7.5 else (12.0 if roe_f >= 5.0 else 0.0))
        pts_bank += (f_ratio * 30.0) if f_ratio is not None else 15.0
        pts_bank += moat_s * 0.20
        pts_bank += (avg_risk * 0.15) if avg_risk is not None else 7.5
        g1_score = round(pts_bank, 1)
        sector_adjust_note = "금융·은행업은 GPM·ROIC 항목이 없어 24인 평균이 낮게 산출되므로 ROE·F-Score·금융 해자 기준으로 보정 평가했습니다."
        if roe_f <= 0 or (f_ok and f_score_v <= 2) or g1_score < 45:
            g1_st, g1_lbl = "fail", "🔴 체력 미달"
        elif g1_score >= 65 and roe_f >= 8.0:
            g1_st, g1_lbl = "pass", "🟢 우량 금융"
        else:
            g1_st, g1_lbl = "caution", "🟡 보통 · 선별"
        g1_ev = f"ROE {roe_f:.1f}% · 금융해자 {int(moat_s)}점 · F-Score {f_score_v}/{f_valid_v}" if f_ok else f"ROE {roe_f:.1f}% · 금융해자 {int(moat_s)}점"
    else:
        comp_parts = [(avg_score, 0.45)]
        if avg_risk is not None:
            comp_parts.append((avg_risk, 0.30))
        if f_ratio is not None:
            comp_parts.append((f_ratio * 100.0, 0.25))
        w_sum = sum(w for _, w in comp_parts)
        g1_score = round(sum(v * w for v, w in comp_parts) / w_sum, 1) if w_sum > 0 else round(avg_score, 1)
        if hard_red_flags and any(k in "".join(hard_red_flags) for k in ("Z-Score", "F-Score", "영업적자")):
            g1_st, g1_lbl = "fail", "🔴 재무 경고"
        elif avg_score < 45 or (avg_risk is not None and avg_risk < 45) or g1_score < 48:
            g1_st, g1_lbl = "fail", "🔴 체력 미달"
        elif g1_score >= 65 and avg_score >= 60 and (avg_risk is None or avg_risk >= 58):
            g1_st, g1_lbl = "pass", "🟢 우량 체력"
        else:
            g1_st, g1_lbl = "caution", "🟡 보통 · 점검"
        f_txt = f" · F {f_score_v}/{f_valid_v}" if f_ok else ""
        r_txt = f" · 리스크 {avg_risk:.0f}" if avg_risk is not None else ""
        g1_ev = f"24인 {avg_score:.1f}점{r_txt}{f_txt}"

    # ── 2. 관문 ②: 미래 선행 실적 (EPS 추정치 · 3년 전망 · 재고/마진) ──────
    rev_cagr_3y = forecast["rev_trend"].get("cagr") if (forecast and forecast.get("ok")) else None
    op_cagr_3y = forecast["op_trend"].get("cagr") if (forecast and forecast.get("ok")) else None
    # 은행은 매출 컨센서스가 비어 있으므로 영업이익 CAGR을 대표 미래 성장률로 사용
    lead_cagr = op_cagr_3y if (is_bank and op_cagr_3y is not None) else (rev_cagr_3y if rev_cagr_3y is not None else op_cagr_3y)
    inv_red = bool(inv_margin_alert and ("🔴" in inv_margin_alert.get("inv_badge", "") or "🔴" in inv_margin_alert.get("margin_badge", "")))
    inv_warn = bool(inv_margin_alert and ("🟠" in inv_margin_alert.get("inv_badge", "") or "🟠" in inv_margin_alert.get("margin_badge", "")))

    if not eps_rev.get("ok") and not (forecast and forecast.get("ok")):
        g2_st, g2_lbl, g2_ev = "unknown", "⚪ 데이터 부족", "EPS·3년 컨센서스 데이터 미제공"
    elif (eps_is_down and (rev_dir == "down" or op_dir == "down")) or (rev_dir == "down" and op_dir == "down"):
        g2_st, g2_lbl = "fail", "🔴 실적 하향"
        g2_ev = f"EPS 하향 · 3년 전망 둔화({lead_cagr:+.1f}%)" if lead_cagr is not None else "EPS·3년 전망 동반 둔화"
    elif eps_is_down:
        g2_st, g2_lbl = "caution", "🟡 추정치 하향"
        g2_ev = f"EPS 하향 추세 (3년 연 {lead_cagr:+.1f}%)" if lead_cagr is not None else "애널리스트 EPS 추정치 하향"
    elif (eps_is_up or (lead_cagr is not None and lead_cagr >= 6.0)) and not inv_red:
        g2_st, g2_lbl = "pass", "🟢 선행 우상향"
        p1 = "EPS 상향" if eps_is_up else "EPS 보합"
        p2 = f" · 3년 연 {lead_cagr:+.1f}%" if lead_cagr is not None else ""
        p3 = " (재고·마진 주시)" if inv_warn else ""
        g2_ev = f"{p1}{p2}{p3}"
    elif inv_red:
        g2_st, g2_lbl = "caution", "🟡 마진·재고 주의"
        g2_ev = "분기 재고 급증 또는 마진 훼손 경보"
    else:
        g2_st, g2_lbl = "caution", "🟡 보합 · 횡보"
        g2_ev = f"EPS 보합 · 3년 연 {lead_cagr:+.1f}%" if lead_cagr is not None else "뚜렷한 상향 모멘텀 대기"

    # ── 3. 관문 ③: 가격 매력 · 안전마진 (자체 적정가 + 증권사 목표가 교차검증) ─
    fv_ok = bool(fair_val and fair_val.get("ok") and _is_valid_num(fair_val.get("margin_pct")))
    fv_margin = float(fair_val["margin_pct"]) if fv_ok else None
    broker_upside = (
        ((float(target_mean) - price) / price * 100.0)
        if (_is_valid_num(target_mean) and price and price > 0)
        else None
    )

    if not fv_ok and broker_upside is None:
        g3_st, g3_lbl, g3_ev = "unknown", "⚪ 산출 불가", "적정가·목표가 데이터 부족"
    else:
        # 교차 검증: 자체 적정가 대비 극단 고평가(-30% 이하)면 증권사 목표가와 무관하게 고평가 경보 발동
        severe_overval = (
            (fv_margin is not None and fv_margin <= -30.0)
            or (fv_margin is not None and fv_margin <= -25.0 and (broker_upside is None or broker_upside <= 0.0))
            or (fv_margin is not None and fv_margin <= -15.0 and broker_upside is not None and broker_upside <= -10.0)
        )
        overval = (
            severe_overval
            or (fv_margin is not None and fv_margin <= -15.0 and (broker_upside is None or broker_upside < 15.0))
            or (fv_margin is None and broker_upside is not None and broker_upside <= -10.0)
        )
        both_under = (
            fv_margin is not None and fv_margin >= 10.0
            and (broker_upside is None or broker_upside >= 5.0)
        )
        single_under = (
            fv_margin is None and broker_upside is not None and broker_upside >= 15.0
        )

        if severe_overval:
            hard_red_flags.append(f"⚠️ 심각한 고평가 구간 (자체 적정가 대비 {fv_margin:+.1f}% 프리미엄)")
        if overval:
            g3_st, g3_lbl = "fail", "🔴 고평가 부담"
        elif both_under or single_under:
            g3_st, g3_lbl = "pass", "🟢 안전마진 확보"
        else:
            g3_st, g3_lbl = "caution", "🟡 적정가 부근"

        ev_parts = []
        if fv_margin is not None:
            ev_parts.append(f"적정가 {fv_margin:+.1f}%")
        if broker_upside is not None:
            ev_parts.append(f"증권사 {broker_upside:+.1f}%")
        g3_ev = " · ".join(ev_parts)

    # ── 4. 관문 ④: 매수 타이밍 · 추세 & 수급 (떨어지는 칼날 · 과열 차단) ────
    tech_ok = bool(tech and tech.get("ok"))
    dist_ma200 = float(tech["dist_ma200"]) if (tech_ok and _is_valid_num(tech.get("dist_ma200"))) else None
    rsi_v = float(tech["rsi"]) if (tech_ok and _is_valid_num(tech.get("rsi"))) else None
    q_sig = str(quant_p.get("curr_signal") or "") if (quant_p and quant_p.get("ok")) else ""
    kr_both_sell = bool(kr_supply and kr_supply.get("ok") and "동반 매도" in kr_supply.get("verdict", ""))
    kr_both_buy = bool(kr_supply and kr_supply.get("ok") and "쌍끌이" in kr_supply.get("verdict", ""))
    us_ins_sell = bool(us_insiders and us_insiders.get("ok") and "매도 집중" in us_insiders.get("verdict", ""))

    extreme_overbought = bool(rsi_v is not None and rsi_v >= 75.0)
    deep_downtrend = bool(dist_ma200 is not None and dist_ma200 <= -15.0)
    mild_downtrend = bool(dist_ma200 is not None and -15.0 < dist_ma200 < -2.0)

    if not tech_ok:
        g4_st, g4_lbl, g4_ev = "unknown", "⚪ 차트 부족", "1년 주가 이력 부족"
    elif deep_downtrend:
        g4_st, g4_lbl = "fail", "🔴 하락 역배열"
        g4_ev = f"200일선 {dist_ma200:+.1f}% · RSI {rsi_v:.1f} (바닥 확인 필요)"
    elif extreme_overbought:
        g4_st, g4_lbl = "fail", "🔴 단기 과열"
        g4_ev = f"RSI {rsi_v:.1f} 과매수 · 200일선 {dist_ma200:+.1f}% (추격 금지)"
    elif mild_downtrend or kr_both_sell or (rsi_v is not None and rsi_v > 68.0) or ("매도" in q_sig or "이탈" in q_sig):
        g4_st, g4_lbl = "caution", "🟡 추세·수급 점검"
        notes_4 = []
        if dist_ma200 is not None:
            notes_4.append(f"200일선 {dist_ma200:+.1f}%")
        if rsi_v is not None:
            notes_4.append(f"RSI {rsi_v:.1f}")
        if kr_both_sell:
            notes_4.append("외인·기관 동반매도")
        g4_ev = " · ".join(notes_4)
    else:
        g4_st, g4_lbl = "pass", "🟢 정배열 · 양호"
        sup_tag = " · 외인·기관 쌍끌이" if kr_both_buy else (" · 임원매도 참고" if us_ins_sell else "")
        g4_ev = f"200일선 {dist_ma200:+.1f}% · RSI {rsi_v:.1f}{sup_tag}"

    # ── 5. 관문 ⑤: 변동성 · 계좌 리스크 관리 (감내 가능 여부) ────────────────
    qp_ok = bool(quant_p and quant_p.get("ok"))
    ann_vol = float(quant_p["ann_vol_pct"]) if qp_ok else None
    mdd_pct = float(quant_p["mdd_pct"]) if qp_ok else None
    var_95 = float(quant_p["var_95"]) if qp_ok else None
    base_max_w = float(quant_p["vol_target_weight"]) if qp_ok else 10.0

    # 19년 백테스트 검증 매크로 권장 주식비중(100/75/50/20%)과 연동해 하락장 계좌 비중 자동 축소
    macro_regime = str((macro or {}).get("regime") or "")
    macro_eq_w = (macro or {}).get("macro_equity_weight")
    if _is_valid_num(macro_eq_w):
        macro_scale = max(min(float(macro_eq_w) / 100.0, 1.0), 0.35)
        macro_tight = float(macro_eq_w) <= 50.0
    else:
        macro_tight = any(k in macro_regime for k in ("경계", "위기", "폭풍", "방어", "위험"))
        macro_scale = 0.75 if macro_tight else 1.0
    rec_max_w = round(max(min(base_max_w * macro_scale, 20.0), 2.5), 1)

    if not qp_ok:
        g5_st, g5_lbl, g5_ev = "unknown", "⚪ 변동성 부족", "1년 변동성 데이터 부족"
    elif ann_vol > 55.0 or mdd_pct < -45.0:
        g5_st, g5_lbl = "fail", "🔴 초고변동성"
        g5_ev = f"연 변동성 {ann_vol:.0f}% · MDD {mdd_pct:.1f}% · 비중 {_fmt_w(rec_max_w)}↓"
    elif ann_vol > 32.0 or mdd_pct < -25.0:
        g5_st, g5_lbl = "caution", "🟡 중변동성"
        g5_ev = f"연 변동성 {ann_vol:.0f}% · MDD {mdd_pct:.1f}% · 비중 {_fmt_w(rec_max_w)}↓"
    else:
        g5_st, g5_lbl = "pass", "🟢 안정 변동성"
        g5_ev = f"연 변동성 {ann_vol:.0f}% · MDD {mdd_pct:.1f}% · 비중 {_fmt_w(rec_max_w)}↓"

    gates = [
        {"key": "quality", "title": "① 기업 체력", "status": g1_st, "label": g1_lbl, "evidence": g1_ev},
        {"key": "leading", "title": "② 미래 선행", "status": g2_st, "label": g2_lbl, "evidence": g2_ev},
        {"key": "valuation", "title": "③ 가격 매력", "status": g3_st, "label": g3_lbl, "evidence": g3_ev},
        {"key": "timing", "title": "④ 추세·수급", "status": g4_st, "label": g4_lbl, "evidence": g4_ev},
        {"key": "risk", "title": "⑤ 변동성·안전", "status": g5_st, "label": g5_lbl, "evidence": g5_ev},
    ]

    pass_cnt = sum(1 for g in gates if g["status"] == "pass")
    fail_cnt = sum(1 for g in gates if g["status"] == "fail")
    unknown_cnt = sum(1 for g in gates if g["status"] == "unknown")

    # ── 6. 최종 5단계 매수 행동 결론 (엄격한 우선순위 · 모순 차단) ───────────
    has_fatal_flag = any(k in "".join(hard_red_flags) for k in ("Z-Score", "F-Score", "영업적자", "펀더멘털 훼손"))

    if has_fatal_flag or g1_st == "fail" or (g2_st == "fail" and g3_st == "fail") or (pass_cnt == 0 and fail_cnt >= 2):
        action_code = "AVOID"
        action_badge = "🔴 매수 보류 · 위험 회피"
        action_color = "#DC2626"
        rec_max_w = 0.0
        gates[4]["evidence"] = (
            f"연 변동성 {ann_vol:.0f}% · MDD {mdd_pct:.1f}% · 비중 0% (매수 보류)"
            if qp_ok
            else "신규 매수 보류 · 비중 0%"
        )
        if has_fatal_flag or g1_st == "fail":
            action_headline = f"**{display_name}** 종목은 재무·실적 관문에서 위험 경고가 확인되어 **현재 신규 매수를 보류**하는 것이 안전합니다."
        else:
            action_headline = f"**{display_name}** 종목은 **5대 관문 통과 항목이 없고** (0/5) 하락 추세·고변동성 등 경고가 겹쳐 있어 **추세·실적 반등 확인 전까지 매수를 보류**하세요."
        split_plan = "신규 매수 보류 (계좌 비중 0% · 기존 보유 시 비중 축소·손절선 점검)"
    elif g3_st == "fail" or extreme_overbought:
        action_code = "WAIT_VALUATION"
        action_badge = "🟠 우량·고평가/과열 (추격 매수 금지)"
        action_color = "#EA580C"
        if g3_st == "fail":
            action_headline = f"**{display_name}** 종목은 기업 체력은 확인되나 **현재 주가가 적정가 대비 고평가 구간**입니다. 추격 매수보다 눌림목 조정을 기다리세요."
        else:
            action_headline = f"**{display_name}** 종목은 단기 **RSI {rsi_v:.1f} 극과열 구간**입니다. 지금 추격 매수하기보다 단기 눌림목 이후 분할 접근이 유리합니다."
        split_plan = "추격 매수 금지 → 적정가 밴드 또는 RSI 55 이하 조정 시 2~3회 분할 재검토"
    elif g1_st == "pass" and g2_st != "fail" and (g4_st == "fail" or g5_st == "fail"):
        action_code = "CAUTION_SPLIT"
        val_tag = "저평가" if g3_st == "pass" else "우량주"
        action_badge = f"🟡 우량 {val_tag} · 추세/변동성 경계 (느린 분할)" if g3_st == "pass" else "🟡 우량주 · 추세/변동성 경계 (느린 분할)"
        action_color = "#D97706"
        w_lbl = _fmt_w(rec_max_w)
        val_phrase = "체력과 가격 매력은 우수하지만" if g3_st == "pass" else "기업 체력은 우수하지만"
        val_phrase2 = "펀더멘털 대비 저평가 구간이나" if g3_st == "pass" else "기업 체력은 양호하나"
        if g4_st == "fail" and g5_st == "fail":
            action_headline = (
                f"**{display_name}** 종목은 {val_phrase} **200일선 아래 하락 추세**({dist_ma200:+.1f}%)와 **초고변동성**(MDD {mdd_pct:.1f}%) 구간입니다. "
                f"절대 한 번에 사지 말고 **계좌의 {w_lbl} 이하로 4~5회 느린 분할**만 고려하세요."
            )
            split_plan = f"계좌 최대 {w_lbl} 이내 · 4~5회 느린 분할 (1차 정찰병 20% → 추세 회복 확인 후 추가)"
        elif g4_st == "fail":
            action_headline = (
                f"**{display_name}** 종목은 {val_phrase2} 아직 **장기 하락 추세**(200일선 {dist_ma200:+.1f}%) 안에 있습니다. "
                "바닥 확인 전 몰빵은 위험하며 소액 정찰병 후 20일선 안착 시 분할 확대가 안전합니다."
            )
            split_plan = f"계좌 최대 {w_lbl} 이내 · 3~4회 분할 (1차 정찰병 25% → 20일선 회복 시 추가)"
        else:
            action_headline = (
                f"**{display_name}** 종목은 {val_phrase} **변동성이 매우 큰 종목** (연 {ann_vol:.0f}%, MDD {mdd_pct:.1f}%)입니다. "
                f"심리적 흔들림을 막기 위해 반드시 **계좌의 {w_lbl} 이하 소액 + 3~4회 분할**로 접근하세요."
            )
            split_plan = f"계좌 최대 {w_lbl} 이내 · 3~4회 분할 (한 번에 25~30%씩 분산 진입)"
    elif (
        g1_st == "pass"
        and g2_st != "fail"
        and g3_st != "fail"
        and g4_st != "fail"
        and g5_st != "fail"
        and (g4_st == "pass" or g5_st == "pass")
        and pass_cnt >= 3
        and unknown_cnt <= 1
    ):
        w_lbl = _fmt_w(rec_max_w)
        # 매크로가 현금 방어장(권장 주식비중 <= 50%)이면 개별주 '즉시 매수 적합' 대신 '우량주·소액 분할'로 자동 연동 (신호 충돌 차단!)
        if macro_tight:
            action_code = "CAUTION_SPLIT"
            action_badge = "🟡 우량주 · 시장 방어장 (소액 느린 분할)"
            action_color = "#D97706"
            eq_w_txt = f"{int(macro_eq_w)}%" if _is_valid_num(macro_eq_w) else "50% 이하"
            action_headline = (
                f"**{display_name}** 종목 자체는 **5대 관문 중 {pass_cnt}개 통과**한 우량 종목이지만, "
                f"오늘 글로벌 매크로가 **현금 방어장** (권장 주식비중 {eq_w_txt})입니다. "
                f"큰 비중 진입을 피하고 계좌의 **{w_lbl} 이하 소액**으로 3~4회 천천히 분할하세요."
            )
            split_plan = f"시장 방어장 연동 · 계좌 최대 {w_lbl} 이하 소액 3~4회 느린 분할"
        else:
            action_code = "BUY_SPLIT"
            action_badge = "🟢 분할 매수 적합 구간"
            action_color = "#059669"
            action_headline = (
                f"**{display_name}** 종목은 **5대 관문 중 {pass_cnt}개 통과 · 결격 0건**으로 체력·추세·변동성 균형이 우수합니다. "
                f"계좌의 **{w_lbl} 이하** 범위에서 2~3회 분할 매수를 고려할 수 있습니다."
            )
            split_plan = f"계좌 최대 {w_lbl} 이내 · 2~3회 분할 매수 (1차 40% → 눌림목 30% → 추세 유지 30%)"
    else:
        action_code = "WATCH"
        action_badge = "🔵 조건부 관심 · 선별 관찰"
        action_color = "#2563EB"
        action_headline = (
            f"**{display_name}** 종목은 치명적 위험은 없으나 일부 관문({pass_cnt}/5 통과)이 아직 완벽히 정렬되지 않았습니다. "
            "아래 확인 조건(트리거) 충족 여부를 보며 소액 분할 또는 관심종목 관찰이 합리적입니다."
        )
        split_plan = f"관심 관찰 우선 (진입 시 계좌 {_fmt_w(min(rec_max_w, 10.0))} 이하 소액 3회 분할)"

    # ── 7. 신호 충돌 자동 해석 (개인투자자가 가장 헷갈리는 지점 콕 집기) ─────
    conflicts: list[str] = []
    if g1_st == "pass" and g4_st == "fail":
        conflicts.append(
            f"**체력(🟢) vs 추세(🔴) 충돌:** 기업 실적과 가치는 우량하지만 주가가 200일선 대비 `{dist_ma200:+.1f}%` 아래에 있어 "
            "단기 수급이 약합니다. '싸니까 몰빵' 대신 1차 정찰병 소액 진입 후 반등 추세를 확인하며 분할해야 합니다."
        )
    if g1_st == "pass" and g5_st == "fail":
        conflicts.append(
            f"**우량 점수(🟢) vs 초고변동성(🔴) 충돌:** 펀더멘털 점수가 높아도 과거 1년 최대낙폭이 `{mdd_pct:.1f}%`(일간 최악 5% 손실 `{var_95:.1f}%`)입니다. "
            f"비중을 크게 실으면 수익이 나기 전에 흔들려 손절할 확률이 높으므로 최대 `{rec_max_w:.0f}%` 이내 소액으로 제한하세요."
        )
    if g1_st == "pass" and g3_st == "fail":
        conflicts.append(
            "**좋은 회사(🟢) vs 비싼 가격(🔴) 충돌:** 훌륭한 기업이지만 미래 성장이 이미 주가에 선반영되어 안전마진이 부족합니다. "
            "좋은 기업을 비싸게 사면 수익률이 몇 년간 정체될 수 있으므로 조정 시점을 기다리는 편이 유리합니다."
        )
    if g3_st == "pass" and kr_both_sell:
        conflicts.append(
            "**저평가(🟢) vs 외인·기관 동반 매도(🟡) 충돌:** 밸류에이션은 싸지만 최근 5영업일간 외국인·기관이 함께 팔고 있습니다. "
            "수급 매도가 진정(외국인 또는 기관 순매수 전환)되는 시점에 분할 진입하면 기회비용을 줄일 수 있습니다."
        )
    if g1_st == "pass" and f_ok and f_score_v <= 4 and not is_reit and not is_bank:
        conflicts.append(
            f"**장기 체력(🟢) vs 단기 회계 효율(F-Score {f_score_v}/{f_valid_v}) 점검:** 24인 장기 체력은 최상급이나 "
            "최근 1년간 마진·자산회전율·현금흐름 일부 항목이 전년 대비 둔화되었습니다. 다음 분기 실적 추이를 확인하세요."
        )
    if is_cyclical and g3_st == "pass":
        conflicts.append(
            "**사이클 업종 주의:** 반도체·경기민감주는 업황 피크(호황) 때 PER이 가장 낮아 보이는 '저PER 착시'가 생길 수 있습니다. "
            "단순 저PER보다 EPS 상향 지속 여부와 재고 증가율을 함께 추적해야 합니다."
        )
    if z_false_alarm:
        conflicts.append(
            f"**알트만 Z-Score({z_val:.2f}) 구조 착시 안내:** 제조업 기준 Z-Score는 낮게 산출되었으나 순현금·F-Score({f_score_v}/{f_valid_v})가 양호해 "
            "실제 파산 위험보다 금융 자회사·자산회전율 구조 영향일 가능성이 높습니다."
        )
    if sector_adjust_note:
        conflicts.append(f"**업종 기준 보정:** {sector_adjust_note}")

    # ── 8. 구체적 행동 트리거 (지금 사거나 비중을 늘리기 전 확인할 조건) ─────
    triggers: list[str] = []
    if g1_st == "fail":
        if loss_making:
            triggers.append("영업이익·당기순이익 흑자 전환이 실제 분기 실적으로 확인될 때까지 매수 보류")
        elif f_ok and f_score_v <= 2:
            triggers.append(f"재무 체력 반등(피오트로스키 F-Score 현재 {f_score_v}/{f_valid_v} → 5점 이상 회복) 확인 전까지 매수 보류")
        elif z_ok and z_val < 1.81 and not z_false_alarm:
            triggers.append(f"부채·자본 구조 개선(알트만 Z-Score 현재 {z_val:.2f} → 1.81 이상 회복) 확인 전까지 매수 보류")
        else:
            triggers.append(f"24인 펀더멘털 종합 점수(현재 {avg_score:.1f}점 → 55점 이상) 및 수익성(ROE·영업이익률) 개선 확인 후 재검토")
    if g2_st in ("fail", "caution"):
        triggers.append("애널리스트 EPS 추정치가 상향(최근 30일 상향 건수 우위)으로 전환되는지 확인")
    if inv_warn or inv_red:
        triggers.append("다음 분기 실적에서 재고자산 증가율이 매출 증가율 아래로 안정화되는지 확인")
    if g3_st == "fail" and fv_ok:
        triggers.append(f"주가가 자체 적정가 밴드({_fmt_px(fair_val['low'], ccy)} ~ {_fmt_px(fair_val['high'], ccy)}) 부근으로 내려올 때까지 대기")
    if g4_st == "fail" and deep_downtrend:
        triggers.append("하락 추세 진정(20일 이동평균선 돌파 안착 및 저점 높이기) 확인 후 본격 비중 확대")
    if kr_both_sell:
        triggers.append("국내 15일 수급에서 외국인 또는 기관의 순매수 전환 확인")
    if us_ins_sell:
        triggers.append("내부자 매도가 정기 스톡옵션 행사인지, 업황 고점 신호인지 다음 분기 가이던스로 교차 확인")
    if macro_tight:
        triggers.append(f"현재 거시 환경이 `{macro_regime}` 상태이므로 평소보다 현금 비중을 20~30% 더 확보한 채 분할 접근")
    if not triggers:
        triggers.append("현재 5대 관문이 고르게 양호합니다. 분기 실적 발표 시 영업이익률과 EPS 추세 유지 여부만 정기 점검하세요.")

    # ── 9. ATR 기반 실전 가격 구간 (현재가 기준 통일: 현재가 > -1×ATR > -2×ATR 보장)
    atr_14 = float(quant_p["atr_14"]) if (qp_ok and _is_valid_num(quant_p.get("atr_14"))) else None
    pullback_px = max(price - atr_14, 0.0) if (price and atr_14) else None
    stop_2atr = max(price - 2.0 * atr_14, 0.0) if (price and atr_14) else None
    tp_2r = (price + 4.0 * atr_14) if (price and atr_14) else None

    # ── 10. 보유자 매도 · 홀딩 3원칙 (처분 효과 차단 — Odean 1998) ────────────
    high_52w = float(metrics["high_52w"]) if _is_valid_num(metrics.get("high_52w")) else None
    trail_stop = max(high_52w - 2.0 * atr_14, 0.0) if (high_52w and atr_14 and high_52w > 2.0 * atr_14) else stop_2atr
    trail_broken = bool(price and trail_stop and price < trail_stop)

    rule1_sell = has_fatal_flag or g1_st == "fail"
    rule2_trim = bool(dist_ma200 is not None and dist_ma200 < 0.0)
    rule3_trail = trail_broken

    if rule1_sell:
        holder_badge = "🔴 보유자: 매도 · 손절 정리 검토"
        holder_action = "펀더멘털·재무 결격 신호가 발생했습니다. 본전 생각(처분 효과)에 버티기보다 비중 축소·정리를 우선 검토하세요."
    elif rule2_trim and rule3_trail:
        holder_badge = "🟠 보유자: 큰 비중 축소(50% 현금화) · 추세 이탈 방어"
        holder_action = (
            f"200일 장기 추세선({dist_ma200:+.1f}%)과 수익보호 트레일링 스탑({_fmt_px(trail_stop, ccy)})을 모두 이탈했습니다. "
            "신규 진입자는 바닥 확인 전 소액 정찰병만 대기하는 구간이며, 이미 큰 비중을 들고 있다면 절반 이상 현금화로 원금을 지키세요."
        )
    elif rule2_trim or g3_st == "fail":
        holder_badge = "🟡 보유자: 일부 분할 익절 · 추세 경계"
        holder_action = "일부 과열 또는 장기 추세선 아래 조정 구간입니다. 전량 매도보다 20~30% 분할 익절 또는 월말 200일선 안착 여부를 점검하세요."
    else:
        holder_badge = "🟢 보유자: 추세 보유 유지 (성급한 익절 금지)"
        holder_action = (
            f"체력과 추세가 정상입니다. 수익이 조금 났다고 성급히 팔지 말고, "
            f"수익보호선({_fmt_px(trail_stop, ccy)}) 또는 월말 200일선 이탈 전까지 추세를 끝까지 누리세요."
        )

    holder_checks = [
        f"① 펀더멘털 훼손 여부: {'🔴 결격·체력 훼손 (정리 기준 해당)' if rule1_sell else '🟢 정상 유지'}",
        f"② 장기 추세(200일선) 유지: {'🟡 200일선 하회(' + f'{dist_ma200:+.1f}%' + ') — 월말 미회복 시 비중 축소' if rule2_trim else ('🟢 200일선 상회 유지' if dist_ma200 is not None else '⚪ 데이터 부족')}",
        f"③ 수익보호 트레일링 스탑(52주고점-2ATR): `{_fmt_px(trail_stop, ccy)}` ({'🟠 하회 이탈' if rule3_trail else '🟢 상회 유지'})",
    ]

    # 학계 검증 알파 보조 배지 (총주주환원율 · PEAD 어닝 서프라이즈)
    alpha_notes: list[str] = []
    sh_y = metrics.get("shareholder_yield_pct")
    bb_y = metrics.get("buyback_yield_pct")
    dv_y = metrics.get("div_yield_pct")
    if _is_valid_num(sh_y) and float(sh_y) >= 2.0:
        alpha_notes.append(
            f"💎 **총주주환원율 `{float(sh_y):.2f}%`** (배당 `{float(dv_y or 0):.2f}%` + 자사주매입 `{float(bb_y or 0):.2f}%`)"
        )
    if pead_info and pead_info.get("ok"):
        alpha_notes.append(f"⚡ **실적 서프라이즈(PEAD):** {pead_info['badge']}")

    return {
        "action_code": action_code,
        "action_badge": action_badge,
        "action_color": action_color,
        "action_headline": action_headline,
        "split_plan": split_plan,
        "rec_max_weight": rec_max_w,
        "pass_cnt": pass_cnt,
        "fail_cnt": fail_cnt,
        "gates": gates,
        "hard_red_flags": hard_red_flags,
        "conflicts": conflicts[:4],
        "triggers": triggers[:4],
        "alpha_notes": alpha_notes,
        "holder_guide": {
            "badge": holder_badge,
            "action": holder_action,
            "trailing_stop_fmt": _fmt_px(trail_stop, ccy),
            "checks": holder_checks,
        },
        "price_plan": {
            "currency": ccy,
            "current": price,
            "pullback_1atr": pullback_px,
            "stop_2atr": stop_2atr,
            "take_profit_2r": tp_2r,
            "current_fmt": _fmt_px(price, ccy),
            "pullback_fmt": _fmt_px(pullback_px, ccy),
            "stop_fmt": _fmt_px(stop_2atr, ccy),
            "tp_fmt": _fmt_px(tp_2r, ccy),
        },
        "avg_score": round(avg_score, 1),
        "avg_risk": round(avg_risk, 1) if avg_risk is not None else None,
    }
