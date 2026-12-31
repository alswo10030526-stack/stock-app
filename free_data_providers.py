from __future__ import annotations

from datetime import datetime, timedelta
import html as html_lib
import json
import re
import urllib.parse
import urllib.request

import pandas as pd

NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
}

SEC_HEADERS = {
    "User-Agent": "GlobalStockAnalyzer stockanalyzer@gmail.com",
}


def _get_json(url: str, headers: dict, timeout: float = 6.0) -> dict | list:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_num(val) -> float | None:
    if val is None:
        return None
    s = str(val).replace(",", "").replace("원", "").replace("배", "").replace("%", "").replace("USD", "").strip()
    if not s or s in ("-", "N/A", "nan", "None"):
        return None
    try:
        return float(s)
    except Exception:
        return None


def _parse_kr_money_text(txt: str | None) -> float | None:
    """'882조 7,921억', '1,279억 USD', '3조 6,268억 USD' 같은 네이버 시총 문자열을 숫자로 변환"""
    if not txt:
        return None
    s = str(txt).replace(",", "").strip()
    total = 0.0
    matched = False
    m_jo = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*조", s)
    if m_jo:
        total += float(m_jo.group(1)) * 1e12
        matched = True
    m_eok = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*억", s)
    if m_eok:
        total += float(m_eok.group(1)) * 1e8
        matched = True
    if matched:
        return total
    return _parse_num(s)


def _clean_html_summary(text: str | None) -> str:
    if not text:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", str(text), flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html_lib.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


# ─────────────────────────────────────────────────────────────────────────────
# 1. 네이버 해외주식(미국·글로벌) 무료 통합 수집기 (API 키 불필요 · 클라우드 차단 없음)
# ─────────────────────────────────────────────────────────────────────────────
def resolve_naver_world_reuters_code(ticker: str) -> str | None:
    """NVDA -> NVDA.O, MO -> MO, AAPL -> AAPL.O, 7203.T -> 7203.T 등으로 네이버 해외 reutersCode 변환"""
    tk = (ticker or "").strip().upper()
    if not tk:
        return None
    if re.search(r"\.(T|HK|L|PA|DE|TW|SS|SZ)$", tk):
        return tk
    try:
        qs = urllib.parse.urlencode({"q": tk, "target": "worldstock"})
        data = _get_json(f"https://ac.stock.naver.com/ac?{qs}", NAVER_HEADERS, timeout=4.5)
        items = data.get("items") or []
        norm_tk = tk.replace("-", " ")
        for item in items:
            code = str(item.get("code") or "").strip().upper()
            rc = str(item.get("reutersCode") or "").strip()
            if code in (tk, norm_tk) or rc.upper().split(".")[0] == tk:
                if rc:
                    return rc
        if items and items[0].get("reutersCode"):
            return str(items[0]["reutersCode"])
    except Exception:
        pass
    return tk


