"""
LABORATORIO MULTI-AÑO V9.0 (2022–2026) + COMPARATIVA MAKER VS TAKER ($0)
========================================================================
Descarga gratis hasta 5 años de velas 4H reales desde Binance Futures public API
(con caché local en `backtest_data/v9_multiyear_cache.json` para no saturar rate limits),
y evalúa `V9CTAStrategy` SIN MODIFICARLA año por año (2022, 2023, 2024, 2025, 2026).

Uso:
  py backtest_multiyear.py
"""

import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from typing import Dict, List

import numpy as np

from engines.v9_cta.strategy import V9_CONFIG, V9CTAStrategy

FAPI_BASE = "https://fapi.binance.com"
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest_data")
CACHE_FILE = os.path.join(CACHE_DIR, "v9_multiyear_cache.json")


def fetch_history_4h(symbol: str, start_year: int = 2022) -> List[List]:
    """Descarga velas 4H compactadas [ts, o, h, l, c] desde start_year hasta hoy."""
    start_ms = int(dt.datetime(start_year, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
    end_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    out: List[List] = []
    cur = start_ms
    while cur < end_ms:
        params = urllib.parse.urlencode({
            "symbol": symbol, "interval": "4h", "startTime": cur, "limit": 1500
        })
        url = f"{FAPI_BASE}/fapi/v1/klines?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "AntigravityMultiYear/9.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            chunk = json.loads(r.read().decode("utf-8"))
        if not chunk:
            break
        for k in chunk:
            out.append([int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4])])
        cur = int(chunk[-1][0]) + 1
        if len(chunk) < 1500:
            break
    return out


def load_or_fetch_all(symbols: List[str], max_age_hours: int = 24) -> Dict[str, List[List]]:
    os.makedirs(CACHE_DIR, exist_ok=True)
    if os.path.exists(CACHE_FILE):
        age_h = (dt.datetime.now().timestamp() - os.path.getmtime(CACHE_FILE)) / 3600.0
        if age_h < max_age_hours:
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if all(s in data and len(data[s]) > 200 for s in symbols):
                    print(f"Usando caché local ({age_h:.1f}h de antigüedad): {CACHE_FILE}")
                    return data
            except Exception:
                pass

    print("Descargando histórico 4H gratuito de Binance Futures (2022–2026)...")
    data: Dict[str, List[List]] = {}
    for s in symbols:
        try:
            kl = fetch_history_4h(s, start_year=2022)
            data[s] = kl
            d0 = dt.datetime.fromtimestamp(kl[0][0] / 1000, dt.timezone.utc).strftime("%Y-%m-%d") if kl else "-"
            print(f"  {s:<10}: {len(kl):>5} velas 4H (desde {d0})")
        except Exception as e:
            print(f"  ERR {s}: {e}")
            data[s] = []
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def precompute_v9(kl: List[List]) -> Dict:
    """Precalcula exactamente los mismos indicadores que `V9CTAStrategy` de forma vectorizada."""
    n = len(kl)
    ts = np.array([k[0] for k in kl], dtype=np.int64)
    h = np.array([k[2] for k in kl], dtype=np.float64)
    l = np.array([k[3] for k in kl], dtype=np.float64)
    c = np.array([k[4] for k in kl], dtype=np.float64)

    def _ema(arr, p):
        out = np.zeros(n)
        if n == 0:
            return out
        alpha = 2.0 / (p + 1.0)
        out[0] = arr[0]
        for i in range(1, n):
            out[i] = arr[i] * alpha + out[i - 1] * (1.0 - alpha)
        return out

    e20 = _ema(c, V9_CONFIG["ema_fast"])
    e50 = _ema(c, V9_CONFIG["ema_mid"])
    e200 = _ema(c, V9_CONFIG["ema_macro"])

    tr = np.zeros(n)
    if n > 0:
        tr[0] = h[0] - l[0]
        for i in range(1, n):
            tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    atr = np.zeros(n)
    p = V9_CONFIG["atr_period"]
    for i in range(n):
        atr[i] = np.mean(tr[max(0, i - p + 1):i + 1])

    pdm = np.zeros(n)
    mdm = np.zeros(n)
    for i in range(1, n):
        up = h[i] - h[i - 1]
        dn = l[i - 1] - l[i]
        pdm[i] = up if (up > dn and up > 0.0) else 0.0
        mdm[i] = dn if (dn > up and dn > 0.0) else 0.0
    adx = np.full(n, 20.0)
    ap = V9_CONFIG["adx_period"]
    if n > ap:
        as_ = float(np.mean(tr[:ap]))
        ps = float(np.mean(pdm[:ap]))
        ms = float(np.mean(mdm[:ap]))
        av = 20.0
        for i in range(ap, n):
            as_ = (as_ * (ap - 1) + tr[i]) / ap
            ps = (ps * (ap - 1) + pdm[i]) / ap
            ms = (ms * (ap - 1) + mdm[i]) / ap
            if as_ > 0:
                pdi = 100.0 * ps / as_
                mdi = 100.0 * ms / as_
                denom = pdi + mdi
                dx = (100.0 * abs(pdi - mdi) / denom) if denom > 0 else 0.0
                av = (av * (ap - 1) + dx) / ap
            adx[i] = av

    return {
        "ts": ts, "h": h, "l": l, "c": c,
        "e20": e20, "e50": e50, "e200": e200,
        "atr": atr, "adx": adx,
        "idx": {int(t): i for i, t in enumerate(ts)},
    }


