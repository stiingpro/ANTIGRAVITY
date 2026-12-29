"""
ANTIGRAVITY QUANT INTELLIGENCE ($0 COST)
========================================
Implementa las 5 capacidades cuantitativas profesionales a costo $0,
sin modificar las reglas activas de V9.0 ni depender de suscripciones pagas:

  1. Flujo de Derivados (Binance Futures Public API): OI 24h, Funding APR,
     Top Traders L/S Position Ratio, Global L/S, Taker Buy/Sell Ratio.
  2. 2da Pierna Descorrelacionada (Carry/Funding + Pairs Trading Spread Z-Score).
  3. Reconciliación Vivo vs Modelo (Binance Demo Testnet vs Walk-Forward V9).
  4. Calendario Macro y Liquidez (Navidad/Año Nuevo, FOMC, NFP, VIX/DXY opcional).
  5. Indicadores "Pro" locales ($0, velas 4H cerradas):
     - CVD Taker Delta (taker_buy_base vs volume)
     - Volume Profile (POC, VAH, VAL — Value Area 70%, 120 velas 4H)
     - Squeeze Momentum (Bollinger 20,2.0 vs Keltner 20,1.5 ATR)

Uso CLI (solo lectura, no altera órdenes ni estado):
  py -m core.quant_intelligence --full
  py -m core.quant_intelligence --reconcile
  py -m core.quant_intelligence --derivatives
  py -m core.quant_intelligence --pairs
"""

import argparse
import datetime as dt
import json
import math
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

import numpy as np

from engines.v9_cta.strategy import V9_CONFIG, V9CTAStrategy

FAPI_BASE = "https://fapi.binance.com"
DEFAULT_SYMBOLS: List[str] = list(V9_CONFIG["symbols"])

NATURAL_PAIRS: List[Tuple[str, str]] = [
    ("ETHUSDT", "BTCUSDT"),
    ("SOLUSDT", "BTCUSDT"),
    ("PAXGUSDT", "BTCUSDT"),
    ("BCHUSDT", "ETHUSDT"),
    ("UNIUSDT", "SUIUSDT"),
]

# Fechas clave FOMC (decisión de tasas) 2026-2027 (aprox. estándar calendario Fed)
FOMC_DATES = {
    "2026-01-28", "2026-03-18", "2026-05-06", "2026-06-17",
    "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
    "2027-01-27", "2027-03-17", "2027-05-05", "2027-06-16",
    "2027-07-28", "2027-09-15", "2027-10-27", "2027-12-08",
}

# Residuos históricos conocidos en Testnet (-2022 ReduceOnly) a excluir de reconciliación V9
LEGACY_TESTNET_RESIDUES = {
    ("BTCUSDT", "SHORT"),
    ("TAOUSDT", "LONG"),
    ("TAOUSDT", "SHORT"),
}