def fetch_naver_world_fallback(ticker: str) -> dict:
    """미국·글로벌 종목용 네이버 해외주식 무료 번들 (한글 기업개요·시세·시총·컨센서스·연간실적·1년차트)"""
    out = {
        "ok": False,
        "reuters_code": None,
        "info": {},
        "financials": pd.DataFrame(),
        "hist_1y": pd.DataFrame(),
        "consensus": {},
    }
    rc = resolve_naver_world_reuters_code(ticker)
    if not rc:
        return out
    out["reuters_code"] = rc

    info: dict = {}

    # 1) /basic (현재가, 종목명, 통화, 업종, 52주, PER, PBR, 배당)
    try:
        b = _get_json(f"https://api.stock.naver.com/stock/{urllib.parse.quote(rc)}/basic", NAVER_HEADERS, timeout=5.0)
        if isinstance(b, dict) and b.get("stockName"):
            info["krName"] = b.get("stockName")
            info["shortName"] = b.get("stockNameEng") or b.get("stockName")
            info["longName"] = b.get("stockNameEng") or b.get("stockName")
            cp = _parse_num(b.get("closePrice"))
            if cp and cp > 0:
                info["currentPrice"] = cp
                info["regularMarketPrice"] = cp
            ccy_obj = b.get("currencyType") or {}
            if ccy_obj.get("code"):
                info["currency"] = str(ccy_obj["code"]).upper()
                info["financialCurrency"] = str(ccy_obj["code"]).upper()
            ind_obj = b.get("industryCodeType") or {}
            if ind_obj.get("industryGroupKor"):
                info["sector"] = ind_obj["industryGroupKor"]
                info["industry"] = ind_obj["industryGroupKor"]
            ex_obj = b.get("stockExchangeType") or {}
            if ex_obj.get("name"):
                info["exchange"] = ex_obj["name"]
            if ex_obj.get("nationName"):
                info["country"] = ex_obj["nationName"]

            for ti in (b.get("stockItemTotalInfos") or []):
                code = ti.get("code")
                val = ti.get("value")
                if code == "highPriceOf52Weeks":
                    v = _parse_num(val)
                    if v: info["fiftyTwoWeekHigh"] = v
                elif code == "lowPriceOf52Weeks":
                    v = _parse_num(val)
                    if v: info["fiftyTwoWeekLow"] = v
                elif code == "per":
                    v = _parse_num(val)
                    if v and v > 0: info["trailingPE"] = v
                elif code == "pbr":
                    v = _parse_num(val)
                    if v and v > 0: info["priceToBook"] = v
                elif code == "dividend":
                    v = _parse_num(val)
                    if v and v > 0: info["dividendRate"] = v
                elif code == "dividendYieldRatio":
                    v = _parse_num(val)
                    if v is not None and v >= 0: info["trailingAnnualDividendYield"] = v / 100.0
                elif code == "marketValue":
                    v = _parse_kr_money_text(val)
                    if v and v > 0: info["marketCap"] = v
            out["ok"] = True
    except Exception:
        pass

    # 2) /overview (공식 한국어 기업 개요 + 정확한 시가총액 marketValueFull)
    try:
        ov = _get_json(f"https://api.stock.naver.com/stock/{urllib.parse.quote(rc)}/overview", NAVER_HEADERS, timeout=5.0)
        if isinstance(ov, dict):
            summary_txt = _clean_html_summary(ov.get("summary"))
            if summary_txt:
                info["longBusinessSummary"] = summary_txt
                info["koreanSummary"] = summary_txt
            listed = ov.get("stockItemListedInfo") or {}
            mv_full = _parse_num(listed.get("marketValueFull"))
            if mv_full and mv_full > 0:
                info["marketCap"] = mv_full
            if listed.get("currency") and not info.get("currency"):
                info["currency"] = str(listed["currency"]).upper()
            if listed.get("stockExchange") and not info.get("exchange"):
                info["exchange"] = listed["stockExchange"]
            out["ok"] = True
    except Exception:
        pass

    # 3) /integration (목표주가 컨센서스 + 보완 기업 개요)
    try:
        ig = _get_json(f"https://api.stock.naver.com/stock/{urllib.parse.quote(rc)}/integration", NAVER_HEADERS, timeout=5.0)
        if isinstance(ig, dict):
            if not info.get("longBusinessSummary") and ig.get("corporateOverview"):
                co_txt = _clean_html_summary(ig.get("corporateOverview"))
                if co_txt:
                    info["longBusinessSummary"] = co_txt
                    info["koreanSummary"] = co_txt
            ci = ig.get("consensusInfo") or {}
            t_mean = _parse_num(ci.get("priceTargetMean"))
            t_high = _parse_num(ci.get("priceTargetHigh"))
            t_low = _parse_num(ci.get("priceTargetLow"))
            r_mean = _parse_num(ci.get("recommMean"))
            if t_mean and t_mean > 0:
                info["targetMeanPrice"] = t_mean
            if t_high and t_high > 0:
                info["targetHighPrice"] = t_high
            if t_low and t_low > 0:
                info["targetLowPrice"] = t_low
            out["consensus"] = {
                "mean": t_mean,
                "high": t_high,
                "low": t_low,
                "recomm": r_mean,
            }
    except Exception:
        pass

    # 4) /finance/annual (연간 매출액·EBIT·EBITDA·세전손익·당기순이익)
    try:
        fa = _get_json(f"https://api.stock.naver.com/stock/{urllib.parse.quote(rc)}/finance/annual", NAVER_HEADERS, timeout=5.0)
        if isinstance(fa, dict):
            unit_str = str(fa.get("unit") or "")
            mult = 1e6 if "백만" in unit_str else (1e8 if "억" in unit_str else 1.0)
            titles = [str(t.get("title") or "").strip() for t in (fa.get("trTitleList") or []) if t.get("title")]
            row_map = {str(r.get("title") or "").strip(): (r.get("columns") or {}) for r in (fa.get("rowList") or [])}

            fin_rows = {
                "Total Revenue": "매출액",
                "Operating Income": "EBIT",
                "EBITDA": "EBITDA",
                "Pretax Income": "세전손익",
                "Net Income": "당기순이익",
            }
            cols_data: dict[str, dict[str, float]] = {}
            for t in titles:
                dt_iso = t.replace(".", "-")[:10]
                col_dict: dict[str, float] = {}
                for std_name, kr_key in fin_rows.items():
                    cell = (row_map.get(kr_key) or {}).get(t) or {}
                    v = _parse_num(cell.get("value"))
                    if v is not None:
                        col_dict[std_name] = v * mult
                if col_dict:
                    cols_data[dt_iso] = col_dict
            if cols_data:
                fin_df = pd.DataFrame(cols_data)
                out["financials"] = fin_df
                latest_dt = sorted(cols_data.keys())[-1]
                if "Total Revenue" in cols_data[latest_dt]:
                    info["totalRevenue"] = cols_data[latest_dt]["Total Revenue"]
                if "Total Revenue" in cols_data[latest_dt] and "Operating Income" in cols_data[latest_dt]:
                    rv = cols_data[latest_dt]["Total Revenue"]
                    ov = cols_data[latest_dt]["Operating Income"]
                    if rv > 0:
                        info["operatingMargins"] = ov / rv
    except Exception:
        pass

    # 5) 1년 일봉 차트
    try:
        end_dt = datetime.now()
        start_dt = end_dt - timedelta(days=370)
        ch_url = (
            f"https://api.stock.naver.com/chart/foreign/item/{urllib.parse.quote(rc)}/day"
            f"?startDateTime={start_dt.strftime('%Y%m%d')}0000&endDateTime={end_dt.strftime('%Y%m%d')}0000"
        )
        ch = _get_json(ch_url, NAVER_HEADERS, timeout=5.0)
        if isinstance(ch, list) and ch:
            rows = []
            for bar in ch:
                d_str = str(bar.get("localDate") or "")
                if len(d_str) == 8:
                    rows.append({
                        "Date": pd.to_datetime(d_str, format="%Y%m%d"),
                        "Open": _parse_num(bar.get("openPrice")),
                        "High": _parse_num(bar.get("highPrice")),
                        "Low": _parse_num(bar.get("lowPrice")),
                        "Close": _parse_num(bar.get("closePrice")),
                        "Volume": _parse_num(bar.get("accumulatedTradingVolume")),
                    })
            if rows:
                hdf = pd.DataFrame(rows).dropna(subset=["Close"]).set_index("Date").sort_index()
                out["hist_1y"] = hdf
    except Exception:
        pass

    out["info"] = info
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 2. 네이버 국내주식 확장 폴백 (기업 개요·재무제표·시총·밸류·1년차트)
# ─────────────────────────────────────────────────────────────────────────────
def fetch_naver_kr_full_fallback(code6: str, include_chart: bool = True) -> dict:
    """국내 종목 Yahoo 차단 시 네이버 금융만으로 기업개요·시세·재무제표·1년차트 완전 복원"""
    out = {
        "ok": False,
        "info": {},
        "financials": pd.DataFrame(),
        "balance_sheet": pd.DataFrame(),
        "hist_1y": pd.DataFrame(),
    }
    info: dict = {"currency": "KRW", "financialCurrency": "KRW", "country": "대한민국"}

    # 1) /basic
    try:
        b = _get_json(f"https://m.stock.naver.com/api/stock/{code6}/basic", NAVER_HEADERS, timeout=4.5)
        if isinstance(b, dict) and b.get("stockName"):
            info["krName"] = b["stockName"]
            info["shortName"] = b["stockName"]
            info["longName"] = b["stockName"]
            cp = _parse_num(b.get("closePrice"))
            if cp and cp > 0:
                info["currentPrice"] = cp
                info["regularMarketPrice"] = cp
            ex = b.get("stockExchangeType") or {}
            if ex.get("name"):
                info["exchange"] = ex["name"]
            out["ok"] = True
    except Exception:
        pass

    # 2) /integration (시총, 52주, PER, 추정PER, PBR, 배당수익률)
    try:
        ig = _get_json(f"https://m.stock.naver.com/api/stock/{code6}/integration", NAVER_HEADERS, timeout=4.5)
        if isinstance(ig, dict):
            if ig.get("stockName") and not info.get("shortName"):
                info["shortName"] = ig["stockName"]
                info["longName"] = ig["stockName"]
            for ti in (ig.get("totalInfos") or []):
                code = ti.get("code")
                val = ti.get("value")
                if code == "marketValue":
                    mv = _parse_kr_money_text(val)
                    if mv and mv > 0: info["marketCap"] = mv
                elif code == "highPriceOf52Weeks":
                    v = _parse_num(val)
                    if v: info["fiftyTwoWeekHigh"] = v
                elif code == "lowPriceOf52Weeks":
                    v = _parse_num(val)
                    if v: info["fiftyTwoWeekLow"] = v
                elif code == "per":
                    v = _parse_num(val)
                    if v and v > 0: info["trailingPE"] = v
                elif code == "cnsPer":
                    v = _parse_num(val)
                    if v and v > 0: info["forwardPE"] = v
                elif code == "pbr":
                    v = _parse_num(val)
                    if v and v > 0: info["priceToBook"] = v
                elif code == "dividend":
                    v = _parse_num(val)
                    if v and v > 0: info["dividendRate"] = v
                elif code == "dividendYieldRatio":
                    v = _parse_num(val)
                    if v is not None and v >= 0: info["trailingAnnualDividendYield"] = v / 100.0
            out["ok"] = True
    except Exception:
        pass

    # 3) /finance/annual (공식 한글 기업개요 + 최근 4개년 실제 매출/영업이익/순이익/ROE/부채비율/당좌비율)
    try:
        fa = _get_json(f"https://m.stock.naver.com/api/stock/{code6}/finance/annual", NAVER_HEADERS, timeout=4.5)
        if isinstance(fa, dict):
            cs = fa.get("corporationSummary") or {}
            comments = [str(cs.get(k) or "").strip() for k in ("comment1", "comment2", "comment3") if cs.get(k)]
            if comments:
                summary_txt = "\n\n".join(comments)
                info["longBusinessSummary"] = summary_txt
                info["koreanSummary"] = summary_txt

            fin_info = fa.get("financeInfo") or {}
            titles = fin_info.get("trTitleList") or []
            row_map = {str(r.get("title") or "").strip(): (r.get("columns") or {}) for r in (fin_info.get("rowList") or [])}

            fin_cols: dict[str, dict[str, float]] = {}
            bs_cols: dict[str, dict[str, float]] = {}
            annual_dps: dict[int, float] = {}
            consensus_dps: dict[int, float] = {}
            latest_opm_pct: float | None = None
            latest_roe_pct: float | None = None
            latest_payout_ratio: float | None = None

            for t in titles:
                is_cons = str(t.get("isConsensus") or "N").upper() == "Y"
                key = t.get("key")
                label = str(t.get("title") or key).replace(".", "-")
                yr_m = re.match(r"(\d{4})", label)
                yr_int = int(yr_m.group(1)) if yr_m else None

                def _get_val(row_name: str, scale: float = 1.0) -> float | None:
                    cell = (row_map.get(row_name) or {}).get(key) or {}
                    v = _parse_num(cell.get("value"))
                    return v * scale if v is not None else None

                dps_v = _get_val("주당배당금", 1.0)
                if yr_int is not None and dps_v is not None and dps_v >= 0:
                    if is_cons:
                        consensus_dps[yr_int] = dps_v
                    else:
                        annual_dps[yr_int] = dps_v

                if is_cons:
                    continue  # 실적 연도만 재무제표 시계열에 반영
                dt_iso = f"{label[:7]}-28" if len(label) >= 7 else f"{label[:4]}-12-31"

                rev = _get_val("매출액", 1e8)
                op = _get_val("영업이익", 1e8)
                ni = _get_val("당기순이익", 1e8)
                opm_pct = _get_val("영업이익률", 1.0)
                roe_pct = _get_val("ROE", 1.0)
                eps_v = _get_val("EPS", 1.0)
                debt_ratio_pct = _get_val("부채비율", 1.0)
                quick_ratio_pct = _get_val("당좌비율", 1.0)

                if opm_pct is not None:
                    latest_opm_pct = opm_pct
                if roe_pct is not None:
                    latest_roe_pct = roe_pct
                if dps_v is not None and dps_v > 0 and eps_v is not None and eps_v > 0:
                    pr_calc = dps_v / eps_v
                    if 0.0 < pr_calc <= 5.0:
                        latest_payout_ratio = pr_calc

                f_rec: dict[str, float] = {}
                if rev is not None: f_rec["Total Revenue"] = rev
                if op is not None: f_rec["Operating Income"] = op
                if ni is not None: f_rec["Net Income"] = ni
                if f_rec:
                    fin_cols[dt_iso] = f_rec

                # ROE와 부채비율로부터 자본총계·총부채 역산 (Yahoo BS 누락 시 정밀 보완)
                b_rec: dict[str, float] = {}
                if ni is not None and roe_pct is not None and roe_pct != 0 and (ni / roe_pct) > 0:
                    est_eq = ni / (roe_pct / 100.0)
                    b_rec["Stockholders Equity"] = est_eq
                    if debt_ratio_pct is not None and debt_ratio_pct >= 0:
                        est_liab = est_eq * (debt_ratio_pct / 100.0)
                        b_rec["Total Liabilities Net Minority Interest"] = est_liab
                        b_rec["Total Assets"] = est_eq + est_liab
                if b_rec:
                    bs_cols[dt_iso] = b_rec

                if quick_ratio_pct is not None and quick_ratio_pct > 0:
                    info["currentRatio"] = quick_ratio_pct / 100.0
                if debt_ratio_pct is not None and debt_ratio_pct >= 0:
                    info["naverDebtRatio"] = debt_ratio_pct

            if fin_cols:
                out["financials"] = pd.DataFrame(fin_cols)
                latest_dt = sorted(fin_cols.keys())[-1]
                if "Total Revenue" in fin_cols[latest_dt]:
                    info["totalRevenue"] = fin_cols[latest_dt]["Total Revenue"]
                if "Total Revenue" in fin_cols[latest_dt] and "Operating Income" in fin_cols[latest_dt]:
                    rv = fin_cols[latest_dt]["Total Revenue"]
                    if rv > 0:
                        info["operatingMargins"] = fin_cols[latest_dt]["Operating Income"] / rv
            if info.get("operatingMargins") is None and latest_opm_pct is not None:
                info["operatingMargins"] = latest_opm_pct / 100.0
            if latest_roe_pct is not None:
                info["returnOnEquity"] = latest_roe_pct / 100.0
            if latest_payout_ratio is not None:
                info["payoutRatio"] = latest_payout_ratio
            if annual_dps:
                info["naverAnnualDps"] = dict(sorted(annual_dps.items()))
            if consensus_dps:
                info["naverConsensusDps"] = dict(sorted(consensus_dps.items()))
            if bs_cols:
                out["balance_sheet"] = pd.DataFrame(bs_cols)
    except Exception:
        pass

    # 4) 1년 일봉 차트 (배당 보드 일괄 조회 시 생략해 속도 향상)
    if include_chart:
        try:
            end_dt = datetime.now()
            start_dt = end_dt - timedelta(days=370)
            ch_url = (
                f"https://api.stock.naver.com/chart/domestic/item/{code6}/day"
                f"?startDateTime={start_dt.strftime('%Y%m%d')}0000&endDateTime={end_dt.strftime('%Y%m%d')}0000"
            )
            ch = _get_json(ch_url, NAVER_HEADERS, timeout=5.0)
            if isinstance(ch, list) and ch:
                rows = []
                for bar in ch:
                    d_str = str(bar.get("localDate") or "")
                    if len(d_str) == 8:
                        rows.append({
                            "Date": pd.to_datetime(d_str, format="%Y%m%d"),
                            "Open": _parse_num(bar.get("openPrice")),
                            "High": _parse_num(bar.get("highPrice")),
                            "Low": _parse_num(bar.get("lowPrice")),
                            "Close": _parse_num(bar.get("closePrice")),
                            "Volume": _parse_num(bar.get("accumulatedTradingVolume")),
                        })
                if rows:
                    out["hist_1y"] = pd.DataFrame(rows).dropna(subset=["Close"]).set_index("Date").sort_index()
        except Exception:
            pass

    out["info"] = info
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 3. 미국 SEC EDGAR 공식 무료 XBRL 재무제표 수집기 (API 키 불필요 · 클라우드 차단 없음)
# ─────────────────────────────────────────────────────────────────────────────
def fetch_sec_ticker_cik_map() -> dict[str, str]:
    data = _get_json("https://www.sec.gov/files/company_tickers.json", SEC_HEADERS, timeout=8.0)
    mapping: dict[str, str] = {}
    if isinstance(data, dict):
        for item in data.values():
            tk = str(item.get("ticker") or "").strip().upper()
            cik = item.get("cik_str")
            if tk and cik is not None:
                mapping[tk] = str(cik).zfill(10)
    return mapping