def simulate_window(prep: Dict[str, Dict], syms: List[str], t_start: int, t_end: int, fee_rt: float) -> Dict:
    v9 = V9CTAStrategy(V9_CONFIG)
    eq = 3000.0
    peak = 3000.0
    mdd = 0.0
    op: Dict[str, Dict] = {}
    closed: List[float] = []
    daily: Dict[str, float] = {}
    weekly: Dict[str, float] = {}

    master = [int(t) for t in prep["BTCUSDT"]["ts"] if t_start <= t <= t_end]
    if len(master) < 10:
        return {}

    trail_mult = V9_CONFIG["trail_atr_mult"]
    min_sl = V9_CONFIG["min_sl_pct"]
    max_sl = V9_CONFIG["max_sl_pct"]
    adx_min = V9_CONFIG["adx_min"]
    max_open = V9_CONFIG["max_open_positions"]

    for t in master:
        tc = []
        for s, p in op.items():
            i = prep[s]["idx"].get(t)
            if i is None or i < 205:
                continue
            hi, lo, cl = prep[s]["h"][i], prep[s]["l"][i], prep[s]["c"][i]
            atr_v = prep[s]["atr"][i]
            if p["side"] == "LONG":
                if lo <= p["sl"]:
                    tc.append((s, (p["sl"] - p["entry"]) * p["qty"] - p["not"] * fee_rt))
                    continue
                nsl = cl - trail_mult * atr_v
                if nsl > p["sl"]:
                    p["sl"] = nsl
            else:
                if hi >= p["sl"]:
                    tc.append((s, (p["entry"] - p["sl"]) * p["qty"] - p["not"] * fee_rt))
                    continue
                nsl = cl + trail_mult * atr_v
                if nsl < p["sl"]:
                    p["sl"] = nsl
        for s, pnl in tc:
            op.pop(s)
            eq += pnl
            closed.append(pnl)

        if len(op) < max_open:
            cands = []
            for s in syms:
                if s in op:
                    continue
                i = prep[s]["idx"].get(t)
                if i is None or i < 205:
                    continue
                adx_v = prep[s]["adx"][i]
                atr_v = prep[s]["atr"][i]
                if adx_v < adx_min or atr_v <= 0:
                    continue
                cl = prep[s]["c"][i]
                e20, e50, e200 = prep[s]["e20"][i], prep[s]["e50"][i], prep[s]["e200"][i]
                pe20, pe50 = prep[s]["e20"][i - 1], prep[s]["e50"][i - 1]
                if cl > e20 > e50 > e200 and pe20 <= pe50:
                    cands.append((adx_v, s, "LONG", cl, atr_v))
                elif cl < e20 < e50 < e200 and pe20 >= pe50:
                    cands.append((adx_v, s, "SHORT", cl, atr_v))
            cands.sort(key=lambda x: x[0], reverse=True)
            for _, s, side, cl, atr_v in cands:
                if len(op) >= max_open:
                    break
                sl_dist = max(cl * min_sl, min(cl * max_sl, trail_mult * atr_v))
                _, notional, qty, _ = v9.calculate_position_sizing(eq, cl, sl_dist)
                if qty > 0:
                    sl = (cl - sl_dist) if side == "LONG" else (cl + sl_dist)
                    op[s] = {"side": side, "entry": cl, "sl": sl, "qty": qty, "not": notional}

        unr = sum(
            ((prep[s]["c"][prep[s]["idx"][t]] - p["entry"]) * p["qty"] if p["side"] == "LONG"
             else (p["entry"] - prep[s]["c"][prep[s]["idx"][t]]) * p["qty"])
            for s, p in op.items() if t in prep[s]["idx"]
        )
        tot = eq + unr
        peak = max(peak, tot)
        mdd = max(mdd, (peak - tot) / peak * 100.0)
        d_obj = dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc)
        daily[d_obj.strftime("%Y-%m-%d")] = tot
        weekly[d_obj.strftime("%Y-W%W")] = tot

    dvals = list(daily.values())
    drets = np.diff(dvals) / dvals[:-1] if len(dvals) > 2 else np.array([0.0])
    sharpe = (np.mean(drets) / np.std(drets) * np.sqrt(365)) if np.std(drets) > 1e-9 else 0.0
    down = drets[drets < 0]
    sortino = (np.mean(drets) / np.std(down) * np.sqrt(365)) if len(down) > 1 and np.std(down) > 1e-9 else 0.0

    wvals = list(weekly.values())
    wrets = np.diff(wvals) / wvals[:-1] * 100.0 if len(wvals) > 2 else np.array([0.0])
    wk_pos_pct = float(np.mean(wrets > 0.2) * 100.0) if len(wrets) else 0.0

    days_n = max(1.0, (master[-1] - master[0]) / 86400000.0)
    end_eq = dvals[-1] if dvals else 3000.0
    roi = (end_eq / 3000.0 - 1.0) * 100.0
    cagr = ((end_eq / 3000.0) ** (365.0 / days_n) - 1.0) * 100.0 if end_eq > 0 else -100.0
    calmar = (cagr / mdd) if mdd > 0.1 else 0.0

    ws = [x for x in closed if x > 0]
    ls = [x for x in closed if x <= 0]
    pf = (sum(ws) / abs(sum(ls))) if ls and sum(ls) != 0 else (99.0 if ws else 0.0)
    wr = (len(ws) / len(closed) * 100.0) if closed else 0.0

    b0 = prep["BTCUSDT"]["c"][prep["BTCUSDT"]["idx"][master[0]]]
    b1 = prep["BTCUSDT"]["c"][prep["BTCUSDT"]["idx"][master[-1]]]
    btc_roi = (b1 / b0 - 1.0) * 100.0

    return {
        "end_eq": end_eq, "roi": roi, "cagr": cagr, "btc_roi": btc_roi,
        "alpha": roi - btc_roi, "mdd": mdd, "sharpe": sharpe, "sortino": sortino,
        "calmar": calmar, "pf": pf, "wr": wr, "trades": len(closed),
        "w": len(ws), "l": len(ls), "wk_pos_pct": wk_pos_pct,
    }


