from __future__ import annotations

import pandas as pd

GROUP_TOP10 = "🏆 글로벌 TOP10 투자 대가"
GROUP_ANNUAL10 = "📈 연수익률 10%+ 애널리스트 TOP7"
GROUP_BEAR10 = "🛡️ 하락장 10%+ 애널리스트 TOP5"
GROUP_KR_SPECIAL = "🇰🇷 국내 스페셜 (오건영·윤지호)"

EXPERT_GROUPS: list[str] = [
    GROUP_TOP10,
    GROUP_ANNUAL10,
    GROUP_BEAR10,
    GROUP_KR_SPECIAL,
]

GROUP_DESCRIPTIONS: dict[str, str] = {
    GROUP_TOP10: "장기 복리·가치·성장·역발상으로 검증된 전세계 대표 투자 대가 10인의 정량 기준 + 리스크 방어 체크",
    GROUP_ANNUAL10: "TipRanks·Institutional Investor 기준 연평균 수익률 10% 이상(15~35%대)을 기록한 월가 최상위 애널리스트 7인의 분석 모델",
    GROUP_BEAR10: "닷컴버블·2008 금융위기·2022 약세장 등 하락장에서 10% 이상 수익 또는 최상위 방어 성과를 낸 5인의 크레딧·회계·리스크 감별 모델",
    GROUP_KR_SPECIAL: "한국 투자자에게 친숙한 거시경제·매크로 생존력(오건영 단장)과 밸류에이션·주주환원 리레이팅(윤지호) 모델",
}


def _fmt_pct(val, signed: bool = False) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{float(val):+.1f}%" if signed else f"{float(val):.1f}%"


def _fmt_price(val, currency: str) -> str:
    if val is None or pd.isna(val):
        return "-"
    ccy = (currency or "").upper()
    v = float(val)
    if ccy in ("KRW", "JPY"):
        return f"{v:,.0f} {ccy}"
    return f"{v:,.2f} {ccy}"


def tiered_check(
    details: list,
    metric: str,
    val,
    fmt: str,
    criterion: str,
    weight: int,
    strong: float,
    mid: float,
    low: float,
    higher_is_better: bool,
    msgs: tuple[str, str, str, str],
    sub_note: str = "",
    require_positive: bool = False,
    is_risk: bool = False,
) -> tuple[float, int, bool]:
    # 기준 단조성 내부 검증 (높을수록 우수: strong > mid > low, 낮을수록 우수: strong < mid < low)
    if higher_is_better:
        if not (strong > mid > low):
            raise ValueError(f"Invalid higher_is_better thresholds for {metric}: {strong}, {mid}, {low}")
    else:
        if not (strong < mid < low):
            raise ValueError(f"Invalid lower_is_better thresholds for {metric}: {strong}, {mid}, {low}")

    kind_label = "🛡️ 리스크 방지" if is_risk else "📈 투자 기준"

    if val is None or pd.isna(val) or (require_positive and float(val) <= 0):
        details.append({
            "구분": kind_label,
            "is_risk": is_risk,
            "지표": metric,
            "기업 수치": "산출 불가",
            "기준": criterion,
            "등급": "⚪ 제외",
            "점수": f"- / {weight}",
            "배점": weight,
            "보조 정보": sub_note or "항목 누락·적자 또는 통화 불일치",
            "판정 근거": "신뢰할 수 있는 원본 수치가 없어 전체 배점에서 자동 제외했습니다.",
        })
        return 0.0, 0, is_risk

    v = float(val)
    if higher_is_better:
        if v >= strong:
            ratio, badge, msg = 1.0, "🟢 우수", msgs[0]
        elif v >= mid:
            ratio, badge, msg = 0.6, "🟡 양호", msgs[1]
        elif v >= low:
            ratio, badge, msg = 0.25, "🟠 보통", msgs[2]
        else:
            ratio, badge, msg = 0.0, "🔴 미달", msgs[3]
    else:
        if v <= strong:
            ratio, badge, msg = 1.0, "🟢 우수", msgs[0]
        elif v <= mid:
            ratio, badge, msg = 0.6, "🟡 양호", msgs[1]
        elif v <= low:
            ratio, badge, msg = 0.25, "🟠 보통", msgs[2]
        else:
            ratio, badge, msg = 0.0, "🔴 미달", msgs[3]

    pts = round(weight * ratio, 1)
    details.append({
        "구분": kind_label,
        "is_risk": is_risk,
        "지표": metric,
        "기업 수치": fmt.format(v),
        "기준": criterion,
        "등급": badge,
        "점수": f"{pts:g} / {weight}",
        "배점": weight,
        "보조 정보": sub_note,
        "판정 근거": msg,
    })
    return pts, weight, is_risk


def streak_check(
    details: list,
    metric: str,
    pos_cnt: int,
    tot_cnt: int,
    weight: int,
    ok_msg: str,
    mid_msg: str,
    fail_msg: str,
    is_risk: bool = False,
) -> tuple[float, int, bool]:
    kind_label = "🛡️ 리스크 방지" if is_risk else "📈 투자 기준"

    if tot_cnt == 0:
        details.append({
            "구분": kind_label,
            "is_risk": is_risk,
            "지표": metric,
            "기업 수치": "데이터 없음",
            "기준": "전 기간 흑자",
            "등급": "⚪ 제외",
            "점수": f"- / {weight}",
            "배점": weight,
            "보조 정보": "연간 재무제표 부족",
            "판정 근거": "연간 재무제표 이력이 부족해 평가에서 제외했습니다.",
        })
        return 0.0, 0, is_risk

    ratio_pos = pos_cnt / tot_cnt
    if pos_cnt == tot_cnt:
        ratio, badge, msg = 1.0, "🟢 우수", ok_msg
    elif ratio_pos >= 0.75:
        ratio, badge, msg = 0.6, "🟡 양호", mid_msg
    elif ratio_pos >= 0.5:
        ratio, badge, msg = 0.25, "🟠 보통", mid_msg
    else:
        ratio, badge, msg = 0.0, "🔴 미달", fail_msg

    pts = round(weight * ratio, 1)
    details.append({
        "구분": kind_label,
        "is_risk": is_risk,
        "지표": metric,
        "기업 수치": f"{pos_cnt} / {tot_cnt}년 흑자",
        "기준": f"{tot_cnt}년 연속 흑자",
        "등급": badge,
        "점수": f"{pts:g} / {weight}",
        "배점": weight,
        "보조 정보": f"최근 {tot_cnt}개 연간 결산 기준",
        "판정 근거": msg,
    })
    return pts, weight, is_risk


def build_expert_result(
    country: str,
    flag: str,
    role: str,
    affiliation: str,
    name: str,
    style: str,
    track_record: str,
    strategy: str,
    risk_rule: str,
    checks: list[tuple[float, int, bool]],
    details: list[dict],
) -> dict:
    raw_score = sum(c[0] for c in checks)
    eval_max = sum(c[1] for c in checks)
    if eval_max >= 40:
        raw_scaled = round((raw_score / eval_max) * 100)
        # 데이터 반영률이 낮을수록(예: 60%) 적은 항목 만점으로 100점 포화되는 현상 방지 상한 캡
        cov_cap = 100 if eval_max >= 78 else min(100, round(65 + eval_max * 0.45))
        final_score = min(raw_scaled, cov_cap)
    else:
        final_score = round(raw_score)

    risk_raw = sum(c[0] for c in checks if c[2])
    risk_max = sum(c[1] for c in checks if c[2])
    risk_score = round((risk_raw / risk_max) * 100) if risk_max > 0 else None

    cnt_good = sum(1 for item in details if "🟢" in item["등급"])
    cnt_ok = sum(1 for item in details if "🟡" in item["등급"])
    cnt_mid = sum(1 for item in details if "🟠" in item["등급"])
    cnt_bad = sum(1 for item in details if "🔴" in item["등급"])

    return {
        "country": country,
        "flag": flag,
        "role": role,
        "affiliation": affiliation,
        "name": name,
        "style": style,
        "track_record": track_record,
        "strategy": strategy,
        "risk_rule": risk_rule,
        "score": final_score,
        "risk_score": risk_score,
        "coverage": eval_max,
        "summary_badges": f"🟢 {cnt_good} · 🟡 {cnt_ok} · 🟠 {cnt_mid} · 🔴 {cnt_bad}",
        "details": details,
    }