def _extract_sec_annual_series(us_gaap: dict, tags: list[str], is_duration: bool = True) -> dict[str, float]:
    """SEC XBRL us-gaap에서 최근 5개년 10-K 연간 수치 추출 (여러 태그 중 최신 날짜까지 통합)"""
    merged: dict[str, tuple[str, float]] = {}
    for tag in tags:
        node = us_gaap.get(tag)
        if not node:
            continue
        units = node.get("units") or {}
        entries = units.get("USD") or []
        if not entries:
            continue

        for e in entries:
            form = str(e.get("form") or "").upper()
            if form not in ("10-K", "10-K/A", "20-F", "20-F/A"):
                continue
            val = e.get("val")
            end = str(e.get("end") or "")[:10]
            filed = str(e.get("filed") or "")
            if val is None or len(end) != 10:
                continue

            if is_duration:
                start = str(e.get("start") or "")[:10]
                if len(start) != 10:
                    continue
                try:
                    days = (pd.to_datetime(end) - pd.to_datetime(start)).days
                    if days < 330 or days > 395:
                        continue
                except Exception:
                    continue

            prev = merged.get(end)
            if prev is None or filed >= prev[0]:
                merged[end] = (filed, float(val))

        # 첫 태그에서 최근 연도까지 충분히 나왔으면(3개년+) 조기 종료, 아니면 다음 태그 보완
        if len(merged) >= 4:
            break

    if merged:
        sorted_dates = sorted(merged.keys())[-5:]
        return {dt: merged[dt][1] for dt in sorted_dates}
    return {}