def main():
    syms = V9_CONFIG["symbols"]
    raw = load_or_fetch_all(syms)
    prep = {s: precompute_v9(raw[s]) for s in syms if len(raw.get(s, [])) > 210}
    active_syms = list(prep.keys())
    now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)

    windows = [
        ("2022 (Bear Crash)",    int(dt.datetime(2022, 2, 10, tzinfo=dt.timezone.utc).timestamp() * 1000), int(dt.datetime(2022, 12, 31, 23, 59, tzinfo=dt.timezone.utc).timestamp() * 1000)),
        ("2023 (Recuperación)",  int(dt.datetime(2023, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000),  int(dt.datetime(2023, 12, 31, 23, 59, tzinfo=dt.timezone.utc).timestamp() * 1000)),
        ("2024 (Bull + Halving)",int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000),  int(dt.datetime(2024, 12, 31, 23, 59, tzinfo=dt.timezone.utc).timestamp() * 1000)),
        ("2025 (Año Completo)",  int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000),  int(dt.datetime(2025, 12, 31, 23, 59, tzinfo=dt.timezone.utc).timestamp() * 1000)),
        ("2026 (Ene–Dic)",       int(dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000),  now_ms),
        ("COMPLETO (2022–2026)", int(dt.datetime(2022, 2, 10, tzinfo=dt.timezone.utc).timestamp() * 1000), now_ms),
    ]

    print("\n" + "═" * 108)
    print("📊 BACKTEST MULTI-AÑO V9.0 CTA TENDENCIA 4H (ESTÁNDAR TAKER 0.08% RT + 0.04% SLIPPAGE = 0.12% RT)")
    print("═" * 108)
    print(f"{'PERIODO':<22} {'EQUITY':>9} {'ROI':>8} {'BTC':>8} {'ALPHA':>8} {'MAXDD':>7} {'SHARPE':>6} {'PF':>5} {'TRADES':>7} {'WK+%':>6}")
    print("-" * 108)
    for lbl, a, b in windows:
        r = simulate_window(prep, active_syms, a, b, fee_rt=0.0012)
        if not r:
            continue
        print(
            f"{lbl:<22} ${r['end_eq']:>8,.0f} {r['roi']:>+7.1f}% {r['btc_roi']:>+7.1f}% "
            f"{r['alpha']:>+7.1f} -{r['mdd']:>5.1f}% {r['sharpe']:>6.2f} {r['pf']:>5.2f} "
            f"{r['trades']:>3}({r['w']}/{r['l']}) {r['wk_pos_pct']:>4.0f}%"
        )

    print("\n" + "═" * 108)
    print("💸 COMPARATIVA COSTOS DE EJECUCIÓN (2022–2026 COMPLETO): TAKER+SLIPPAGE vs MAKER/LIMIT")
    print("═" * 108)
    a_all, b_all = windows[-1][1], windows[-1][2]
    r_taker = simulate_window(prep, active_syms, a_all, b_all, fee_rt=0.0012)
    r_std = simulate_window(prep, active_syms, a_all, b_all, fee_rt=0.0008)
    r_maker = simulate_window(prep, active_syms, a_all, b_all, fee_rt=0.0004)
    print(f"  Taker Real (0.08% + 0.04% slip = 0.12% RT): ${r_taker['end_eq']:>8,.2f} ({r_taker['roi']:+6.2f}%) | PF {r_taker['pf']:.2f} | Sharpe {r_taker['sharpe']:.2f} | Calmar {r_taker['calmar']:.2f}")
    print(f"  Taker Puro (0.08% RT, sin slippage)       : ${r_std['end_eq']:>8,.2f} ({r_std['roi']:+6.2f}%) | PF {r_std['pf']:.2f} | Sharpe {r_std['sharpe']:.2f} | Calmar {r_std['calmar']:.2f}")
    print(f"  Maker/Limit Post-Only (0.04% RT)          : ${r_maker['end_eq']:>8,.2f} ({r_maker['roi']:+6.2f}%) | PF {r_maker['pf']:.2f} | Sharpe {r_maker['sharpe']:.2f} | Calmar {r_maker['calmar']:.2f}")
    print(f"  Ahorro neto Maker vs Taker Real           : ${r_maker['end_eq'] - r_taker['end_eq']:+,.2f} ({r_maker['roi'] - r_taker['roi']:+.2f} pts)")
    print("═" * 108)


if __name__ == "__main__":
    main()