def evaluate_all_experts(m: dict, use_ttm: bool = True) -> list[dict]:
    yrs = m.get("years_count", 0)
    mode_tag = "최신 TTM" if use_ttm else f"{yrs}년 평균"

    roe_v = m.get("ttm_roe") if use_ttm else m.get("avg_roe")
    roic_v = m.get("ttm_roic") if use_ttm else m.get("avg_roic")
    opm_v = m.get("ttm_opm") if use_ttm else m.get("avg_opm")
    gm_v = m.get("ttm_gm") if use_ttm else m.get("avg_gm")
    fcfm_v = m.get("ttm_fcfm") if use_ttm else m.get("avg_fcfm")
    cc_v = m.get("ttm_cash_conv") if use_ttm else m.get("avg_cash_conv")
    rev_growth_v = m.get("rev_yoy") if (use_ttm and m.get("rev_yoy") is not None) else m.get("rev_cagr")

    roe_note = f"TTM {_fmt_pct(m.get('ttm_roe'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_roe'))}"
    roic_note = f"TTM {_fmt_pct(m.get('ttm_roic'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_roic'))}"
    opm_note = f"TTM {_fmt_pct(m.get('ttm_opm'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_opm'))}"
    gm_note = f"TTM {_fmt_pct(m.get('ttm_gm'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_gm'))}"
    fcfm_note = f"TTM {_fmt_pct(m.get('ttm_fcfm'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_fcfm'))}"
    cc_note = f"TTM {_fmt_pct(m.get('ttm_cash_conv'))} / {yrs}년 평균 {_fmt_pct(m.get('avg_cash_conv'))}"
    dte_note = f"차입금/자본(미국식) {_fmt_pct(m.get('dte_debt'))} | 총부채/자본(한국식) {_fmt_pct(m.get('dte_liab'))}"
    rev_note = f"최근 YoY {_fmt_pct(m.get('rev_yoy'), True)} / {yrs}년 CAGR {_fmt_pct(m.get('rev_cagr'))}"
    ni_note = f"최근 YoY {m.get('ni_yoy_label', '-')} / {yrs}년 CAGR {_fmt_pct(m.get('ni_cagr'))}"
    ic_note = m.get("interest_cov_note") or "영업이익 / 이자비용"
    nd_ebitda_note = "순차입금(총차입금-현금) / TTM EBITDA (음수일수록 순현금 우량)"
    ocf_liab_note = "TTM 영업현금흐름 / 총부채 (부채 상환 속도)"
    beta_note = "시장(지수) 대비 주가 민감도 (1.0 미만 = 하락장 저변동 방어)"
    pe_val = m.get("pe")
    pbr_val = m.get("pbr")
    roe_to_pbr = (roe_v / pbr_val) if (roe_v is not None and pbr_val and pbr_val > 0) else None
    high_52w_note = f"52주 최고가 {_fmt_price(m.get('high_52w'), m.get('currency', ''))}" if m.get("high_52w") else ""

    experts: list[dict] = []

    # ═════════════════════════════════════════════════════════════════════════
    # [그룹 1] 전세계 TOP 10 투자 대가 (10명)
    # ═════════════════════════════════════════════════════════════════════════

    # 1. 워런 버핏
    d, c = [], []
    c.append(tiered_check(d, f"ROE ({mode_tag})", roe_v, "{:.1f}%", "15% 이상", 25, 15, 12, 8, True, (
        "자기자본 대비 높은 이익을 지속 창출하는 강력한 경제적 해자입니다.",
        "양호한 자본효율성이지만 최상위 해자 기업에는 소폭 못 미칩니다.",
        "보통 수준의 수익성으로 경쟁 우위가 뚜렷하지 않습니다.",
        "자본효율성이 버핏의 장기 복리 기준에 미달합니다.",
    ), sub_note=roe_note))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 20, 15, 10, 5, True, (
        "강력한 가격결정력과 본업 수익성을 입증했습니다.",
        "무난한 마진율이나 업계 압도적 수준은 아닙니다.",
        "경쟁 강도가 높아 마진 방어력이 다소 약합니다.",
        "본업 수익성이 낮거나 적자 구조입니다.",
    ), sub_note=opm_note))
    c.append(streak_check(d, "잉여현금흐름 4년 연속성 (흑자 연수)", m.get("fcf_pos_cnt", 0), m.get("fcf_tot_cnt", 0), 20,
        "매년 설비투자 후에도 주주 몫의 실제 현금이 꾸준히 쌓이는 우량 구조입니다.",
        "대부분 흑자이나 특정 연도에 자본지출 부담으로 현금이 줄었습니다.",
        "현금 유출이 잦아 자본 지출 부담이 큰 구조입니다."))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "80% 이하", 20, 80, 130, 200, False, (
        "보수적인 재무 구조로 경기 침체·신용 경색에도 원금 손실 위험이 낮습니다.",
        "관리 가능한 수준의 차입금을 사용하고 있습니다.",
        "부채 비중이 다소 높아 금리 상승기에 주의가 필요합니다.",
        "과도한 레버리지로 버핏의 '원금 보존 제1원칙'에 위배됩니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, "이자보상배율 (영업이익/이자비용)", m.get("interest_cov"), "{:.1f}배", "8.0배 이상", 15, 8.0, 5.0, 2.5, True, (
        "본업 이익으로 이자를 8배 이상 갚는 압도적 재무 안전판입니다.",
        "이자 상환 여력이 안정적인 수준입니다.",
        "금리 상승 또는 실적 둔화 시 이자 부담이 커질 수 있습니다.",
        "이자보상배율이 낮아 경기 하강 시 부실 위험이 높습니다.",
    ), sub_note=ic_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "버크셔 해서웨이", "워런 버핏",
        "경제적 해자 · 지속 고ROE · 원금 보존",
        "1965~2024년 연복리 약 19.9% (S&P500 약 2배 상회)",
        "독점적 경제적 해자를 바탕으로 높은 ROE·영업이익률과 꾸준한 잉여현금흐름(Owner Earnings)을 창출하는 기업을 장기 보유합니다.",
        "차입금비율 80% 이하와 이자보상배율 8배 이상으로 영구적 자본 손실(파산·증자) 리스크를 원천 차단합니다.",
        c, d,
    ))

    # 2. 찰리 멍거
    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "18% 이상", 30, 18, 12, 8, True, (
        "장기 보유 시 기업 수익률이 곧 투자 수익률로 직결되는 최상위 ROIC입니다.",
        "자본비용을 웃도는 우수한 투하자본수익률입니다.",
        "평범한 자본효율로 초우량 복리 기업 기준엔 미달합니다.",
        "투하자본 대비 수익성이 낮아 장기 보유할수록 매력이 떨어집니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "45% 이상", 20, 45, 32, 20, True, (
        "브랜드·독점력 기반의 강력한 가격결정력을 증명했습니다.",
        "양호한 원가 우위와 제품 경쟁력을 보유했습니다.",
        "제조·원가 비중이 다소 높은 산업 구조입니다.",
        "치열한 가격 경쟁에 노출된 저마진 사업 모델입니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, "PER (TTM · 합리적 가격)", pe_val, "{:.1f}배", "22배 이하", 15, 22, 30, 42, False, (
        "훌륭한 기업을 합리적인 가격에 매수할 수 있는 매력적 구간입니다.",
        "우량주 프리미엄을 감안하면 수용 가능한 가격대입니다.",
        "기대감이 꽤 선반영되어 안전마진이 얇아졌습니다.",
        "과도한 밸류에이션으로 장기 수익률을 갉아먹을 위험이 큽니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(streak_check(d, "연속 순이익 흑자 (역산 검증)", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 20,
        "전 기간 적자 없는 안정성으로 '망하지 않을 기업' 조건을 충족합니다.",
        "대체로 흑자이나 일부 연도에 실적 흔들림이 있었습니다.",
        "적자 빈도가 높아 예측 가능한 우량 기업에서 벗어납니다.", is_risk=True))
    c.append(tiered_check(d, "순차입금 / EBITDA", m.get("net_debt_ebitda"), "{:.2f}배", "1.5배 이하", 15, 1.5, 2.5, 4.0, False, (
        "순현금이거나 1.5년 내 현금흐름으로 빚을 모두 갚는 초건전 재무입니다.",
        "감내 가능한 수준의 순부채입니다.",
        "현금흐름 대비 순차입금이 다소 높아 위기 시 부담이 될 수 있습니다.",
        "순부채가 과도해 거시경제 충격 시 심각한 타격을 입을 수 있습니다.",
    ), sub_note=nd_ebitda_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "버크셔 해서웨이 부회장", "찰리 멍거",
        "초우량 복리(ROIC) · 합리적 가격 · 역산 리스크 제거",
        "버크셔 해서웨이 60년 공동 경영 · 데일리저널 장기 고수익",
        "'싼 평범한 기업보다 합리적 가격의 위대한 기업'을 원칙으로 높은 ROIC와 가격결정력(매출총이익률)을 최우선 평가합니다.",
        "역산 사고(Inversion)로 '어떻게 망할 것인가'를 먼저 점검: 연속 흑자 여부와 순차입금/EBITDA로 부실 가능성을 제거합니다.",
        c, d,
    ))

    # 3. 피터 린치
    d, c = [], []
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "12% 이상", 25, 12, 7, 3, True, (
        "외형이 빠르게 확장되는 확실한 성장 국면입니다.",
        "꾸준한 한 자릿수 후반 성장을 이어가고 있습니다.",
        "성장세가 완만해 저성장·성숙기에 가깝습니다.",
        "매출이 정체되거나 역성장하고 있습니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, "순이익 성장률", m.get("earn_growth"), "{:.1f}%", "15% 이상", 25, 15, 8, 2, True, (
        "텐배거(10배주)의 핵심 동력인 뚜렷한 이익 성장이 확인됩니다.",
        "안정적으로 이익이 늘어나는 우량 성장 흐름입니다.",
        "이익 증가 속도가 다소 더딥니다.",
        "이익 성장 동력이 약화되거나 역성장 중입니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, "PEG 비율 (성장 대비 가격)", m.get("peg"), "{:.2f}", "1.2 이하", 20, 1.2, 1.8, 2.5, False, (
        "성장 속도 대비 주가가 매우 합리적인 정통 GARP 구간입니다.",
        "성장성을 감안하면 적정 수준의 밸류에이션입니다.",
        "성장 기대감이 주가에 꽤 선반영되어 있습니다.",
        "성장 속도 대비 주가 프리미엄이 과도합니다.",
    ), sub_note=f"PER {pe_val:.1f}배 기준" if pe_val else "", require_positive=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "80% 이하", 15, 80, 130, 200, False, (
        "부채가 적은 탄탄한 재무 상태로 성장 둔화기에도 파산 위험이 낮습니다.",
        "적정 수준의 차입금을 유지하고 있습니다.",
        "재무 레버리지가 다소 높아 금리·경기 변동에 유의해야 합니다.",
        "부채 부담이 커 성장 꺾임 시 주가 급락 리스크가 큽니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m.get("net_cash_ratio"), "{:.1f}%", "5% 이상", 15, 5, -10, -30, True, (
        "순현금을 보유해 하방 경직성과 신사업 투자 여력이 넉넉합니다.",
        "순차입 규모가 시총 대비 매우 작아 안전합니다.",
        "순차입 비중이 다소 있어 현금흐름 추적이 필요합니다.",
        "시총 대비 순차입금이 커 재무 완충력이 부족합니다.",
    ), sub_note="현금·단기투자 - 유이자차입금", is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "피델리티 마젤란 펀드", "피터 린치",
        "성장 대비 저평가 (GARP · PEG)",
        "1977~1990년 마젤란 펀드 연복리 29.2% (역대 최고 펀드 기록)",
        "매출·순이익이 빠르게 성장하면서도 성장률 대비 주가가 싼(PEG 1.2 이하) 고성장 합리적 가격 종목을 발굴합니다.",
        "고성장주 함정(빚으로 키운 외형)을 피하기 위해 차입금비율과 순현금 보유 여력을 필수 리스크 필터로 점검합니다.",
        c, d,
    ))

    # 4. 벤저민 그레이엄
    d, c = [], []
    c.append(tiered_check(d, "PER (TTM)", pe_val, "{:.1f}배", "15배 이하", 25, 15, 20, 28, False, (
        "이익 대비 정통 가치투자의 안전마진이 확실한 저평가 구간입니다.",
        "합리적인 가격대이나 딥밸류 기준에는 소폭 못 미칩니다.",
        "보수적 가치투자 기준으로는 다소 높은 배수입니다.",
        "미래 성장 프리미엄이 크게 반영되어 안전마진이 얇습니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, "PBR (최근 분기)", pbr_val, "{:.2f}배", "1.5배 이하", 25, 1.5, 2.5, 4.0, False, (
        "순자산(장부가치) 대비 보수적 안전마진이 확보됐습니다.",
        "자산가치 대비 무난한 가격대입니다.",
        "장부가치 대비 프리미엄이 꽤 붙어 있습니다.",
        "순자산 대비 고평가 구간으로 그레이엄 기준과 거리가 멉니다.",
    ), sub_note=f"재무상태표 기준일 {m.get('bs_date', '-')}", require_positive=True))
    c.append(tiered_check(d, "유동비율 (단기 지급여력)", m.get("curr_r"), "{:.2f}배", "2.0배 이상", 20, 2.0, 1.5, 1.1, True, (
        "단기 채무를 갚고도 2배 이상 남는 그레이엄 정통 안전 기준 충족입니다.",
        "안정적인 단기 지급 여력을 갖추고 있습니다.",
        "단기 유동성 여유가 빠듯한 편입니다.",
        "유동부채가 유동자산에 육박해 단기 재무 압박 위험이 있습니다.",
    ), sub_note="유동자산 / 유동부채", is_risk=True))
    c.append(streak_check(d, "연속 순이익 흑자", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 20,
        "최근 전 기간 적자 없이 원금 보존에 적합한 수익 안정성을 증명했습니다.",
        "대체로 흑자이나 일시적 실적 흔들림이 있었습니다.",
        "적자 연도가 잦아 원금 손실 위험이 큽니다.", is_risk=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "70% 이하", 10, 70, 110, 170, False, (
        "자기자본 대비 차입금이 낮아 재무적 안전마진이 탄탄합니다.",
        "보수적 기준에서 수용 가능한 부채 수준입니다.",
        "부채 비율이 다소 높아 방어력이 약화됩니다.",
        "과도한 차입으로 방어적 투자자 기준에 부적합합니다.",
    ), sub_note=dte_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "가치투자의 아버지", "벤저민 그레이엄",
        "안전마진 · 정통 저PER·저PBR 가치투자",
        "그레이엄-뉴먼 파트너십 연복리 약 20% · 《현명한 투자자》 저자",
        "내재가치(이익·순자산)보다 현저히 싼 가격(PER 15배 이하, PBR 1.5배 이하)에 매수하여 가격 자체에서 안전마진을 확보합니다.",
        "유동비율 2.0배 이상·연속 흑자·저부채 3중 방어막으로 가치 함정과 도산 리스크를 철저히 차단합니다.",
        c, d,
    ))

    # 5. 조엘 그린블라트
    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "15% 이상", 35, 15, 10, 6, True, (
        "투입 자본 대비 압도적 이익을 뽑아내는 마법공식 '좋은 기업'입니다.",
        "자본비용을 상회하는 양호한 투하자본수익률입니다.",
        "평범한 자본효율성으로 마법공식 상위권은 아닙니다.",
        "투하자본 대비 수익성이 낮아 매력이 떨어집니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, "EV / EBITDA (이익수익률)", m.get("ev_ebitda"), "{:.1f}배", "10배 이하", 35, 10, 15, 22, False, (
        "기업 현금창출력 대비 매우 '싼 가격'에 거래되고 있습니다.",
        "현금창출력 대비 적정 가격대입니다.",
        "다소 비싼 배수로 마법공식 저평가 매력이 약합니다.",
        "기업가치 배수가 높아 마법공식 가격 기준에 미달합니다.",
    ), sub_note="기업가치(EV) / TTM EBITDA", require_positive=True))
    c.append(tiered_check(d, "이자보상배율 (재무 안전성)", m.get("interest_cov"), "{:.1f}배", "6.0배 이상", 15, 6.0, 3.5, 1.5, True, (
        "낮은 EV/EBITDA가 부실 때문이 아닌 진짜 저평가임을 뒷받침합니다.",
        "안정적인 이자 상환 여력을 보유했습니다.",
        "이자 부담이 다소 있어 부채 구조 점검이 필요합니다.",
        "이자보상배율이 낮아 저EV/EBITDA가 가치 함정일 위험이 큽니다.",
    ), sub_note=ic_note, is_risk=True))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "80% 이상", 15, 80, 60, 35, True, (
        "높은 ROIC가 회계 착시가 아닌 실제 현금 유입으로 검증되었습니다.",
        "양호한 현금 회수 구조를 갖췄습니다.",
        "이익 대비 현금 전환이 다소 지연되고 있습니다.",
        "장부상 이익 대비 실제 현금이 부족해 이익의 질 위험이 있습니다.",
    ), sub_note=cc_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "고담 캐피털", "조엘 그린블라트",
        "마법공식 (고ROIC + 저EV/EBITDA)",
        "1985~1994년 고담 캐피털 연복리 50% (경비 차감 전) · 《마법공식》 저자",
        "자본수익률(ROIC)이 높은 '좋은 기업'을 기업가치 대비 이익(EV/EBITDA)이 '싼 가격'에 체계적으로 선별합니다.",
        "싼 가격의 함정(부실 기업)을 거르기 위해 이자보상배율과 현금전환율(FCF/순이익)로 이익의 질을 검증합니다.",
        c, d,
    ))

    # 6. 스탠리 드러켄밀러
    d, c = [], []
    c.append(tiered_check(d, "순이익 성장률 (이익 모멘텀)", m.get("earn_growth"), "{:.1f}%", "18% 이상", 25, 18, 10, 3, True, (
        "주가를 강력하게 끌어올리는 폭발적 실적 모멘텀 구간입니다.",
        "견조한 이익 확대 추세가 이어지고 있습니다.",
        "이익 모멘텀이 둔화되어 추세 탄력이 약합니다.",
        "이익 역성장 구간으로 모멘텀 투자 기준에 부합하지 않습니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "15% 이상", 20, 15, 8, 3, True, (
        "산업 패러다임 변화를 주도하는 강력한 탑라인(매출) 확장입니다.",
        "양호한 외형 성장세를 유지 중입니다.",
        "성장이 완만해 강력한 구조적 수혜주로 보긴 어렵습니다.",
        "매출 정체·축소 구간으로 비중 확대 근거가 약합니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "15% 이상", 20, 15, 10, 6, True, (
        "유동성 장세가 끝나도 살아남는 압도적 자본효율성입니다.",
        "건전한 자본수익률을 유지하고 있습니다.",
        "보통 수준의 자본효율입니다.",
        "자본효율이 낮아 경기 전환 시 실적 방어가 어렵습니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, "순차입금 / EBITDA (유동성 충격 방어)", m.get("net_debt_ebitda"), "{:.2f}배", "1.5배 이하", 20, 1.5, 2.5, 4.0, False, (
        "금리 인상·유동성 축소 국면에서도 훼손되지 않는 탄탄한 재무 체력입니다.",
        "감당 가능한 레버리지로 매크로 내성이 양호합니다.",
        "유동성 긴축 시 재무 부담이 부각될 수 있는 수준입니다.",
        "과도한 순부채로 긴축 사이클에서 큰 손실 위험이 큽니다.",
    ), sub_note=nd_ebitda_note, is_risk=True))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "80% 이상", 15, 80, 60, 35, True, (
        "이익 성장이 실제 현금흐름으로 뒷받침되는 진짜 펀더멘털 추세입니다.",
        "대체로 양호한 현금 회수 구조입니다.",
        "성장 대비 현금 회수가 다소 뒤처지고 있습니다.",
        "현금 없는 이익 성장으로 추세 반전 시 급락 리스크가 큽니다.",
    ), sub_note=cc_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_TOP10, "듀케인 캐피털", "스탠리 드러켄밀러",
        "실적 모멘텀 · 자본효율 · 유동성 리스크 통제",
        "1981~2010년 연복리 30% · 30년 동안 연간 마이너스 수익률 0회",
        "18개월 앞의 이익 가속(매출·순이익 성장)과 높은 ROIC를 결합해 확신 있는 구조적 성장 리더에 집중 투자합니다.",
        "30년 무손실의 핵심인 자본 보존 원칙: 순차입금/EBITDA와 현금전환율로 유동성 긴축 시 무너질 허약한 성장주를 사전에 배제합니다.",
        c, d,
    ))

    # 7. 테리 스미스
    d, c = [], []
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "50% 이상", 25, 50, 38, 25, True, (
        "독보적 브랜드·기술력 기반의 펀드스미스급 초고마진 비즈니스입니다.",
        "우수한 마진율이나 최상위 초우량 기준엔 소폭 미달합니다.",
        "원가 비중이 다소 높은 산업 구조입니다.",
        "박리다매 구조로 장기 복리 초우량주 기준과 맞지 않습니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "20% 이상", 25, 20, 14, 9, True, (
        "최상위권 투하자본수익률로 장기 복리 효과가 압도적입니다.",
        "우수한 자본효율성을 꾸준히 유지하고 있습니다.",
        "평범한 수준으로 초우량주 기준에는 미달합니다.",
        "자본수익성이 낮아 장기 복리 효과가 제한적입니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "85% 이상", 20, 85, 65, 45, True, (
        "이익 대부분이 현금으로 회수되어 재투자 여력이 탁월합니다.",
        "준수한 현금전환율입니다.",
        "현금 회수 효율이 보통 수준입니다.",
        "장부 이익 대비 실제 현금 유입이 부족합니다.",
    ), sub_note=cc_note))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "70% 이하", 15, 70, 110, 170, False, (
        "빚에 의존하지 않는 깨끗한 재무상태표입니다.",
        "안정적인 범위의 부채를 보유하고 있습니다.",
        "차입금 의존도가 다소 있습니다.",
        "레버리지 비율이 높아 펀드스미스의 무리한 차입 회피 원칙에 어긋납니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, "이자보상배율 (재무 안전판)", m.get("interest_cov"), "{:.1f}배", "10.0배 이상", 15, 10.0, 6.0, 3.0, True, (
        "금리 충격이 와도 이자 부담이 미미한 초우량 재무 방어력입니다.",
        "충분한 이자 지급 여력을 확보했습니다.",
        "금리 상승 시 이익 잠식 가능성을 점검해야 합니다.",
        "이자보상배율이 낮아 장기 보유 시 재무 리스크가 존재합니다.",
    ), sub_note=ic_note, is_risk=True))
    experts.append(build_expert_result(
        "유럽", "🇬🇧", GROUP_TOP10, "펀드스미스 (영국)", "테리 스미스",
        "초우량주 장기복리 · 고ROIC · 고현금전환",
        "2010년 설립 이후 연복리 약 15% · '영국의 워런 버핏'",
        "'좋은 기업을 사라, 비싸게 사지 마라, 아무것도 하지 마라' 철학으로 초고마진·고ROIC·고현금전환율 기업만 선별합니다.",
        "경기 순환·레버리지 리스크를 피하기 위해 낮은 차입금비율과 10배 이상의 이자보상배율을 엄격히 요구합니다.",
        c, d,
    ))

    # 8. 앙드레 코스톨라니
    d, c = [], []
    c.append(tiered_check(d, "선행 PER (Forward)", m.get("f_pe"), "{:.1f}배", "16배 이하", 25, 16, 22, 30, False, (
        "향후 실적 대비 대중의 과열이 없는 매력적 가격대입니다.",
        "합리적인 선행 밸류에이션 구간입니다.",
        "낙관론이 꽤 반영된 구간입니다.",
        "기대감이 과도하게 높아 변동성 리스크가 큽니다.",
    ), sub_note="월가 향후 12개월 예상 실적 기준", require_positive=True))
    c.append(tiered_check(d, "52주 고점 대비 조정폭", m.get("drawdown_52w"), "{:.1f}%", "15% 이상 조정", 30, 15, 8, 3, True, (
        "충분한 가격 조정을 거쳐 소신파가 역발상 매집을 검토할 구간입니다.",
        "고점 대비 소폭 눌림목 구간에 있습니다.",
        "고점 부근에서 거래되고 있어 역발상 매력은 적습니다.",
        "신고가 인근 과열권으로 뇌동파 추격 매수 위험이 큽니다.",
    ), sub_note=high_52w_note))
    c.append(streak_check(d, "연속 순이익 흑자 (망하지 않을 체력)", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 25,
        "가격 조정 속에서도 망하지 않고 이익을 내는 탄탄한 본질가치입니다.",
        "일부 기복이 있으나 기본적인 이익 체력은 유지했습니다.",
        "적자가 잦아 단순 낙폭 과대 매수는 '떨어지는 칼날' 위험이 큽니다.", is_risk=True))
    c.append(tiered_check(d, "유동비율 (인내 기간 생존력)", m.get("curr_r"), "{:.2f}배", "1.5배 이상", 20, 1.5, 1.2, 1.0, True, (
        "주가 반등을 기다리는 동안 유동성 위기 없이 버틸 체력이 충분합니다.",
        "단기 지급 여력이 안정적입니다.",
        "단기 유동성 여유가 다소 빠듯합니다.",
        "유동비율이 1배 미만으로 장기 보유 중 유상증자·위기 위험이 있습니다.",
    ), sub_note="유동자산 / 유동부채", is_risk=True))
    experts.append(build_expert_result(
        "유럽", "🇩🇪", GROUP_TOP10, "유럽 증시의 전설", "앙드레 코스톨라니",
        "역발상 조정매수 · 본질가치 인내 투자",
        "70년 투자 경력 · 《돈, 뜨겁게 사랑하고 차갑게 다루어라》 저자",
        "대중이 열광하는 신고가 추격을 피하고, 선행 PER이 합리적이면서 52주 고점 대비 충분히 조정받은 소신파 매집 구간을 노립니다.",
        "단순 낙폭과대 부실주(떨어지는 칼날)를 피하기 위해 연속 흑자 이력과 단기 유동비율로 생존 체력을 검증합니다.",
        c, d,
    ))

    # 9. 기요하라 다쓰로
    d, c = [], []
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m.get("net_cash_ratio"), "{:.1f}%", "30% 이상", 35, 30, 12, 0, True, (
        "시가총액의 상당 부분을 순현금이 차지하는 극강의 안전마진입니다.",
        "순현금 여력이 양호해 재무 방어력이 높습니다.",
        "순현금 상태이긴 하나 초저평가 기준에는 못 미칩니다.",
        "순차입 구조로 기요하라식 순현금 투자 대상이 아닙니다.",
    ), sub_note="현금·단기투자 - 유이자차입금"))
    c.append(tiered_check(d, "PER (TTM)", pe_val, "{:.1f}배", "12배 이하", 25, 12, 17, 25, False, (
        "순현금 가치와 본업 이익 모두 저평가 영역입니다.",
        "적정 수준의 이익 배수입니다.",
        "다소 높은 주가수익비율입니다.",
        "저평가 매력이 부족합니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "10% 이상", 20, 10, 6, 3, True, (
        "단순 현금 부자가 아니라 본업 수익성까지 훌륭합니다.",
        "안정적인 흑자 본업을 영위하고 있습니다.",
        "본업 마진이 다소 얇아 가치 함정 여부를 점검해야 합니다.",
        "본업 경쟁력이 약합니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "40% 이하", 20, 40, 80, 140, False, (
        "무차입에 가까운 초보수적 재무로 하락장에서도 원금 방어력이 탁월합니다.",
        "차입 부담이 낮아 재무적으로 안전합니다.",
        "차입금이 다소 있어 순현금 전략 취지에 약합니다.",
        "부채 비중이 높아 보수적 자산가치 기준에 미달합니다.",
    ), sub_note=dte_note, is_risk=True))
    experts.append(build_expert_result(
        "일본", "🇯🇵", GROUP_TOP10, "타워 투자고문", "기요하라 다쓰로",
        "순현금비율(Net Cash) · 초저평가 가치주",
        "25년 운용 수익률 93배(연복리 약 20%) · 일본 최고 납세 펀드매니저",
        "시가총액 대비 순현금 비중이 높고 저PER·흑자 본업을 갖춘 극단적 저평가 종목을 발굴합니다.",
        "차입금비율 40% 이하와 순현금 안전마진으로 폭락장에서도 기업 가치 하방을 견고하게 방어합니다.",
        c, d,
    ))

    # 10. 이채원
    d, c = [], []
    c.append(tiered_check(d, "PBR (자산가치)", pbr_val, "{:.2f}배", "1.0배 이하", 25, 1.0, 1.4, 2.0, False, (
        "청산가치 이하로 거래되는 전형적인 한국형 저PBR 가치주입니다.",
        "순자산 대비 부담이 적은 가격대입니다.",
        "자산가치 대비 어느 정도 프리미엄이 형성되어 있습니다.",
        "저PBR 자산가치 투자 관점에서는 비싼 영역입니다.",
    ), sub_note=f"기준일 {m.get('bs_date', '-')}", require_positive=True))
    c.append(tiered_check(d, "PER (TTM)", pe_val, "{:.1f}배", "10배 이하", 20, 10, 15, 22, False, (
        "수익가치 측면에서도 확실한 저평가 매력을 갖췄습니다.",
        "이익 대비 무난한 가격대입니다.",
        "보수적 가치투자 기준보다 주가가 높습니다.",
        "이익 대비 고평가 구간입니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m.get("net_cash_ratio"), "{:.1f}%", "15% 이상", 20, 15, 0, -15, True, (
        "차입금을 다 갚고도 시총 대비 넉넉한 순현금이 하방을 지킵니다.",
        "순현금 상태이거나 차입금 부담이 거의 없습니다.",
        "소폭의 순차입 상태이나 관리 가능한 수준입니다.",
        "순차입금 비중이 높아 자산 안전마진이 약합니다.",
    ), sub_note="현금·단기투자 - 유이자차입금"))
    c.append(tiered_check(d, "배당수익률 (최근 12개월)", m.get("div_yield_pct"), "{:.2f}%", "3.0% 이상", 15, 3.0, 1.8, 0.8, True, (
        "제값 받을 때까지 기다리는 동안 든든한 현금 배당을 제공합니다.",
        "무난한 수준의 배당을 지급하고 있습니다.",
        "배당 수익률이 낮아 장기 보유 시 인내 비용이 큽니다.",
        "배당이 거의 없거나 무배당 상태입니다.",
    ), sub_note=m.get("div_source", "")))
    c.append(tiered_check(d, "총부채비율 (한국식 부채/자본)", m.get("dte_liab"), "{:.1f}%", "100% 이하", 10, 100, 150, 220, False, (
        "한국식 총부채비율 100% 이하의 매우 보수적이고 안전한 재무구조입니다.",
        "무난한 수준의 총부채비율입니다.",
        "총부채 부담이 다소 있어 경기 침체 시 점검이 필요합니다.",
        "총부채비율이 높아 자산가치 훼손 리스크가 큽니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(streak_check(d, "연속 순이익 흑자 (가치 함정 방지)", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 10,
        "꾸준한 흑자 본업으로 '싸기만 한 가치 함정'이 아님을 증명했습니다.",
        "대체로 흑자이나 일부 연도 기복이 있었습니다.",
        "적자가 반복되어 저PBR이 가치 함정일 가능성이 높습니다.", is_risk=True))
    experts.append(build_expert_result(
        "한국", "🇰🇷", GROUP_TOP10, "라이프자산운용 의장", "이채원",
        "한국형 저PBR · 순현금 · 배당 안전마진",
        "한국 가치투자 1세대 · 한국밸류10년투자펀드 장기 우수 성과",
        "저PBR·저PER·순현금·배당수익률 4박자로 자산가치 대비 현저히 저평가된 우량 기업을 발굴합니다.",
        "한국식 총부채비율 100% 이하와 연속 흑자 검증으로 '싸기만 하고 못 오르는 가치 함정'을 방지합니다.",
        c, d,
    ))

    # ═════════════════════════════════════════════════════════════════════════
    # [그룹 2] 전세계 연수익률 10%+ 애널리스트 TOP 7 (7명)
    # ═════════════════════════════════════════════════════════════════════════

    # 11. 할란 수르 (J.P. Morgan)
    d, c = [], []
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "15% 이상", 25, 15, 9, 3, True, (
        "AI·인프라·구조적 수요 확장을 입증하는 최상위 탑라인 성장입니다.",
        "견조한 외형 성장세를 유지하고 있습니다.",
        "성장세가 완만해 주도주 탄력은 약합니다.",
        "매출 역성장 또는 정체 구간입니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "50% 이상", 20, 50, 38, 25, True, (
        "기술 장벽과 독점 공급 지위가 반영된 초고마진 구조입니다.",
        "경쟁력 있는 제품 마진을 유지 중입니다.",
        "원가·경쟁 압박으로 마진이 다소 얇습니다.",
        "저마진 구조로 사이클 하강 시 타격이 큽니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "18% 이상", 20, 18, 12, 7, True, (
        "대규모 설비투자(CapEx)를 집행하고도 압도적 자본수익을 창출합니다.",
        "양호한 자본배분 효율성을 보여줍니다.",
        "자본효율이 평범한 수준입니다.",
        "투자 대비 수익성이 낮아 밸류 재평가가 어렵습니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"FCF 마진 ({mode_tag})", fcfm_v, "{:.1f}%", "18% 이상", 20, 18, 10, 4, True, (
        "매출의 18% 이상이 실제 잉여현금으로 남는 최상급 현금창출력입니다.",
        "안정적으로 잉여현금을 쌓고 있습니다.",
        "설비투자 부담으로 FCF 여력이 다소 얇습니다.",
        "FCF가 부족해 업황 변동 시 자금 압박 위험이 있습니다.",
    ), sub_note=fcfm_note, is_risk=True))
    c.append(tiered_check(d, "순차입금 / EBITDA (사이클 방어)", m.get("net_debt_ebitda"), "{:.2f}배", "1.5배 이하", 15, 1.5, 2.5, 4.0, False, (
        "업황 다운사이클이 와도 버틸 수 있는 탄탄한 순현금·저부채 구조입니다.",
        "관리 가능한 수준의 순부채입니다.",
        "사이클 둔화 시 부채 부담이 부각될 수 있습니다.",
        "레버리지가 높아 업황 침체 시 실적·주가 충격이 큽니다.",
    ), sub_note=nd_ebitda_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "J.P. Morgan", "할란 수르",
        "AI·반도체 구조적 성장 · 고마진 · FCF 체력",
        "TipRanks 연평균 수익률 +35%대 · 적중률 62%+ (월가 최상위권)",
        "구조적 수요(AI·데이터센터 등)가 이끄는 매출 성장과 높은 매출총이익률·ROIC를 결합해 섹터 1등 리더를 선별합니다.",
        "대규모 CapEx 사이클의 과잉투자 리스크를 걸러내기 위해 FCF 마진과 순차입금/EBITDA를 핵심 안전장치로 확인합니다.",
        c, d,
    ))

    # 12. 스테이시 라스곤 (Bernstein)
    d, c = [], []
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "20% 이상", 25, 20, 13, 6, True, (
        "사이클 변동 속에서도 압도적 영업 레버리지를 증명한 수익 체력입니다.",
        "양호한 본업 수익성을 유지하고 있습니다.",
        "마진이 얇아 재고 조정·단가 하락 시 이익 변동이 큽니다.",
        "영업이익률이 낮아 구조적 경쟁력 점검이 필요합니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "선행 PER (Forward · 기대치 검증)", m.get("f_pe"), "{:.1f}배", "22배 이하", 20, 22, 30, 42, False, (
        "향후 실적 추정치 대비 과도한 거품이 없는 합리적 밸류에이션입니다.",
        "성장 프리미엄을 감안하면 수용 가능한 선행 배수입니다.",
        "낙관적 컨센서스가 상당히 선반영된 구간입니다.",
        "선행 PER이 과열되어 작은 실적 미스에도 급락 위험이 큽니다.",
    ), sub_note="월가 향후 12개월 예상 실적 기준", require_positive=True))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "85% 이상", 20, 85, 65, 40, True, (
        "재고 누적이나 매출채권 부풀리기 없이 이익이 현금으로 직결됩니다.",
        "안정적인 현금 회수 흐름을 보입니다.",
        "운전자본 부담으로 현금 전환이 다소 더딥니다.",
        "장부 이익과 실제 현금 괴리가 커 실적 신뢰도 점검이 필요합니다.",
    ), sub_note=cc_note))
    c.append(tiered_check(d, "순차입금 / EBITDA (하강기 방어)", m.get("net_debt_ebitda"), "{:.2f}배", "1.5배 이하", 20, 1.5, 2.5, 4.0, False, (
        "재고 조정·업황 하강기에도 재무 압박 없이 버틸 수 있는 체력입니다.",
        "적정 범위의 순차입 구조입니다.",
        "하강 사이클 진입 시 부채 부담이 커질 수 있습니다.",
        "고부채 구조로 업황 꺾임 시 급격한 밸류에이션 붕괴 위험이 큽니다.",
    ), sub_note=nd_ebitda_note, is_risk=True))
    c.append(tiered_check(d, "유동비율 (운전자본 방어)", m.get("curr_r"), "{:.2f}배", "1.5배 이상", 15, 1.5, 1.2, 1.0, True, (
        "재고 변동과 단기 결제 부담을 충분히 흡수할 유동성을 갖췄습니다.",
        "안정적인 단기 지급 여력입니다.",
        "단기 유동성 여유가 다소 빠듯합니다.",
        "유동성 부족으로 업황 급변 시 단기 자금 압박 위험이 큽니다.",
    ), sub_note="유동자산 / 유동부채", is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "Sanford C. Bernstein", "스테이시 라스곤",
        "정밀 사이클 분석 · 영업이익률 · 밸류 규율",
        "TipRanks 연평균 수익률 +21~29% · 반도체 리서치 대표 스타 애널리스트",
        "화려한 스토리보다 실제 영업이익률, 선행 PER 밸류에이션, 현금전환율 등 냉철한 펀더멘털 숫자로 종목을 검증합니다.",
        "반도체·제조 사이클 고점 물림을 막기 위해 순차입금/EBITDA와 유동비율로 하강기 생존력을 철저히 점검합니다.",
        c, d,
    ))

    # 13. 존 빈 (KeyBanc)
    d, c = [], []
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "15% 이상", 25, 15, 8, 3, True, (
        "공급망 수요 확장이 실적으로 확인되는 강한 매출 성장입니다.",
        "꾸준한 외형 성장이 이어지고 있습니다.",
        "외형 성장 속도가 완만한 편입니다.",
        "매출 정체·역성장으로 공급망 모멘텀이 약합니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, "순이익 성장률", m.get("earn_growth"), "{:.1f}%", "15% 이상", 20, 15, 8, 2, True, (
        "매출 성장과 함께 이익 레버리지가 강력하게 작동하고 있습니다.",
        "안정적인 이익 성장 흐름입니다.",
        "이익 성장 탄력이 다소 둔화되었습니다.",
        "이익 감소 구간으로 목표가 상향 동력이 부족합니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "45% 이상", 20, 45, 33, 22, True, (
        "공급망 내 협상력과 제품 믹스 개선이 돋보이는 고마진입니다.",
        "양호한 제품 수익성을 확보했습니다.",
        "원가 부담으로 마진 방어력이 보통입니다.",
        "낮은 매출총이익률로 단가 인하 압력에 취약합니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, "PEG 비율 (과열 추격 차단)", m.get("peg"), "{:.2f}", "1.5 이하", 20, 1.5, 2.2, 3.0, False, (
        "성장 속도 대비 밸류에이션 부담이 적어 상승 여력이 큽니다.",
        "성장주 기준에서 합리적인 가격대입니다.",
        "기대감이 주가에 상당 부분 반영되었습니다.",
        "성장률 대비 주가가 과열되어 변동성 리스크가 큽니다.",
    ), sub_note=f"PER {pe_val:.1f}배 기준" if pe_val else "", require_positive=True, is_risk=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "80% 이하", 15, 80, 130, 200, False, (
        "건전한 재무구조로 수요 변동 시에도 안정적입니다.",
        "관리 가능한 차입 수준입니다.",
        "차입금 비중이 다소 높은 편입니다.",
        "고부채로 금리·수요 충격 시 하락 폭이 커질 수 있습니다.",
    ), sub_note=dte_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "KeyBanc Capital Markets", "존 빈",
        "공급망 실적 검증 · 매출/이익 가속 · GARP",
        "TipRanks 연평균 수익률 +24~32%대 · 적중률 56%+ (테크 최상위)",
        "아시아·글로벌 공급망 체크를 바탕으로 매출·순이익 성장 가속과 매출총이익률(제품 믹스) 개선이 뚜렷한 종목에 주목합니다.",
        "성장주 고점 과열과 재무 부실을 막기 위해 PEG 비율과 차입금비율로 리스크를 통제합니다.",
        c, d,
    ))

    # 14. 비벡 아리아 (Bank of America)
    d, c = [], []
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "50% 이상", 25, 50, 38, 25, True, (
        "최상위 기술 해자와 가격결정력을 갖춘 고마진 퀄리티 기업입니다.",
        "업계 상위권의 양호한 매출총이익률입니다.",
        "원가 비중이 다소 높은 구조입니다.",
        "가격결정력이 약해 경쟁 심화 시 마진이 훼손됩니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"FCF 마진 ({mode_tag})", fcfm_v, "{:.1f}%", "18% 이상", 20, 18, 10, 4, True, (
        "매출 대비 압도적인 잉여현금을 창출해 자사주·배당·R&D 여력이 풍부합니다.",
        "견조한 잉여현금흐름 마진을 유지하고 있습니다.",
        "현금흐름 마진이 다소 얇은 편입니다.",
        "FCF 마진이 낮아 자체 성장 재원 확보가 어렵습니다.",
    ), sub_note=fcfm_note))
    c.append(tiered_check(d, "선행 PER (Forward)", m.get("f_pe"), "{:.1f}배", "24배 이하", 20, 24, 32, 45, False, (
        "이익 성장 잠재력 대비 매력적인 선행 밸류에이션입니다.",
        "우량 성장주로서 수용 가능한 선행 배수입니다.",
        "향후 성장 기대가 상당히 선반영되었습니다.",
        "과도한 멀티플로 리레이팅 여력이 제한적입니다.",
    ), sub_note="월가 향후 12개월 예상 실적 기준", require_positive=True))
    c.append(tiered_check(d, "이자보상배율 (재무 안전성)", m.get("interest_cov"), "{:.1f}배", "8.0배 이상", 20, 8.0, 4.5, 2.0, True, (
        "고금리 환경에서도 이자 부담이 거의 없는 초우량 재무 체력입니다.",
        "이자 상환 여력이 안정적입니다.",
        "이자 비용 부담이 다소 존재합니다.",
        "이자보상배율이 낮아 거시 변동성에 취약합니다.",
    ), sub_note=ic_note, is_risk=True))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "80% 이상", 15, 80, 60, 35, True, (
        "순이익 대부분이 실제 현금으로 회수되는 최상급 실적의 질입니다.",
        "양호한 현금전환 흐름입니다.",
        "운전자본·투자 부담으로 현금 회수가 다소 지연됩니다.",
        "이익 대비 현금 유입이 부족해 실적 질 점검이 필요합니다.",
    ), sub_note=cc_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "Bank of America", "비벡 아리아",
        "초고마진 · FCF 퀄리티 · 선행 밸류에이션",
        "TipRanks 상위 2% · 연평균 수익률 +18~24% (BofA 대표 테크 애널리스트)",
        "AI·데이터센터·하이테크 분야에서 압도적 매출총이익률과 FCF 마진을 동시에 달성하면서 선행 PER이 합리적인 종목을 선호합니다.",
        "고성장 테크주의 재무·회계 리스크를 걸러내기 위해 이자보상배율과 현금전환율로 실적의 진짜 체력을 검증합니다.",
        c, d,
    ))

    # 15. 조셉 무어 (Morgan Stanley)
    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag})", roic_v, "{:.1f}%", "15% 이상", 25, 15, 10, 6, True, (
        "사이클을 관통하는 우수한 투하자본수익률을 증명했습니다.",
        "자본비용을 상회하는 건전한 자본효율입니다.",
        "평범한 수준의 자본수익성입니다.",
        "투하자본 대비 수익성이 낮습니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "18% 이상", 20, 18, 12, 6, True, (
        "가격과 가동률 변동에도 흔들리지 않는 견고한 본업 마진입니다.",
        "안정적인 수익성을 유지하고 있습니다.",
        "마진이 얇아 업황 변동에 민감할 수 있습니다.",
        "수익성 방어력이 취약합니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "EV / EBITDA (사이클 밸류)", m.get("ev_ebitda"), "{:.1f}배", "14배 이하", 20, 14, 20, 30, False, (
        "현금창출력 대비 합리적인 기업가치 배수로 상승 여력이 큽니다.",
        "업황과 성장성을 고려하면 적정 수준의 배수입니다.",
        "다소 높은 EV/EBITDA로 밸류 부담이 있습니다.",
        "기업가치 배수가 과열되어 조정 위험이 큽니다.",
    ), sub_note="기업가치(EV) / TTM EBITDA", require_positive=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "80% 이하", 20, 80, 130, 200, False, (
        "낮은 부채 비율로 업황 침체기에도 설비투자·R&D를 지속할 수 있습니다.",
        "안정적인 수준의 차입금입니다.",
        "차입금 비중이 다소 높아 금리·업황 변동 시 주의가 필요합니다.",
        "높은 레버리지로 사이클 하강 시 리스크가 큽니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(streak_check(d, "잉여현금흐름 4년 연속성 (흑자 연수)", m.get("fcf_pos_cnt", 0), m.get("fcf_tot_cnt", 0), 15,
        "업황 사이클 전반에 걸쳐 안정적으로 잉여현금을 창출했습니다.",
        "대부분 흑자이나 특정 연도에 투자 부담으로 변동이 있었습니다.",
        "현금 유출이 잦아 사이클 변동 리스크가 큽니다.", is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "Morgan Stanley", "조셉 무어",
        "ROIC · 영업이익률 · EV/EBITDA 균형 분석",
        "TipRanks 연평균 수익률 +20%대 · 적중률 56%+ (모건스탠리 핵심 리서치)",
        "고점 추격보다 ROIC·영업이익률의 체력과 EV/EBITDA 밸류에이션의 균형을 중시해 리스크 대비 보상 비율이 높은 종목을 고릅니다.",
        "업황 급변에 대비해 차입금비율과 다년 FCF 연속 흑자로 하방 경직성을 점검합니다.",
        c, d,
    ))

    # 16. 마크 마하니 (Evercore ISI)
    d, c = [], []
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "15% 이상", 25, 15, 9, 3, True, (
        "플랫폼·네트워크 효과가 지속 작동하는 강력한 외형 성장입니다.",
        "안정적인 성장세를 이어가고 있습니다.",
        "성숙기 진입으로 외형 탄력이 둔화되었습니다.",
        "매출 성장이 정체되거나 역성장하고 있습니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, "FCF 수익률 (TTM FCF/시총)", m.get("fcf_yield"), "{:.2f}%", "3.5% 이상", 20, 3.5, 2.0, 0.8, True, (
        "고성장 기업이면서도 시총 대비 현금흐름 수익률이 매우 매력적입니다.",
        "성장성을 고려하면 합리적인 현금흐름 밸류에이션입니다.",
        "미래 현금흐름 기대치가 주가에 상당히 선반영되었습니다.",
        "현금흐름 대비 주가 부담이 커 금리 상승 시 취약합니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 20, 15, 9, 4, True, (
        "규모의 경제가 이익으로 직결되는 우수한 플랫폼 수익성입니다.",
        "준수한 영업이익률을 유지하고 있습니다.",
        "마진이 얇아 마케팅·비용 경쟁에 노출되어 있습니다.",
        "수익성 입증이 부족한 구조입니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m.get("net_cash_ratio"), "{:.1f}%", "5% 이상", 20, 5, -10, -25, True, (
        "풍부한 순현금으로 침체기에도 자사주 매입과 신성장 투자가 가능합니다.",
        "순부채 부담이 매우 작아 안정적입니다.",
        "순차입 비중이 다소 있어 관리가 필요합니다.",
        "순차입금이 커 경기 둔화 시 재무 유연성이 떨어집니다.",
    ), sub_note="현금·단기투자 - 유이자차입금", is_risk=True))
    c.append(tiered_check(d, "시장 민감도 (Beta · 변동성 관리)", m.get("beta"), "{:.2f}", "1.20 이하", 15, 1.20, 1.50, 1.85, False, (
        "성장주임에도 시장 변동성 노출이 절제되어 장기 보유에 유리합니다.",
        "감내 가능한 수준의 시장 민감도입니다.",
        "변동성이 다소 커 분할 매수·비중 조절이 필요합니다.",
        "초고변동성 종목으로 하락장 낙폭 리스크가 매우 큽니다.",
    ), sub_note=beta_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "Evercore ISI", "마크 마하니",
        "플랫폼 매출성장 · FCF 수익률 · 변동성 통제",
        "Institutional Investor 인터넷 부문 다년 1위 · TipRanks 연평균 +12~29%",
        "20년 이상 인터넷·플랫폼 빅테크를 분석한 경험으로 매출 성장, FCF 수익률, 규모의 경제(영업이익률)를 동시에 검증합니다.",
        "닷컴버블 교훈을 반영해 순현금비율과 베타(변동성)로 거품 붕괴 시 낙폭 리스크를 사전에 통제합니다.",
        c, d,
    ))

    # 17. 댄 아이브스 (Wedbush)
    d, c = [], []
    c.append(tiered_check(d, f"매출 성장률 ({'YoY' if use_ttm else 'CAGR'})", rev_growth_v, "{:.1f}%", "18% 이상", 30, 18, 10, 4, True, (
        "AI 혁명·혁신 사이클의 핵심 수혜를 증명하는 폭발적 매출 성장입니다.",
        "확실한 성장 궤도에 올라탄 외형 확장입니다.",
        "성장세가 완만해 혁신 주도주 기준엔 다소 아쉽습니다.",
        "매출 성장 동력이 약화되었습니다.",
    ), sub_note=rev_note))
    c.append(tiered_check(d, "순이익 성장률", m.get("earn_growth"), "{:.1f}%", "18% 이상", 20, 18, 10, 3, True, (
        "수익화(Monetization)가 본격화되며 이익이 빠르게 늘고 있습니다.",
        "안정적인 이익 확대 추세입니다.",
        "이익 증가 속도가 다소 완만합니다.",
        "이익이 정체되거나 역성장 중입니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, f"매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "45% 이상", 20, 45, 32, 20, True, (
        "소프트웨어·AI·독보적 생태계 기반의 강력한 가격결정력입니다.",
        "경쟁력 있는 제품 마진 구조입니다.",
        "하드웨어·원가 비중이 다소 높은 편입니다.",
        "저마진 구조로 혁신 프리미엄을 받기 어렵습니다.",
    ), sub_note=gm_note))
    c.append(streak_check(d, "잉여현금흐름 4년 연속성 (생존 검증)", m.get("fcf_pos_cnt", 0), m.get("fcf_tot_cnt", 0), 15,
        "단순 테마가 아니라 매년 실제 현금을 벌어들이는 검증된 성장 리더입니다.",
        "대체로 흑자이나 일부 연도에 대규모 투자로 현금이 줄었습니다.",
        "지속적 현금 소진으로 유상증자·금리 상승 리스크가 큽니다.", is_risk=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "90% 이하", 15, 90, 140, 220, False, (
        "재무 부담 없이 대규모 AI·R&D 투자를 이어갈 수 있는 건전한 구조입니다.",
        "관리 가능한 수준의 부채입니다.",
        "부채 비율이 다소 높아 금리 변동에 유의해야 합니다.",
        "과도한 차입으로 성장주 조정 시 큰 하방 리스크가 있습니다.",
    ), sub_note=dte_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_ANNUAL10, "Wedbush Securities", "댄 아이브스",
        "AI·빅테크 고성장 · 수익화 · 생태계 마진",
        "TipRanks 상위 1~3% · 연평균 수익률 +15~18% (월가 대표 테크 애널리스트)",
        "메가 트렌드(AI·클라우드·플랫폼)에서 매출·순이익이 폭발하고 높은 매출총이익률로 생태계를 장악한 승자에 집중합니다.",
        "실체 없는 테마주 거품을 피하기 위해 FCF 연속 흑자와 차입금비율로 자체 자금 조달 능력을 검증합니다.",
        c, d,
    ))

    # ═════════════════════════════════════════════════════════════════════════
    # [그룹 3] 전세계 하락장 수익률 10%+ 애널리스트·전략가 TOP 5 (5명)
    # ═════════════════════════════════════════════════════════════════════════

    # 18. 마이클 버리 (Scion Asset Management)
    d, c = [], []
    c.append(tiered_check(d, "EV / EBITDA (극단적 저평가)", m.get("ev_ebitda"), "{:.1f}배", "8.0배 이하", 25, 8.0, 12.0, 18.0, False, (
        "하락장에서도 청산·인수가치 이하로 방어되는 극단적 저평가 배수입니다.",
        "합리적인 기업가치 배수로 하방이 비교적 견고합니다.",
        "버리의 딥밸류 기준보다는 다소 비싼 영역입니다.",
        "거품 위험이 있는 고배수 영역으로 하락장 노출이 큽니다.",
    ), sub_note="기업가치(EV) / TTM EBITDA", require_positive=True))
    c.append(tiered_check(d, "PBR (자산 안전마진)", pbr_val, "{:.2f}배", "1.2배 이하", 20, 1.2, 2.0, 3.5, False, (
        "장부가치에 근접하거나 밑도는 강력한 자산 하방 방어선입니다.",
        "자산가치 대비 부담이 크지 않은 수준입니다.",
        "장부가치 대비 프리미엄이 꽤 형성되어 있습니다.",
        "자산가치 대비 고평가로 하락장 멀티플 축소 위험이 큽니다.",
    ), sub_note=f"재무상태표 기준일 {m.get('bs_date', '-')}", require_positive=True))
    c.append(tiered_check(d, "FCF 수익률 (TTM FCF/시총)", m.get("fcf_yield"), "{:.2f}%", "6.0% 이상", 20, 6.0, 3.5, 1.5, True, (
        "약세장에서도 자체 현금흐름만으로 주가를 방어할 압도적 FCF 수익률입니다.",
        "양호한 현금흐름 기반 밸류에이션입니다.",
        "현금흐름 수익률이 낮아 하락장 방어력이 약합니다.",
        "현금창출력 대비 시총이 과도해 버블 붕괴 위험이 큽니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, "차입금비율 (신용 위기 방어)", m.get("dte_debt"), "{:.1f}%", "50% 이하", 20, 50, 90, 150, False, (
        "신용 경색과 금융위기급 충격에도 파산 걱정이 없는 저부채 구조입니다.",
        "안정적인 부채 수준입니다.",
        "부채 비율이 높아 경기 침체 시 신용 리스크가 커집니다.",
        "과도한 레버리지로 하락장 공매도 타깃이 되기 쉬운 구조입니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, f"현금전환율 (회계 거품 감별 · {mode_tag})", cc_v, "{:.1f}%", "85% 이상", 15, 85, 65, 40, True, (
        "회계적 이익 부풀리기 없이 실제 현금이 들어오는 투명한 재무입니다.",
        "양호한 현금 회수 구조입니다.",
        "장부 이익 대비 현금이 덜 들어와 정밀 점검이 필요합니다.",
        "이익과 현금 괴리가 커 회계 리스크·버블 경고가 울립니다.",
    ), sub_note=cc_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_BEAR10, "Scion Asset Management", "마이클 버리",
        "딥밸류 · 버블 차단 · 재무/회계 정밀 감별",
        "2008 금융위기 빅쇼트 누적 +489% · 닷컴버블 약세장(+55%, +16%) 압도적 수익",
        "대중의 버블을 피하고 EV/EBITDA·PBR·FCF 수익률이 극단적으로 싼(하방이 막힌) 딥밸류 종목만 선별합니다.",
        "차입금비율 50% 이하와 현금전환율(FCF/순이익) 정밀 검증으로 신용 경색·회계 거품 붕괴 리스크를 사전 차단합니다.",
        c, d,
    ))

    # 19. 하워드 막스 (Oaktree Capital)
    d, c = [], []
    c.append(tiered_check(d, "FCF 수익률 (하방 방어력)", m.get("fcf_yield"), "{:.2f}%", "5.0% 이상", 20, 5.0, 3.0, 1.2, True, (
        "시장 공포 속에서도 자체 현금흐름이 주가 하방을 탄탄히 지지합니다.",
        "합리적인 현금흐름 수익률입니다.",
        "밸류에이션 완충재가 다소 얇습니다.",
        "기대감 위주의 고평가로 하락장 방어가 어렵습니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, "순현금비율 (위기 대응 탄약)", m.get("net_cash_ratio"), "{:.1f}%", "10% 이상", 20, 10, 0, -15, True, (
        "넉넉한 순현금을 보유해 크레딧 위기에서도 오히려 기회를 잡을 체력입니다.",
        "순현금 또는 순차입 부담이 미미한 상태입니다.",
        "소폭의 순차입 상태로 금리 상승기 점검이 필요합니다.",
        "순차입 비중이 커 신용 경색 시 가장 먼저 흔들릴 수 있습니다.",
    ), sub_note="현금·단기투자 - 유이자차입금"))
    c.append(tiered_check(d, "이자보상배율 (크레딧 생존 핵심)", m.get("interest_cov"), "{:.1f}배", "8.0배 이상", 20, 8.0, 4.5, 2.0, True, (
        "금리 급등·경기 침체에도 채무불이행 가능성이 극히 낮은 우량 크레딧입니다.",
        "안정적인 이자 상환 능력을 갖췄습니다.",
        "경기 하강 시 이자 부담이 가중될 수 있습니다.",
        "크레딧 리스크가 높아 하락장 방어 원칙에 부적합합니다.",
    ), sub_note=ic_note, is_risk=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "60% 이하", 15, 60, 100, 160, False, (
        "레버리지를 자제한 보수적 자본 구조로 사이클 하강기를 무사히 넘깁니다.",
        "적정 범위의 차입 수준입니다.",
        "부채 비율이 다소 높아 사이클 반전 시 주의가 필요합니다.",
        "과도한 레버리지로 하락장에서 치명적 손실 위험이 큽니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, "영업현금흐름 / 총부채", m.get("ocf_to_liab"), "{:.1f}%", "25% 이상", 15, 25, 15, 8, True, (
        "본업 현금 유입 속도가 총부채 대비 매우 빨라 상환 안정성이 탁월합니다.",
        "안정적인 부채 상환 현금흐름입니다.",
        "부채 대비 현금 유입 속도가 다소 느립니다.",
        "총부채 대비 현금 상환 능력이 취약해 침체기 위험이 큽니다.",
    ), sub_note=ocf_liab_note, is_risk=True))
    c.append(streak_check(d, "연속 순이익 흑자 (사이클 내구성)", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 10,
        "시장 사이클을 거치며 전 기간 흑자를 지켜낸 내구성입니다.",
        "대체로 흑자이나 일부 변동이 있었습니다.",
        "적자 빈도가 높아 리스크 통제 관점에서 부적합합니다.", is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_BEAR10, "Oaktree Capital", "하워드 막스",
        "리스크 통제 최우선 · 크레딧 안전성 · 사이클 방어",
        "2008 금융위기 이후 부실채권 펀드 대박 수익 · 오크트리 장기 연복리 약 19%",
        "'손실을 피하면 수익은 저절로 따라온다'는 2차적 사고로 FCF 수익률과 순현금 기반의 보수적 가치 투자를 지향합니다.",
        "크레딧 전문가답게 이자보상배율·차입금비율·영업현금흐름/총부채·연속 흑자 4중 크레딧 방어선으로 영구 손실을 차단합니다.",
        c, d,
    ))

    # 20. 세스 클라만 (Baupost Group)
    d, c = [], []
    c.append(tiered_check(d, "PBR (절대 안전마진)", pbr_val, "{:.2f}배", "1.2배 이하", 20, 1.2, 1.8, 3.0, False, (
        "순자산 대비 할인된 가격으로 하락장 절대원금 보존에 최적화됐습니다.",
        "자산가치 대비 합리적인 가격대입니다.",
        "자산 대비 프리미엄이 붙어 안전마진이 축소됐습니다.",
        "장부가치 대비 고평가로 안전마진 원칙에 어긋납니다.",
    ), sub_note=f"재무상태표 기준일 {m.get('bs_date', '-')}", require_positive=True))
    c.append(tiered_check(d, "PER (TTM)", pe_val, "{:.1f}배", "13배 이하", 15, 13, 18, 25, False, (
        "보수적 이익 기준에서도 확실히 저렴한 안전마진 구간입니다.",
        "무난한 수익 밸류에이션입니다.",
        "다소 높은 배수로 약세장 멀티플 압박에 노출됩니다.",
        "고평가 구간으로 원금 보존 관점에서 부담스럽습니다.",
    ), sub_note="시가총액 / TTM 순이익", require_positive=True))
    c.append(tiered_check(d, "FCF 수익률 (TTM FCF/시총)", m.get("fcf_yield"), "{:.2f}%", "5.5% 이상", 20, 5.5, 3.2, 1.5, True, (
        "풍부한 잉여현금흐름이 약세장에서도 확실한 내재가치 바닥을 형성합니다.",
        "양호한 현금흐름 수익률입니다.",
        "현금흐름 안전마진이 얇은 편입니다.",
        "현금창출력 대비 시총이 높아 하방 방어가 어렵습니다.",
    ), sub_note="TTM 잉여현금흐름 / 시가총액"))
    c.append(tiered_check(d, "순현금비율 ((현금-차입금)/시총)", m.get("net_cash_ratio"), "{:.1f}%", "15% 이상", 20, 15, 0, -15, True, (
        "시총의 상당 부분을 순현금이 뒷받침해 최악의 폭락장에도 흔들리지 않습니다.",
        "순현금 상태이거나 순부채 부담이 매우 낮습니다.",
        "소폭의 순차입 상태로 방어력이 다소 약화됩니다.",
        "순차입금이 커 절대원금 보존 기준에 부적합합니다.",
    ), sub_note="현금·단기투자 - 유이자차입금", is_risk=True))
    c.append(tiered_check(d, "유동비율 (단기 지급여력)", m.get("curr_r"), "{:.2f}배", "1.8배 이상", 15, 1.8, 1.4, 1.1, True, (
        "위기 시 외부 자금 조달 없이도 스스로 버틸 강력한 단기 유동성입니다.",
        "안정적인 단기 유동성 구조입니다.",
        "단기 유동성 여유가 다소 빠듯합니다.",
        "단기 지급여력이 취약해 약세장 유동성 위기에 노출됩니다.",
    ), sub_note="유동자산 / 유동부채", is_risk=True))
    c.append(tiered_check(d, "차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "50% 이하", 10, 50, 90, 150, False, (
        "거의 무차입에 가까운 초안전 자본 구조입니다.",
        "보수적으로 관리되는 부채 수준입니다.",
        "부채 비율이 다소 높아 안전마진을 깎아먹습니다.",
        "높은 레버리지로 클라만의 절대손실 회피 기준에 미달합니다.",
    ), sub_note=dte_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_BEAR10, "Baupost Group", "세스 클라만",
        "절대 안전마진 · 순현금 방어 · 원금 최우선 보존",
        "1983년 이후 연복리 약 15~20% · 40년 중 손실 연도 단 수 차례 · 《안전마진》 저자",
        "상승장 추격보다 '얼마나 잃지 않을 수 있는가'를 최우선으로 PBR·PER·FCF 수익률에서 충분한 할인(안전마진)을 요구합니다.",
        "순현금비율·유동비율·초저부채 3중 재무 방어선으로 극심한 폭락장에서도 원금 훼손을 최소화합니다.",
        c, d,
    ))

    # 21. 짐 채노스 (Kynikos Associates)
    d, c = [], []
    c.append(tiered_check(d, f"ROIC ({mode_tag} · 자본비용 초과 검증)", roic_v, "{:.1f}%", "12% 이상", 20, 12, 8, 4, True, (
        "자본비용(WACC)을 뚜렷하게 상회하며 진짜 경제적 가치를 창출하는 사업입니다.",
        "자본비용 이상은 벌고 있는 정상적 사업 모델입니다.",
        "자본비용에 간신히 턱걸이해 가치 파괴 경계선에 있습니다.",
        "ROIC가 자본비용 미만으로 성장할수록 가치를 파괴하는 공매도 경계 대상입니다.",
    ), sub_note=roic_note))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "12% 이상", 15, 12, 7, 3, True, (
        "사업 모델의 구조적 수익성이 견고하게 입증되었습니다.",
        "안정적인 흑자 본업을 유지 중입니다.",
        "마진이 얇아 원가·금리 변동 시 적자 전환 우려가 있습니다.",
        "본업 수익성 붕괴로 구조적 부실 위험이 큽니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, f"현금전환율 (분식·이익 부풀리기 감별 · {mode_tag})", cc_v, "{:.1f}%", "85% 이상", 25, 85, 65, 40, True, (
        "장부 이익이 실제 현금으로 85% 이상 검증되어 회계 왜곡 우려가 매우 낮습니다.",
        "비교적 건강한 현금 회수 흐름입니다.",
        "이익과 현금흐름 간 괴리가 발생해 운전자본·회계 점검이 필요합니다.",
        "장부상 흑자이나 현금이 안 들어오는 전형적 회계 리스크 경고 신호입니다.",
    ), sub_note=cc_note, is_risk=True))
    c.append(tiered_check(d, "이자보상배율 (부실·도산 경보)", m.get("interest_cov"), "{:.1f}배", "6.0배 이상", 20, 6.0, 3.5, 1.5, True, (
        "이자 상환 압박이 전혀 없어 채무 위기 가능성이 극히 낮습니다.",
        "이자 비용을 무난히 감당하고 있습니다.",
        "이자 부담이 높아 실적 악화 시 유동성 경색 위험이 있습니다.",
        "영업이익으로 이자도 버거운 좀비기업 경고 구간입니다.",
    ), sub_note=ic_note, is_risk=True))
    c.append(tiered_check(d, "순차입금 / EBITDA (부채 폭탄 감별)", m.get("net_debt_ebitda"), "{:.2f}배", "2.0배 이하", 20, 2.0, 3.2, 4.5, False, (
        "현금흐름 대비 순부채가 낮아 하락장에서도 부채 폭탄 우려가 없습니다.",
        "감내 가능한 수준의 순차입 구조입니다.",
        "EBITDA 대비 부채가 높아 금리 상승 시 구조조정 압박 우려가 있습니다.",
        "과도한 순부채로 경기 침체 시 채무불이행·급락 위험이 매우 큽니다.",
    ), sub_note=nd_ebitda_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_BEAR10, "Kynikos Associates", "짐 채노스",
        "포렌식 회계 검증 · 가치파괴·부실기업 감별",
        "엔론·타이코·와이어카드 붕괴 적중 · 전세계 대표 하락장 공매도 리서치 거장",
        "공매도 대가의 시선을 역적용해 '절대 공매도 당하지 않을(회계 투명 + 자본비용 초과 ROIC)' 탄탄한 기업만 높은 점수를 부여합니다.",
        "현금전환율(FCF/순이익)·이자보상배율·순차입금/EBITDA 3대 포렌식 지표를 통해 분식회계와 좀비기업 리스크를 집중 감별합니다.",
        c, d,
    ))

    # 22. 마이크 윌슨 (Morgan Stanley)
    d, c = [], []
    c.append(tiered_check(d, f"영업이익률 (마진 방어력 · {mode_tag})", opm_v, "{:.1f}%", "18% 이상", 25, 18, 12, 6, True, (
        "인플레이션과 경기 둔화('Fire & Ice') 속에서도 이익률을 지키는 초우량 방어력입니다.",
        "양호한 영업이익률로 마진 압박을 잘 버티고 있습니다.",
        "비용 상승 시 이익 훼손 가능성이 있는 보통 마진입니다.",
        "얇은 마진 구조로 경기 침체 시 실적 급감(Earnings Recession) 위험이 큽니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "선행 PER (멀티플 축소 방어)", m.get("f_pe"), "{:.1f}배", "18배 이하", 20, 18, 24, 34, False, (
        "금리 상승으로 밸류에이션이 압축돼도 버틸 수 있는 합리적 선행 PER입니다.",
        "퀄리티를 감안하면 감내 가능한 멀티플입니다.",
        "금리 상승 시 멀티플 축소 압력을 받을 수 있는 가격대입니다.",
        "고멀티플 구간으로 긴축 하락장에서 큰 밸류에이션 조정 위험이 큽니다.",
    ), sub_note="월가 향후 12개월 예상 실적 기준", require_positive=True))
    c.append(tiered_check(d, "시장 민감도 (Beta · 하락장 방어)", m.get("beta"), "{:.2f}", "0.95 이하", 20, 0.95, 1.15, 1.45, False, (
        "지수 대비 변동성이 낮아 약세장에서도 계좌 낙폭을 효과적으로 방어합니다.",
        "시장 평균 수준의 변동성입니다.",
        "시장보다 변동성이 커 하락장 방어력은 다소 떨어집니다.",
        "고베타 종목으로 약세장 진입 시 지수 대비 훨씬 큰 낙폭 위험이 큽니다.",
    ), sub_note=beta_note, is_risk=True))
    c.append(tiered_check(d, "이자보상배율 (고금리 내성)", m.get("interest_cov"), "{:.1f}배", "8.0배 이상", 20, 8.0, 4.5, 2.0, True, (
        "연준 고금리 장기화에도 흔들리지 않는 견고한 이자 상환 여력입니다.",
        "안정적인 이자보상배율입니다.",
        "금리 부담이 실적에 점차 영향을 줄 수 있습니다.",
        "고금리 환경에서 이자 비용이 이익을 잠식할 위험이 큽니다.",
    ), sub_note=ic_note, is_risk=True))
    c.append(tiered_check(d, f"현금전환율 ({mode_tag})", cc_v, "{:.1f}%", "85% 이상", 15, 85, 65, 40, True, (
        "실적 침체기에도 실제 현금이 꾸준히 유입되는 최상급 퀄리티입니다.",
        "양호한 현금 회수 구조입니다.",
        "현금 전환 속도가 다소 둔화되어 있습니다.",
        "이익 대비 현금 창출이 부진해 방어력이 약합니다.",
    ), sub_note=cc_note, is_risk=True))
    experts.append(build_expert_result(
        "미국", "🇺🇸", GROUP_BEAR10, "Morgan Stanley CIO", "마이크 윌슨",
        "약세장 퀄리티 방어 · 마진/금리 내성 · 저베타",
        "2022년 인플레 하락장 완벽 적중 · Institutional Investor 전략가 1위",
        "긴축과 경기 둔화('Fire & Ice') 국면에서 마진 방어력이 뛰어나고 멀티플 거품이 없는 대형 퀄리티 방어주를 최우선 선정합니다.",
        "저베타(0.95 이하)·이자보상배율·현금전환율로 약세장 변동성 충격과 이익 침체(Earnings Recession) 리스크를 통제합니다.",
        c, d,
    ))

    # ═════════════════════════════════════════════════════════════════════════
    # [그룹 4] 한국 스페셜: 오건영 단장 · 윤지호 (2명)
    # ═════════════════════════════════════════════════════════════════════════

    # 23. 오건영 단장 (신한은행)
    d, c = [], []
    c.append(tiered_check(d, f"가격결정력 · 매출총이익률 ({mode_tag})", gm_v, "{:.1f}%", "40% 이상", 25, 40, 28, 18, True, (
        "물가·원가 상승분을 소비자가에 전가할 수 있는 강력한 인플레이션 방어력(가격결정력)입니다.",
        "비용 상승을 일정 부분 흡수할 수 있는 양호한 마진 구조입니다.",
        "원가 비중이 다소 높아 인플레이션 국면에서 마진 압박을 받을 수 있습니다.",
        "가격결정력이 약해 고물가·원가 상승 환경에서 수익성이 쉽게 훼손됩니다.",
    ), sub_note=gm_note))
    c.append(tiered_check(d, f"경기 둔화 방어 · 영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "15% 이상", 15, 15, 10, 5, True, (
        "성장 둔화와 변동성 장세 속에서도 본업 이익 체력을 지키는 탄탄한 수익 구조입니다.",
        "무난한 본업 마진으로 긴 호흡의 보유에 적합한 체력을 갖췄습니다.",
        "이익률이 얇아 경기 하강 시 실적 변동성이 커질 수 있습니다.",
        "본업 수익성이 낮아 거시경제 역풍에 버티기 어렵습니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "고금리 내성 · 차입금비율 (Debt/Equity)", m.get("dte_debt"), "{:.1f}%", "60% 이하", 25, 60, 100, 160, False, (
        "차입금 부담이 적어 고금리 장기화·자금 경색 국면에서도 흔들리지 않는 재무 체력입니다.",
        "금리 변동 속에서도 관리 가능한 안정적 수준의 부채 구조입니다.",
        "부채 비중이 다소 높아 고금리 지속 시 이자 비용 부담이 커질 수 있습니다.",
        "과도한 레버리지 구조로 고금리·신용 위기 국면에서 취약성이 큽니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(tiered_check(d, f"자생 현금창출력 · FCF 마진 ({mode_tag})", fcfm_v, "{:.1f}%", "12% 이상", 20, 12, 7, 3, True, (
        "현금 부족 시대에도 외부 차입 없이 자체적으로 풍부한 현금흐름을 창출하는 우량 체력입니다.",
        "설비투자 이후에도 꾸준히 현금이 남는 건전한 캐시플로우 구조입니다.",
        "현금흐름 여력이 얇아 대규모 투자나 경기 둔화 시 자금 여유가 빠듯할 수 있습니다.",
        "잉여현금흐름이 부족하거나 유출 상태로 외부 자금 조달 의존도가 높습니다.",
    ), sub_note=fcfm_note, is_risk=True))
    c.append(tiered_check(d, "위기 방어 완충재 · 유동비율", m.get("curr_r"), "{:.2f}배", "1.5배 이상", 15, 1.5, 1.2, 1.0, True, (
        "매크로 충격과 유동성 경색이 와도 견디고 기회를 잡을 수 있는 넉넉한 단기 안전판입니다.",
        "단기 채무 대응에 무리가 없는 안정적인 유동성입니다.",
        "단기 유동성 여유가 빠듯해 경기 침체 시 자금 관리 점검이 필요합니다.",
        "유동부채가 유동자산에 육박하거나 상회해 유동성 위기에 취약합니다.",
    ), sub_note=f"유동자산 / 유동부채 | 순현금비율 {_fmt_pct(m.get('net_cash_ratio'))}", is_risk=True))
    experts.append(build_expert_result(
        "한국", "🇰🇷", GROUP_KR_SPECIAL, "신한 프리미어 패스파인더", "오건영 단장",
        "고금리·인플레 생존력 · 가격결정력 · 현금흐름",
        "신한은행 거시경제·자산배분 대표 전문가 · 《부의 시나리오》《인플레이션에서 살아남기》 저자",
        "저금리·저물가 시대가 끝난 매크로 환경에서 인플레이션 가격결정력(매출총이익률)과 본업 마진(영업이익률)을 지키는 우량 기업을 선별합니다.",
        "고금리 장기화와 '현금 부족 시대' 리스크를 방어하기 위해 차입금비율(60% 이하)·자체 FCF 마진·단기 유동비율 3중 생존 필터를 적용합니다.",
        c, d,
    ))

    # 24. 윤지호 (전 LS증권 리서치센터장)
    d, c = [], []
    c.append(tiered_check(d, f"ROE / PBR 비율 ({mode_tag})", roe_to_pbr, "{:.1f}", "10.0 이상", 30, 10.0, 7.0, 4.5, True, (
        "자본수익성(ROE) 대비 PBR이 저평가된 핵심 리레이팅 구간입니다.",
        "수익성과 주가(PBR)의 균형이 비교적 양호합니다.",
        "수익성 대비 PBR에 프리미엄이 다소 붙어 있습니다.",
        "ROE 대비 PBR이 높아 밸류에이션 부담이 큽니다.",
    ), sub_note=f"ROE {_fmt_pct(roe_v)} / PBR {pbr_val:.2f}배" if pbr_val else ""))
    c.append(tiered_check(d, f"영업이익률 ({mode_tag})", opm_v, "{:.1f}%", "12% 이상", 20, 12, 8, 4, True, (
        "업황 변동 속에서도 이익 체력을 지켜내는 탄탄한 펀더멘털입니다.",
        "안정적인 이익률을 유지하고 있습니다.",
        "마진이 얇아 경기 하강 시 이익 변동성이 커질 수 있습니다.",
        "수익성 개선이 선행되어야 합니다.",
    ), sub_note=opm_note))
    c.append(tiered_check(d, "순이익 성장률", m.get("earn_growth"), "{:.1f}%", "12% 이상", 15, 12, 5, 0, True, (
        "주가 재평가를 이끌 강력한 이익 모멘텀이 살아 있습니다.",
        "완만한 이익 개선 흐름을 보이고 있습니다.",
        "이익 성장이 정체되어 촉매가 부족합니다.",
        "이익 역성장 구간으로 저평가 함정에 주의해야 합니다.",
    ), sub_note=ni_note))
    c.append(tiered_check(d, "배당수익률 (주주환원)", m.get("div_yield_pct"), "{:.2f}%", "2.5% 이상", 15, 2.5, 1.5, 0.5, True, (
        "적극적인 주주환원이 수치로 확인되어 할인율 축소에 유리합니다.",
        "적정 수준의 배당 정책을 유지하고 있습니다.",
        "주주환원 매력이 다소 아쉽습니다.",
        "배당 매력이 거의 없습니다.",
    ), sub_note=m.get("div_source", "")))
    c.append(tiered_check(d, "차입금비율 (재무 안전성)", m.get("dte_debt"), "{:.1f}%", "80% 이하", 10, 80, 130, 200, False, (
        "재무 부담이 낮아 주주환원(배당·자사주) 여력이 탄탄합니다.",
        "안정적인 부채 수준입니다.",
        "부채 비율이 다소 높아 주주환원 확대에 제약이 될 수 있습니다.",
        "과도한 부채로 밸류업·주주환원 여력이 약합니다.",
    ), sub_note=dte_note, is_risk=True))
    c.append(streak_check(d, "연속 순이익 흑자 (저평가 함정 방지)", m.get("ni_pos_cnt", 0), m.get("ni_tot_cnt", 0), 10,
        "전 기간 흑자 기반으로 리레이팅 신뢰도가 높습니다.",
        "대체로 흑자이나 일부 기복이 있었습니다.",
        "적자가 잦아 단순 저PBR 저평가 함정 위험이 큽니다.", is_risk=True))
    experts.append(build_expert_result(
        "한국", "🇰🇷", GROUP_KR_SPECIAL, "전 LS증권 리서치센터장", "윤지호",
        "ROE-PBR 괴리 · 본업 체력 · 주주환원",
        "여의도 대표 전략가 · 전 LS증권(이베스트투자증권) 리서치센터장",
        "자본수익성(ROE) 대비 주가(PBR)가 저평가된 괴리(ROE/PBR)에 이익 모멘텀과 적극적 주주환원이 결합된 리레이팅 종목을 발굴합니다.",
        "단순 저PBR 함정을 피하기 위해 차입금비율과 연속 순이익 흑자로 주주환원 지속 가능성과 본업 안정성을 검증합니다.",
        c, d,
    ))

    return experts