def fetch_sec_edgar_financials(ticker: str, cik_map: dict[str, str]) -> dict:
    """미국 상장 기업 SEC 10-K 공식 XBRL 재무제표(손익·재무상태표·현금흐름표) 추출"""
    out = {
        "ok": False,
        "financials": pd.DataFrame(),
        "balance_sheet": pd.DataFrame(),
        "cashflow": pd.DataFrame(),
        "sic_description": None,
    }
    tk = (ticker or "").strip().upper()
    cik = cik_map.get(tk) or cik_map.get(tk.replace("-", "."))
    if not cik:
        return out

    try:
        facts = _get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", SEC_HEADERS, timeout=8.0)
        us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
        if not us_gaap:
            return out

        fin_spec = {
            "Total Revenue": [
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "Revenues",
                "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax",
                "SalesRevenueGoodsNet",
            ],
            "Gross Profit": ["GrossProfit"],
            "Operating Income": ["OperatingIncomeLoss"],
            "Pretax Income": [
                "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            ],
            "Tax Provision": ["IncomeTaxExpenseBenefit"],
            "Net Income": ["NetIncomeLoss", "ProfitLoss"],
            "Interest Expense": ["InterestExpense", "InterestExpenseDebt", "InterestAndDebtExpense"],
            "DepreciationAndAmortization": [
                "DepreciationDepletionAndAmortization",
                "DepreciationAndAmortization",
                "Depreciation",
            ],
        }

        bs_spec = {
            "Stockholders Equity": [
                "StockholdersEquity",
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            ],
            "Total Assets": ["Assets"],
            "Total Liabilities Net Minority Interest": ["Liabilities"],
            "Current Assets": ["AssetsCurrent"],
            "Current Liabilities": ["LiabilitiesCurrent"],
            "Cash And Cash Equivalents": [
                "CashAndCashEquivalentsAtCarryingValue",
                "CashCashEquivalentsAndShortTermInvestments",
            ],
            "ShortTermInvestments": ["MarketableSecuritiesCurrent", "ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
            "LongTermDebt": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
            "ShortTermDebt": ["LongTermDebtCurrent", "ShortTermBorrowings", "DebtCurrent"],
        }

        cf_spec = {
            "Operating Cash Flow": ["NetCashProvidedByUsedInOperatingActivities"],
            "Capital Expenditure": [
                "PaymentsToAcquirePropertyPlantAndEquipment",
                "PaymentsToAcquirePropertyAndEquipmentAndIntangibleAssets",
                "PaymentsToAcquireProductiveAssets",
                "PaymentsToAcquireRealEstate",
                "PaymentsToAcquireAndDevelopRealEstate",
                "CapitalExpendituresIncurredButNotYetPaid",
            ],
        }

        fin_series = {k: _extract_sec_annual_series(us_gaap, tags, is_duration=True) for k, tags in fin_spec.items()}
        bs_series = {k: _extract_sec_annual_series(us_gaap, tags, is_duration=False) for k, tags in bs_spec.items()}
        cf_series = {k: _extract_sec_annual_series(us_gaap, tags, is_duration=True) for k, tags in cf_spec.items()}

        # EBITDA 합성 (Operating Income + D&A)
        ebitda_map = {}
        for dt, op_v in fin_series["Operating Income"].items():
            da_v = fin_series["DepreciationAndAmortization"].get(dt, 0.0)
            ebitda_map[dt] = op_v + abs(da_v)
        if ebitda_map:
            fin_series["EBITDA"] = ebitda_map

        # Total Debt 및 Cash + ShortTermInvestments 합성
        all_bs_dates = sorted(set().union(*(s.keys() for s in bs_series.values())))
        total_debt_map, total_cash_map = {}, {}
        for dt in all_bs_dates:
            ltd = bs_series["LongTermDebt"].get(dt)
            std = bs_series["ShortTermDebt"].get(dt)
            if ltd is not None or std is not None:
                total_debt_map[dt] = (ltd or 0.0) + (std or 0.0)
            c1 = bs_series["Cash And Cash Equivalents"].get(dt)
            c2 = bs_series["ShortTermInvestments"].get(dt)
            if c1 is not None or c2 is not None:
                total_cash_map[dt] = (c1 or 0.0) + (c2 or 0.0)
        if total_debt_map:
            bs_series["Total Debt"] = total_debt_map
        if total_cash_map:
            bs_series["Cash Cash Equivalents And Short Term Investments"] = total_cash_map

        # Free Cash Flow 합성 (OCF - abs(CapEx))
        fcf_map = {}
        for dt, ocf_v in cf_series["Operating Cash Flow"].items():
            cap_v = cf_series["Capital Expenditure"].get(dt)
            if cap_v is not None:
                fcf_map[dt] = ocf_v - abs(cap_v)
        if fcf_map:
            cf_series["Free Cash Flow"] = fcf_map

        def _series_map_to_df(smap: dict[str, dict[str, float]], exclude_keys: set[str]) -> pd.DataFrame:
            dates = sorted(set().union(*(s.keys() for k, s in smap.items() if k not in exclude_keys)))
            if not dates:
                return pd.DataFrame()
            cols = {}
            for dt in dates[-4:]:
                rec = {}
                for k, s in smap.items():
                    if k in exclude_keys:
                        continue
                    if dt in s:
                        rec[k] = s[dt]
                if rec:
                    cols[dt] = rec
            return pd.DataFrame(cols) if cols else pd.DataFrame()

        out["financials"] = _series_map_to_df(fin_series, {"DepreciationAndAmortization"})
        out["balance_sheet"] = _series_map_to_df(bs_series, {"ShortTermInvestments", "LongTermDebt", "ShortTermDebt"})
        out["cashflow"] = _series_map_to_df(cf_series, set())
        out["ok"] = (not out["financials"].empty) or (not out["balance_sheet"].empty)
    except Exception:
        pass

    return out


# ─────────────────────────────────────────────────────────────────────────────
# 4. 실시간 자동완성 종목 추천 (예: "엔비" -> 엔비디아(NVDA), "삼전" -> 삼성전자 등)
# ─────────────────────────────────────────────────────────────────────────────
def search_live_suggestions(
    query: str,
    kr_catalog: list[tuple[str, str, list[str]]],
    global_catalog: list[tuple[str, str, list[str]]],
    limit: int = 6,
) -> list[dict]:
    """사용자 입력 일부('엔비', '삼성', 'ALTR', 'MO')만으로 클릭 가능한 추천 종목 리스트 반환"""
    q = (query or "").strip()
    if not q:
        return []

    norm = q.replace(" ", "").upper()
    results: list[dict] = []
    seen_tickers: set[str] = set()

    def _add(ticker: str, name: str, market: str):
        tk = ticker.strip().upper()
        if not tk or tk in seen_tickers:
            return
        seen_tickers.add(tk)
        results.append({"ticker": tk, "name": name.strip() or tk, "market": market})

    # 1) 내장 카탈로그 즉시 일치 (정확일치 > 접두사일치 > 부분일치 순으로 정렬해 'KB'가 'BRK-B'보다 우선)
    local_hits: list[tuple[int, int, str, str, str]] = []
    for idx, (tkr, disp, aliases) in enumerate(list(global_catalog) + list(kr_catalog)):
        market = "국내" if (tkr.endswith(".KS") or tkr.endswith(".KQ")) else "글로벌"
        haystacks = [tkr.upper(), tkr.split(".")[0].upper(), disp.replace(" ", "").upper()] + [
            a.replace(" ", "").upper() for a in aliases
        ]
        tier = None
        if any(norm == h for h in haystacks):
            tier = 0
        elif any(h.startswith(norm) for h in haystacks):
            tier = 1
        elif any(norm in h for h in haystacks):
            tier = 2
        if tier is not None:
            local_hits.append((tier, idx, tkr, disp, market))

    local_hits.sort(key=lambda x: (x[0], x[1]))
    for _, _, tkr, disp, market in local_hits:
        _add(tkr, disp, market)
        if len(results) >= limit:
            return results

    # 2) 네이버 국내+해외 통합 자동완성 API (한글/영문/코드 실시간 조회)
    try:
        qs = urllib.parse.urlencode({"q": q, "target": "stock,worldstock"})
        data = _get_json(f"https://ac.stock.naver.com/ac?{qs}", NAVER_HEADERS, timeout=3.5)
        for item in (data.get("items") or []):
            code = str(item.get("code") or "").strip()
            rc = str(item.get("reutersCode") or "").strip()
            nm = str(item.get("name") or "").strip()
            nation = str(item.get("nationCode") or "").strip().upper()
            type_code = str(item.get("typeCode") or "").strip().upper()
            type_name = str(item.get("typeName") or "").strip()

            tkr = None
            market = type_name or nation or "해외"
            if nation == "KOR" or re.fullmatch(r"\d{6}", code):
                if re.fullmatch(r"\d{6}", code):
                    suffix = ".KQ" if ("KOSDAQ" in type_code or "코스닥" in type_name) else ".KS"
                    tkr = f"{code}{suffix}"
                    market = "코스닥" if suffix == ".KQ" else "코스피"
            elif nation == "USA" and code:
                tkr = re.sub(r"[\s.]+", "-", code.upper())
                market = "미국"
            elif rc and re.search(r"\.(T|HK|L|PA|DE|TW|TO|AX|SW|SS|SZ)$", rc.upper()):
                tkr = rc.upper()
                market = nation or "글로벌"
            elif code:
                tkr = code.upper()

            if tkr:
                _add(tkr, nm or tkr, market)
                if len(results) >= limit:
                    return results
    except Exception:
        pass

    # 3) 영문 입력 시 Yahoo Search 보조
    if len(results) < limit and not any("가" <= ch <= "힣" for ch in q) and len(norm) >= 2:
        try:
            qs = urllib.parse.urlencode({"q": q, "quotesCount": 6, "newsCount": 0})
            data = _get_json(f"https://query1.finance.yahoo.com/v1/finance/search?{qs}", NAVER_HEADERS, timeout=3.5)
            for item in (data.get("quotes") or []):
                sym = str(item.get("symbol") or "").strip().upper()
                qtype = str(item.get("quoteType") or "").strip().upper()
                if sym and qtype in ("EQUITY", "ETF"):
                    nm = str(item.get("shortname") or item.get("longname") or sym).strip()
                    _add(sym, nm, str(item.get("exchDisp") or "글로벌"))
                    if len(results) >= limit:
                        return results
        except Exception:
            pass

    return results