def _fetch_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers={"User-Agent": "AntigravityQuant/9.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ═══════════════════════════════════════════════════════════════════════════
#  CAPACIDAD 5: INDICADORES "PRO" LOCALES ($0 — velas 4H cerradas)
# ═══════════════════════════════════════════════════════════════════════════

def compute_pro_indicators(klines_4h: List) -> Dict:
    """
    Calcula localmente sobre velas 4H cerradas (`klines_4h[:-1]`):
      - CVD Taker Delta (20 velas 4H)
      - Volume Profile (POC, VAH, VAL sobre 120 velas 4H = 20 días, 24 bins)
      - Squeeze Momentum (Bollinger 20/2.0 dentro de Keltner 20/1.5 ATR)
    """
    if not klines_4h or len(klines_4h) < 30:
        return {
            "cvd_delta_pct": 0.0, "cvd_trend": "N/A",
            "poc": 0.0, "vah": 0.0, "val": 0.0, "vp_pos": "N/A",
            "squeeze_on": False, "squeeze_mom": 0.0, "squeeze_state": "N/A",
        }

    closed = klines_4h[:-1]
    highs = np.array([float(k[2]) for k in closed])
    lows = np.array([float(k[3]) for k in closed])
    closes = np.array([float(k[4]) for k in closed])
    vols = np.array([float(k[5]) for k in closed])
    taker_buy = np.array([float(k[9]) for k in closed])
    taker_sell = np.maximum(0.0, vols - taker_buy)
    deltas = taker_buy - taker_sell

    # 1. CVD Taker Delta (últimas 20 velas cerradas)
    w_cvd = min(20, len(deltas))
    sum_vol = float(np.sum(vols[-w_cvd:]))
    sum_delta = float(np.sum(deltas[-w_cvd:]))
    cvd_delta_pct = (sum_delta / sum_vol * 100.0) if sum_vol > 0 else 0.0
    cvd_series = np.cumsum(deltas[-w_cvd:])
    cvd_slope = float(cvd_series[-1] - cvd_series[0]) if len(cvd_series) >= 2 else 0.0
    cvd_trend = "ACCUM↑" if cvd_delta_pct >= 3.0 else ("DISTRIB↓" if cvd_delta_pct <= -3.0 else "NEUTRAL")
    if cvd_slope > 0 and cvd_trend == "NEUTRAL":
        cvd_trend = "MILD↑"
    elif cvd_slope < 0 and cvd_trend == "NEUTRAL":
        cvd_trend = "MILD↓"

    # 2. Volume Profile (POC / VAH / VAL sobre hasta 120 velas cerradas = 20 días)
    w_vp = min(120, len(closes))
    vp_h = highs[-w_vp:]
    vp_l = lows[-w_vp:]
    vp_c = closes[-w_vp:]
    vp_v = vols[-w_vp:]
    p_min = float(np.min(vp_l))
    p_max = float(np.max(vp_h))
    n_bins = 24
    if p_max <= p_min:
        poc = vah = val = float(closes[-1])
        vp_pos = "AT_POC"
    else:
        edges = np.linspace(p_min, p_max, n_bins + 1)
        typical = (vp_h + vp_l + vp_c) / 3.0
        hist = np.zeros(n_bins)
        for px, v in zip(typical, vp_v):
            idx = int((px - p_min) / (p_max - p_min) * (n_bins - 1))
            idx = max(0, min(n_bins - 1, idx))
            hist[idx] += v
        poc_idx = int(np.argmax(hist))
        poc = float((edges[poc_idx] + edges[poc_idx + 1]) / 2.0)

        # Value Area 70% expandiéndose desde el POC
        target_vol = float(np.sum(hist)) * 0.70
        acc_vol = float(hist[poc_idx])
        lo_i = hi_i = poc_idx
        while acc_vol < target_vol and (lo_i > 0 or hi_i < n_bins - 1):
            left_v = hist[lo_i - 1] if lo_i > 0 else -1.0
            right_v = hist[hi_i + 1] if hi_i < n_bins - 1 else -1.0
            if right_v >= left_v and hi_i < n_bins - 1:
                hi_i += 1
                acc_vol += float(hist[hi_i])
            elif lo_i > 0:
                lo_i -= 1
                acc_vol += float(hist[lo_i])
            else:
                break
        val = float(edges[lo_i])
        vah = float(edges[hi_i + 1])
        last_c = float(closes[-1])
        if last_c > vah:
            vp_pos = "ABOVE_VA"
        elif last_c < val:
            vp_pos = "BELOW_VA"
        else:
            vp_pos = "IN_VA"

    # 3. Squeeze Momentum (BB 20, 2.0 vs KC 20, 1.5 ATR)
    sma20 = float(np.mean(closes[-20:]))
    std20 = float(np.std(closes[-20:]))
    bb_up = sma20 + 2.0 * std20
    bb_lo = sma20 - 2.0 * std20

    trs = []
    for i in range(max(1, len(closes) - 20), len(closes)):
        trs.append(max(
            float(highs[i] - lows[i]),
            abs(float(highs[i] - closes[i - 1])),
            abs(float(lows[i] - closes[i - 1])),
        ))
    atr20 = float(np.mean(trs)) if trs else 0.0
    kc_up = sma20 + 1.5 * atr20
    kc_lo = sma20 - 1.5 * atr20
    squeeze_on = (bb_lo > kc_lo) and (bb_up < kc_up)

    midline = (float(np.max(highs[-20:])) + float(np.min(lows[-20:])) + sma20) / 3.0
    sqz_mom = (float(closes[-1]) - midline) / midline * 100.0 if midline > 0 else 0.0
    mom_dir = "↑" if sqz_mom >= 0 else "↓"
    sqz_state = f"SQZ_ON({mom_dir})" if squeeze_on else f"SQZ_OFF({mom_dir})"

    return {
        "cvd_delta_pct": round(cvd_delta_pct, 2),
        "cvd_trend": cvd_trend,
        "poc": round(poc, 4),
        "vah": round(vah, 4),
        "val": round(val, 4),
        "vp_pos": vp_pos,
        "squeeze_on": bool(squeeze_on),
        "squeeze_mom": round(sqz_mom, 2),
        "squeeze_state": sqz_state,
    }


# ═══════════════════════════════════════════════════════════════════════════
#  CAPACIDAD 1: FLUJO DE DERIVADOS BINANCE FUTURES ($0)
# ═══════════════════════════════════════════════════════════════════════════

def fetch_derivatives_flow(symbols: Optional[List[str]] = None) -> List[Dict]:
    """
    Consulta los 5 endpoints públicos gratuitos de Binance Futures para cada símbolo:
    Funding/Premium, Open Interest Hist (4h), Top Traders L/S, Global L/S, Taker Buy/Sell
    + Indicadores Pro locales (CVD, Volume Profile POC/VA, Squeeze Momentum).
    """
    syms = symbols or DEFAULT_SYMBOLS
    results: List[Dict] = []

    for sym in syms:
        row: Dict = {
            "symbol": sym,
            "price": 0.0,
            "funding_apr": 0.0,
            "funding_7d_apr": 0.0,
            "oi_chg_24h_pct": 0.0,
            "top_ls_ratio": 1.0,
            "global_ls_ratio": 1.0,
            "taker_bs_ratio": 1.0,
            "regime": "NEUTRAL",
            "pro": {},
        }
        try:
            prem = _fetch_json(f"{FAPI_BASE}/fapi/v1/premiumIndex?symbol={sym}")
            row["price"] = float(prem.get("markPrice", 0.0))
            last_fr = float(prem.get("lastFundingRate", 0.0))
            row["funding_apr"] = round(last_fr * 3.0 * 365.0 * 100.0, 2)
        except Exception:
            pass

        try:
            fr_hist = _fetch_json(f"{FAPI_BASE}/fapi/v1/fundingRate?symbol={sym}&limit=21")
            if fr_hist:
                avg_fr = float(np.mean([float(x["fundingRate"]) for x in fr_hist]))
                row["funding_7d_apr"] = round(avg_fr * 3.0 * 365.0 * 100.0, 2)
        except Exception:
            pass

        try:
            oi_hist = _fetch_json(f"{FAPI_BASE}/futures/data/openInterestHist?symbol={sym}&period=4h&limit=8")
            if oi_hist and len(oi_hist) >= 2:
                oi_now = float(oi_hist[-1]["sumOpenInterestValue"])
                idx_24h = max(0, len(oi_hist) - 7)
                oi_prev = float(oi_hist[idx_24h]["sumOpenInterestValue"])
                if oi_prev > 0:
                    row["oi_chg_24h_pct"] = round((oi_now / oi_prev - 1.0) * 100.0, 2)
        except Exception:
            pass

        try:
            tls = _fetch_json(f"{FAPI_BASE}/futures/data/topLongShortPositionRatio?symbol={sym}&period=4h&limit=2")
            if tls:
                row["top_ls_ratio"] = round(float(tls[-1]["longShortRatio"]), 2)
        except Exception:
            pass

        try:
            gls = _fetch_json(f"{FAPI_BASE}/futures/data/globalLongShortAccountRatio?symbol={sym}&period=4h&limit=2")
            if gls:
                row["global_ls_ratio"] = round(float(gls[-1]["longShortRatio"]), 2)
        except Exception:
            pass

        try:
            tkr = _fetch_json(f"{FAPI_BASE}/futures/data/takerlongshortRatio?symbol={sym}&period=4h&limit=2")
            if tkr:
                row["taker_bs_ratio"] = round(float(tkr[-1]["buySellRatio"]), 2)
        except Exception:
            pass

        try:
            kl4 = _fetch_json(f"{FAPI_BASE}/fapi/v1/klines?symbol={sym}&interval=4h&limit=130")
            row["pro"] = compute_pro_indicators(kl4)
        except Exception:
            row["pro"] = compute_pro_indicators([])

        # Clasificación institucional del flujo
        oi_c = row["oi_chg_24h_pct"]
        f_apr = row["funding_apr"]
        t_bs = row["taker_bs_ratio"]
        if abs(f_apr) >= 35.0:
            row["regime"] = "SQUEEZE_RISK"
        elif oi_c >= 4.0 and (t_bs >= 1.08 or t_bs <= 0.92):
            row["regime"] = "REAL_TREND"
        elif oi_c <= -4.0:
            row["regime"] = "DELEVERAGING"
        else:
            row["regime"] = "NEUTRAL"

        results.append(row)

    return results


# ═══════════════════════════════════════════════════════════════════════════
#  CAPACIDAD 2: CARRY / FUNDING & PAIRS TRADING SPREAD Z-SCORE
# ═══════════════════════════════════════════════════════════════════════════

def scan_carry_and_pairs(
    symbols: Optional[List[str]] = None,
    deriv_rows: Optional[List[Dict]] = None,
) -> Dict:
    """
    Escanea oportunidades descorrelacionadas para semanas laterales:
      - Ranking Carry / Funding APR 7d
      - Spread Z-Score (20 velas 4H) en pares naturales
    """
    syms = symbols or DEFAULT_SYMBOLS
    if deriv_rows is None:
        deriv_rows = fetch_derivatives_flow(syms)

    carry_ranking = sorted(
        [
            {
                "symbol": r["symbol"],
                "funding_apr": r["funding_apr"],
                "funding_7d_apr": r["funding_7d_apr"],
                "side_receives": "SHORT cobra" if r["funding_7d_apr"] > 0 else "LONG cobra",
            }
            for r in deriv_rows
        ],
        key=lambda x: abs(x["funding_7d_apr"]),
        reverse=True,
    )

    # Descargar 40 velas 4H cerradas para pares naturales
    needed = set()
    for a, b in NATURAL_PAIRS:
        needed.add(a)
        needed.add(b)
    closes_map: Dict[str, np.ndarray] = {}
    for s in needed:
        try:
            kl = _fetch_json(f"{FAPI_BASE}/fapi/v1/klines?symbol={s}&interval=4h&limit=40")
            closes_map[s] = np.array([float(k[4]) for k in kl[:-1]])
        except Exception:
            pass

    pairs_signals = []
    for a, b in NATURAL_PAIRS:
        if a not in closes_map or b not in closes_map:
            continue
        ca, cb = closes_map[a], closes_map[b]
        n = min(len(ca), len(cb), 25)
        if n < 20:
            continue
        ratio = ca[-n:] / cb[-n:]
        mu = float(np.mean(ratio[-20:]))
        sd = float(np.std(ratio[-20:]))
        z = float((ratio[-1] - mu) / sd) if sd > 1e-12 else 0.0
        if z >= 1.8:
            signal = f"SHORT {a[:3]} / LONG {b[:3]}"
        elif z <= -1.8:
            signal = f"LONG {a[:3]} / SHORT {b[:3]}"
        else:
            signal = "NEUTRAL"
        pairs_signals.append({
            "pair": f"{a[:-4]}/{b[:-4]}",
            "z_score": round(z, 2),
            "ratio": round(float(ratio[-1]), 6),
            "signal": signal,
        })

    pairs_signals.sort(key=lambda x: abs(x["z_score"]), reverse=True)
    return {"carry_ranking": carry_ranking, "pairs": pairs_signals}


# ═══════════════════════════════════════════════════════════════════════════
#  CAPACIDAD 3: RECONCILIACIÓN VIVO (TESTNET) VS MODELO (V9)
# ═══════════════════════════════════════════════════════════════════════════

def reconcile_live_vs_model(days: int = 10) -> Dict:
    """
    Modo SOLO-LECTURA: compara posiciones abiertas, PnL realizado y comisiones reales
    en Binance Demo Testnet contra el walk-forward teórico de V9CTAStrategy.
    """
    out: Dict = {
        "days": days,
        "live_ok": False,
        "live_open": [],
        "live_realized_pnl": 0.0,
        "live_commissions": 0.0,
        "live_funding": 0.0,
        "live_net": 0.0,
        "model_open": [],
        "model_closed_n": 0,
        "model_net": 0.0,
        "verdict": "SIN_DATOS",
        "notes": [],
    }

    now_utc = dt.datetime.now(dt.timezone.utc)
    start_dt = max(
        dt.datetime(2026, 12, 19, 15, 35, tzinfo=dt.timezone.utc),
        now_utc - dt.timedelta(days=days),
    )
    t0 = int(start_dt.timestamp() * 1000)

    # 1. Leer realidad en Binance Demo Testnet (sin tocar ninguna orden)
    try:
        from exchange_connector import ExchangeConnector
        conn = ExchangeConnector(motor="B2", environment="testnet")
        if conn.connect():
            out["live_ok"] = True
            for p in conn.get_open_positions():
                if (p["symbol"], p["side"]) in LEGACY_TESTNET_RESIDUES:
                    continue
                out["live_open"].append({
                    "symbol": p["symbol"], "side": p["side"],
                    "entry": round(float(p["entry_price"]), 4),
                    "qty": p["quantity"],
                    "pnl": round(float(p["pnl"]), 2),
                })
            inc = conn.client.futures_income_history(startTime=t0, limit=1000)
            for x in inc:
                tp = x["incomeType"]
                val = float(x["income"])
                if tp == "REALIZED_PNL":
                    out["live_realized_pnl"] += val
                elif tp == "COMMISSION":
                    out["live_commissions"] += val
                elif tp == "FUNDING_FEE":
                    out["live_funding"] += val
            out["live_realized_pnl"] = round(out["live_realized_pnl"], 2)
            out["live_commissions"] = round(out["live_commissions"], 2)
            out["live_funding"] = round(out["live_funding"], 2)
            out["live_net"] = round(
                out["live_realized_pnl"] + out["live_commissions"] + out["live_funding"], 2
            )
    except Exception as e:
        out["notes"].append(f"Error Testnet: {str(e)[:80]}")

    # 2. Walk-forward teórico de V9CTAStrategy en el mismo periodo
    try:
        v9 = V9CTAStrategy(V9_CONFIG)
        syms = V9_CONFIG["symbols"]
        k4 = {s: _fetch_json(f"{FAPI_BASE}/fapi/v1/klines?symbol={s}&interval=4h&limit=350") for s in syms}
        idx_maps = {s: {int(k[0]): i for i, k in enumerate(k4[s])} for s in syms}
        master = [int(k[0]) for k in k4["BTCUSDT"] if int(k[0]) >= t0]
        eq = 2826.22
        op: Dict[str, Dict] = {}
        closed = []
        for t in master:
            tc = []
            for s, p in op.items():
                i = idx_maps[s].get(t)
                if i is None or i < 207:
                    continue
                hi, lo = float(k4[s][i][2]), float(k4[s][i][3])
                if p["side"] == "LONG" and lo <= p["sl"]:
                    tc.append((s, (p["sl"] - p["entry"]) * p["qty"] - p["not"] * 0.0008))
                    continue
                if p["side"] == "SHORT" and hi >= p["sl"]:
                    tc.append((s, (p["entry"] - p["sl"]) * p["qty"] - p["not"] * 0.0008))
                    continue
                ind = v9.compute_indicators(k4[s][max(0, i - 215):i + 1])
                p["sl"] = v9.compute_trailing_sl(s, p["side"], p["sl"], ind["closed_close"], ind["atr"])
            for s, pnl in tc:
                op.pop(s)
                eq += pnl
                closed.append((s, pnl))
            if len(op) < V9_CONFIG["max_open_positions"]:
                cands = []
                for s in syms:
                    if s in op:
                        continue
                    i = idx_maps[s].get(t)
                    if i is None or i < 210 or i + 2 > len(k4[s]):
                        continue
                    sig, _ = v9.analyze_closed_4h(s, k4[s][max(0, i - 240):i + 2])
                    if sig:
                        cands.append((sig.adx_4h, sig))
                cands.sort(key=lambda x: x[0], reverse=True)
                for _, sig in cands:
                    if len(op) >= V9_CONFIG["max_open_positions"]:
                        break
                    _, n, q, _ = v9.calculate_position_sizing(eq, sig.entry_price, sig.sl_dist)
                    if q > 0:
                        op[sig.symbol] = {"side": sig.side, "entry": sig.entry_price, "sl": sig.stop_loss, "qty": q, "not": n}

        out["model_closed_n"] = len(closed)
        out["model_net"] = round(sum(x[1] for x in closed), 2)
        for s, p in op.items():
            px = float(k4[s][-1][4])
            upnl = (px - p["entry"]) * p["qty"] if p["side"] == "LONG" else (p["entry"] - px) * p["qty"]
            out["model_open"].append({"symbol": s, "side": p["side"], "entry": round(p["entry"], 4), "sl": round(p["sl"], 4), "pnl": round(upnl, 2)})
    except Exception as e:
        out["notes"].append(f"Error Modelo V9: {str(e)[:80]}")

    # 3. Veredicto
    live_syms = {(x["symbol"], x["side"]) for x in out["live_open"]}
    model_syms = {(x["symbol"], x["side"]) for x in out["model_open"]}
    if out["live_ok"]:
        if live_syms == model_syms:
            out["verdict"] = "PARIDAD_OK (mismas posiciones abiertas en vivo y modelo)"
        else:
            out["verdict"] = f"DIVERGENCIA_POSICIONES (vivo={sorted(live_syms)} vs modelo={sorted(model_syms)})"
        diff_pnl = out["live_net"] - out["model_net"]
        if abs(diff_pnl) > 60:
            out["notes"].append(f"Diferencia PnL realizado Vivo vs Modelo: ${diff_pnl:+.2f} (normal si live usa fill/SL intrabar vs 4H cerrado)")
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  CAPACIDAD 4: RÉGIMEN MACRO Y CALENDARIO DE LIQUIDEZ ($0)
# ═══════════════════════════════════════════════════════════════════════════

def _fetch_yahoo_last(ticker: str) -> Optional[float]:
    try:
        enc = urllib.parse.quote(ticker)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range=5d&interval=1d"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        closes = d["chart"]["result"][0]["indicators"]["quote"][0]["close"]
        vals = [float(x) for x in closes if x is not None]
        return round(vals[-1], 2) if vals else None
    except Exception:
        return None


def get_macro_liquidity_regime(now_utc: Optional[dt.datetime] = None) -> Dict:
    """Evalúa ventanas de liquidez reducida, calendario FOMC/NFP y VIX/DXY públicos."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    reasons: List[str] = []
    regime = "NORMAL"
    size_mult = 1.0

    # Ventana Navidad / Año Nuevo (21-dic -> 02-ene)
    if (now.month == 12 and now.day >= 21) or (now.month == 1 and now.day <= 2):
        regime = "HOLIDAY_DESERT"
        size_mult = 0.5
        reasons.append("Ventana festiva Navidad/Año Nuevo (baja liquidez institucional)")

    # Fin de semana
    if now.weekday() >= 5:
        if regime == "NORMAL":
            regime = "REDUCED"
            size_mult = 0.75
        reasons.append("Fin de semana (volumen spot/institucional reducido)")

    # FOMC (mismo día o +/-1 día)
    for delta in (-1, 0, 1):
        d_str = (now + dt.timedelta(days=delta)).strftime("%Y-%m-%d")
        if d_str in FOMC_DATES:
            regime = "REDUCED" if regime == "NORMAL" else regime
            size_mult = min(size_mult, 0.5)
            reasons.append(f"Ventana FOMC ({d_str})")
            break

    # NFP (primer viernes del mes)
    if now.weekday() == 4 and 1 <= now.day <= 7:
        if regime == "NORMAL":
            regime = "REDUCED"
            size_mult = min(size_mult, 0.75)
        reasons.append("Primer viernes del mes (NFP EE.UU.)")

    vix = _fetch_yahoo_last("^VIX")
    dxy = _fetch_yahoo_last("DX-Y.NYB")
    if vix is not None and vix >= 25.0:
        regime = "REDUCED" if regime == "NORMAL" else regime
        size_mult = min(size_mult, 0.5)
        reasons.append(f"VIX elevado ({vix})")

    if not reasons:
        reasons.append("Liquidez y calendario macro normales")

    return {
        "timestamp_utc": now.strftime("%Y-%m-%d %H:%M UTC"),
        "regime": regime,
        "recommended_size_mult": size_mult,
        "vix": vix,
        "dxy": dxy,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════
#  REPORTE EJECUTIVO (TELEGRAM + CONSOLA)
# ═══════════════════════════════════════════════════════════════════════════

def generate_telegram_quant_report() -> str:
    """Reporte compacto en Markdown para el comando `/quant`."""
    deriv = fetch_derivatives_flow()
    cp = scan_carry_and_pairs(deriv_rows=deriv)
    macro = get_macro_liquidity_regime()
    rec = reconcile_live_vs_model(days=10)

    lines = [
        "🧠 *QUANT DESK PRO ($0) — RADAR EN VIVO*",
        f"🕒 `{macro['timestamp_utc']}` | Macro: *{macro['regime']}* (`{macro['recommended_size_mult']}x`)",
    ]
    if macro["vix"] or macro["dxy"]:
        lines.append(f"🌐 VIX: `{macro['vix']}` | DXY: `{macro['dxy']}`")
    lines.append(f"_{'; '.join(macro['reasons'])}_\n")

    lines.append("📊 *Derivados + Indicadores Pro (4H cerrado):*")
    for r in deriv:
        p = r["pro"]
        lines.append(
            f"• *{r['symbol'][:-4]}*: OI24h `{r['oi_chg_24h_pct']:+.1f}%` | FR `{r['funding_apr']:+.1f}%` "
            f"| L/S `{r['top_ls_ratio']:.2f}` | CVD `{p.get('cvd_delta_pct',0):+.1f}%` | `{p.get('squeeze_state','-')}`"
        )

    top_carry = cp["carry_ranking"][:3]
    lines.append("\n💰 *Top Carry (APR 7d):*")
    for c in top_carry:
        lines.append(f"• `{c['symbol'][:-4]}`: `{c['funding_7d_apr']:+.1f}%` ({c['side_receives']})")

    hot_pairs = [x for x in cp["pairs"] if abs(x["z_score"]) >= 1.5]
    lines.append("\n⚖️ *Pairs Trading (Spread Z-Score):*")
    if hot_pairs:
        for pr in hot_pairs[:3]:
            lines.append(f"• `{pr['pair']}`: Z=`{pr['z_score']:+.2f}` → *{pr['signal']}*")
    else:
        best_p = cp["pairs"][0] if cp["pairs"] else None
        if best_p:
            lines.append(f"• Sin extremos |Z|≥1.8 (máx: `{best_p['pair']}` Z=`{best_p['z_score']:+.2f}`)")

    lines.append("\n🔍 *Reconciliación Vivo vs Modelo (10d):*")
    lines.append(f"• Estado: *{rec['verdict']}*")
    lines.append(
        f"• Vivo neto: `${rec['live_net']:+.2f}` (comis `${rec['live_commissions']:+.2f}`) | "
        f"Modelo cerrado: `${rec['model_net']:+.2f}`"
    )
    return "\n".join(lines)


def _print_cli_report(mode: str):
    if mode in ("full", "derivatives"):
        print("\n" + "═" * 104)
        print("📡 CAPACIDADES 1 & 5: FLUJO DE DERIVADOS BINANCE ($0) + INDICADORES PRO (4H CERRADO)")
        print("═" * 104)
        deriv = fetch_derivatives_flow()
        print(f"{'ACTIVO':<9} {'PRECIO':>9} {'OI 24H':>7} {'FR APR':>7} {'FR 7D':>7} {'TOP L/S':>7} {'TAKER':>6} {'REGIMEN':<13} {'CVD%':>6} {'VP POS':<9} {'SQUEEZE':<11} {'POC':>9}")
        print("-" * 104)
        for r in deriv:
            p = r["pro"]
            print(
                f"{r['symbol']:<9} {r['price']:>9.2f} {r['oi_chg_24h_pct']:>+6.1f}% {r['funding_apr']:>+6.1f}% "
                f"{r['funding_7d_apr']:>+6.1f}% {r['top_ls_ratio']:>7.2f} {r['taker_bs_ratio']:>6.2f} "
                f"{r['regime']:<13} {p.get('cvd_delta_pct',0):>+5.1f}% {p.get('vp_pos','-'):<9} "
                f"{p.get('squeeze_state','-'):<11} {p.get('poc',0):>9.3f}"
            )
    else:
        deriv = None

    if mode in ("full", "pairs"):
        print("\n" + "═" * 80)
        print("⚖️ CAPACIDAD 2: CARRY / FUNDING (APR 7D) & PAIRS TRADING (SPREAD Z-SCORE)")
        print("═" * 80)
        cp = scan_carry_and_pairs(deriv_rows=deriv)
        print("  Top Carry:")
        for c in cp["carry_ranking"][:5]:
            print(f"    • {c['symbol']:<10} APR ahora: {c['funding_apr']:+6.2f}% | 7d avg: {c['funding_7d_apr']:+6.2f}% ({c['side_receives']})")
        print("  Pairs Natural Spreads (20 velas 4H):")
        for pr in cp["pairs"]:
            print(f"    • {pr['pair']:<10} Ratio={pr['ratio']:<10.5f} Z={pr['z_score']:+5.2f} -> {pr['signal']}")

    if mode == "full":
        print("\n" + "═" * 80)
        print("🌐 CAPACIDAD 4: CALENDARIO MACRO Y LIQUIDEZ ($0)")
        print("═" * 80)
        m = get_macro_liquidity_regime()
        print(f"  Fecha: {m['timestamp_utc']} | Régimen: {m['regime']} | Factor Tamaño Sugerido: {m['recommended_size_mult']}x")
        print(f"  VIX: {m['vix']} | DXY: {m['dxy']}")
        print(f"  Razones: {'; '.join(m['reasons'])}")

    if mode in ("full", "reconcile"):
        print("\n" + "═" * 80)
        print("🔍 CAPACIDAD 3: RECONCILIACIÓN VIVO (TESTNET) VS MODELO (V9CTAStrategy)")
        print("═" * 80)
        rec = reconcile_live_vs_model(days=10)
        print(f"  Veredicto: {rec['verdict']}")
        print(f"  Vivo Testnet -> Realizado: ${rec['live_realized_pnl']:+.2f} | Comis: ${rec['live_commissions']:+.2f} | Funding: ${rec['live_funding']:+.2f} | Neto: ${rec['live_net']:+.2f}")
        print(f"  Vivo Abiertas (excl. residuos -2022): {rec['live_open']}")
        print(f"  Modelo V9    -> Cerradas: {rec['model_closed_n']} | Neto Cerrado: ${rec['model_net']:+.2f}")
        print(f"  Modelo Abiertas: {rec['model_open']}")
        for note in rec["notes"]:
            print(f"  Nota: {note}")
    print("")


def main():
    parser = argparse.ArgumentParser(description="Antigravity Quant Intelligence ($0)")
    parser.add_argument("--full", action="store_true", help="Ejecuta las 5 capacidades")
    parser.add_argument("--reconcile", action="store_true", help="Solo reconciliación Vivo vs Modelo")
    parser.add_argument("--derivatives", action="store_true", help="Solo flujo de derivados + Indicadores Pro")
    parser.add_argument("--pairs", action="store_true", help="Solo Carry/Funding y Pairs Trading")
    args = parser.parse_args()

    if args.reconcile:
        _print_cli_report("reconcile")
    elif args.derivatives:
        _print_cli_report("derivatives")
    elif args.pairs:
        _print_cli_report("pairs")
    else:
        _print_cli_report("full")


if __name__ == "__main__":
    main()
