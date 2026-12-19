"""
ANTIGRAVITY V9.0 — MOTOR ÚNICO CTA TENDENCIA 4H (BINANCE FUTURES)
=================================================================
Arquitectura limpia y sin sobreajuste:
  - 1 solo motor (`V9_CTA_TREND_4H`), 1 solo pool unificado ($3,000 base), 1 solo ejecutor.
  - 9 activos 100% nativos de Binance Futures:
      BTCUSDT, ETHUSDT, SOLUSDT, LINKUSDT, BCHUSDT, XRPUSDT, UNIUSDT, SUIUSDT, PAXGUSDT
  - Señales y Trailing Stop calculados EXCLUSIVAMENTE sobre velas 4H CERRADAS (`klines[:-1]`).
  - Bidireccional (LONG / SHORT) con EMA20/50/200 + ADX(14) >= 22.
  - Sin Take Profit fijo: Trailing Stop monotónico 3.5x ATR(4H).
  - Sizing por riesgo fijo (2.0% del equity al SL, máx 4 posiciones, 3x leverage, tope 0.72x nocional/pos).

Uso:
  py demo_trifecta_2026.py --once       # Escaneo único + dashboard
  py demo_trifecta_2026.py --loop       # Correr 24/7 cada 5 min
  py demo_trifecta_2026.py --status     # Ver estado actual sin escanear
  py demo_trifecta_2026.py --reset      # Reiniciar cuenta Demo a $3,000
"""

import os
import json
import time
import math
import asyncio
import argparse
import urllib.request
import urllib.parse
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv

from engines.v9_cta.strategy import V9_CONFIG, V9CTAStrategy
from exchange_connector import ExchangeConnector

load_dotenv(".env.testnet")

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_portfolio_state.json")
BINANCE_FAPI_URL = "https://fapi.binance.com"
TAKER_FEE = V9_CONFIG["taker_fee"]  # 0.04% por lado (0.08% round-trip)

# Precisión de cantidad verificada para Binance Futures Testnet / Mainnet (9 activos nativos)
TESTNET_QTY_PRECISION: Dict[str, int] = {
    "BTCUSDT": 3, "ETHUSDT": 3, "SOLUSDT": 2,
    "LINKUSDT": 2, "BCHUSDT": 3, "XRPUSDT": 1,
    "UNIUSDT": 0, "SUIUSDT": 1, "PAXGUSDT": 3,
}


def send_telegram_alert(text: str):
    """Envía alerta en tiempo real al bot de Telegram si está configurado."""
    tok = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
    cid = os.getenv("TELEGRAM_CHAT_ID")
    if not tok or not cid:
        return
    try:
        data = urllib.parse.urlencode({"chat_id": cid, "text": text}).encode("utf-8")
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=data)
        urllib.request.urlopen(req, timeout=8)
    except Exception:
        pass


def fetch_binance_klines(symbol: str, interval: str, limit: int = 260) -> List:
    """Obtiene velas reales desde Binance Futures public API."""
    params = urllib.parse.urlencode({"symbol": symbol, "interval": interval, "limit": limit})
    url = f"{BINANCE_FAPI_URL}/fapi/v1/klines?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "AntigravityV9/9.0"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_binance_price(symbol: str) -> float:
    """Obtiene el último precio en tiempo real desde Binance Futures."""
    params = urllib.parse.urlencode({"symbol": symbol})
    url = f"{BINANCE_FAPI_URL}/fapi/v1/ticker/price?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "AntigravityV9/9.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return float(json.loads(resp.read().decode("utf-8"))["price"])


def init_default_state(start_equity: float = 3000.0) -> Dict:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return {
        "version": "9.0",
        "created_at": now_str,
        "last_updated": now_str,
        "scans_completed": 0,
        "global_regime": "NORMAL",
        "engines": {
            "V9": {
                "motor_id": V9_CONFIG["motor_id"],
                "name": "CTA Tendencia 4H Unificado (EMA20/50/200 + Trailing 3.5x ATR)",
                "symbols": list(V9_CONFIG["symbols"]),
                "initial_capital": 3000.0,
                "cash_balance": round(start_equity, 2),
                "realized_pnl": round(start_equity - 3000.0, 2),
                "v9_start_equity": round(start_equity, 2),
                "v9_started_at": datetime.now().strftime("%Y-%m-%d"),
                "v9_realized_pnl": 0.0,
                "wins": 0,
                "losses": 0,
                "open_positions": {},
                "closed_trades": [],
                "last_signal_bar_ts": {},
            }
        },
    }


def load_state() -> Dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
            if "engines" in st and "V9" in st["engines"]:
                eng = st["engines"]["V9"]
                eng["symbols"] = list(V9_CONFIG["symbols"])
                eng.setdefault("last_signal_bar_ts", {})
                eng.setdefault("v9_start_equity", eng.get("cash_balance", 3000.0))
                eng.setdefault("v9_started_at", st.get("created_at", "")[:10])
                eng.setdefault("v9_realized_pnl", 0.0)
                return st
            # Migración limpia si existe un estado antiguo V8 sin clave V9
            if "engines" in st:
                eq = 0.0
                for k in ("B1", "B2", "B3"):
                    if k in st["engines"]:
                        e = st["engines"][k]
                        eq += float(e.get("cash_balance", 0.0)) + sum(
                            float(p.get("unrealized_pnl", 0.0)) for p in e.get("open_positions", {}).values()
                        )
                migrated = init_default_state(start_equity=eq if eq > 0 else 2826.22)
                save_state(migrated)
                return migrated
        except Exception:
            pass
    state = init_default_state(start_equity=2826.22)
    save_state(state)
    return state


def save_state(state: Dict):
    state["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def _record_closed_trade(eng: Dict, sym: str, pos: Dict, close_price: float, reason: str) -> float:
    side = pos["side"]
    entry = float(pos["entry_price"])
    qty = float(pos["quantity"])
    notional = float(pos["notional"])
    raw_pnl = (close_price - entry) * qty if side == "LONG" else (entry - close_price) * qty
    net_pnl = round(raw_pnl - notional * TAKER_FEE * 2, 2)

    eng["cash_balance"] = round(float(eng["cash_balance"]) + net_pnl, 2)
    eng["realized_pnl"] = round(float(eng.get("realized_pnl", 0.0)) + net_pnl, 2)
    eng["v9_realized_pnl"] = round(float(eng.get("v9_realized_pnl", 0.0)) + net_pnl, 2)
    if net_pnl >= 0:
        eng["wins"] = int(eng.get("wins", 0)) + 1
    else:
        eng["losses"] = int(eng.get("losses", 0)) + 1

    eng["closed_trades"].append({
        "symbol": sym,
        "side": side,
        "entry_price": entry,
        "exit_price": close_price,
        "net_pnl": net_pnl,
        "reason_entry": pos.get("reason", ""),
        "reason_exit": reason,
        "opened_at": pos.get("opened_at", ""),
        "closed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return net_pnl


def sync_positions_to_binance_demo_api(state: Dict) -> List[str]:
    """
    Sincronización ÚNICA y bidireccional V9 -> Binance Futures Testnet.
    1. Si una posición V9 ya enviada dejó de existir en Binance, registra su cierre real por SL.
    2. Cierra cualquier posición huérfana no incluida en V9 (las antiguas bloqueadas por -2022 se ignoran).
    3. Actualiza STOP_MARKET en Binance cuando el Trailing Stop 4H avanza.
    4. Abre nuevas posiciones V9 con leverage 3x y STOP_MARKET (sin Take Profit fijo).
    """
    sync_logs: List[str] = []
    try:
        conn = ExchangeConnector(motor="B2", environment="testnet")
        if not conn.connect():
            return sync_logs
    except Exception as e:
        sync_logs.append(f"Aviso conexión API Testnet V9: {e}")
        return sync_logs

    try:
        exchange_positions = conn.get_open_positions()
    except Exception as e:
        sync_logs.append(f"Aviso leyendo posiciones Testnet: {e}")
        return sync_logs

    ex_map = {(p["symbol"], p["side"]): p for p in exchange_positions}
    eng = state["engines"]["V9"]

    async def _run_sync():
        # 1. Detectar posiciones V9 cuyo STOP_MARKET ya fue ejecutado en Binance Testnet
        for sym in list(eng["open_positions"].keys()):
            pos = eng["open_positions"][sym]
            side = pos["side"]
            if pos.get("binance_demo_order_id") and (sym, side) not in ex_map:
                eng["open_positions"].pop(sym)
                close_px = float(pos.get("sl_synced_price") or pos.get("stop_loss") or pos.get("current_price") or pos["entry_price"])
                net = _record_closed_trade(eng, sym, pos, close_px, "EXCHANGE_STOP_LOSS")
                sync_logs.append(
                    f"[API TESTNET V9] SL ejecutado en exchange: {side} {sym} @ ${close_px:,.4f} | PnL Neto: ${net:+,.2f}"
                )

        desired_map = {(sym, pos["side"]): pos for sym, pos in eng["open_positions"].items()}

        # 2. Cerrar posiciones huérfanas de versiones anteriores
        for (sym, side), ex_pos in ex_map.items():
            if (sym, side) in desired_map:
                continue
            qty = abs(float(ex_pos.get("quantity", 0) or 0))
            if qty <= 0:
                continue
            close_side = "SELL" if side == "LONG" else "BUY"
            try:
                await conn.cancel_all_orders(sym, position_side=side)
            except Exception:
                pass
            try:
                conn.client._request_futures_api("delete", "algoOpenOrders", True, data={"symbol": sym})
            except Exception:
                pass
            try:
                order = await conn.create_order(
                    symbol=sym, side=close_side, positionSide=side,
                    order_type="MARKET", quantity=qty
                )
                sync_logs.append(f"[API TESTNET - CLEANUP] Cerrada huérfana {side} {qty} {sym} (OID: {order.get('orderId')})")
            except Exception as e:
                sync_logs.append(f"[API TESTNET - CLEANUP] No se pudo cerrar {side} {sym}: {str(e)[:60]}")

        # 3. Actualizar Trailing SL en Binance cuando haya avanzado
        for (sym, side), pos in desired_map.items():
            if (sym, side) not in ex_map:
                continue
            cur_sl = float(pos.get("stop_loss", 0) or 0)
            if cur_sl > 0 and pos.get("sl_synced_price") != cur_sl:
                ex_qty = abs(float(ex_map[(sym, side)].get("quantity", pos["quantity"]) or pos["quantity"]))
                exit_side = "SELL" if side == "LONG" else "BUY"
                try:
                    await conn.cancel_all_orders(sym, position_side=side, order_types=["STOP_MARKET"])
                    await conn.create_order(
                        symbol=sym, side=exit_side, positionSide=side,
                        order_type="STOP_MARKET", quantity=ex_qty,
                        stopPrice=cur_sl, closePosition=False
                    )
                    pos["sl_synced_price"] = cur_sl
                    sync_logs.append(f"[API TESTNET V9] Trailing SL actualizado {sym} {side}: ${cur_sl:,.4f}")
                except Exception as e:
                    sync_logs.append(f"[API TESTNET V9] Aviso SL update {sym}: {str(e)[:60]}")

        # 4. Abrir nuevas posiciones V9 (leverage 3x, sin TP fijo, solo STOP_MARKET)
        for (sym, side), pos in desired_map.items():
            if (sym, side) in ex_map or pos.get("binance_demo_order_id"):
                continue
            prec = TESTNET_QTY_PRECISION.get(sym, 2)
            factor = 10 ** prec
            qty = math.floor(float(pos["quantity"]) * factor) / factor
            if qty <= 0:
                continue
            order_side = "BUY" if side == "LONG" else "SELL"
            exit_side = "SELL" if side == "LONG" else "BUY"
            try:
                conn.configure_margin(sym)
            except Exception:
                pass
            try:
                conn.change_leverage(sym, int(pos.get("leverage", V9_CONFIG["leverage"])))
            except Exception:
                pass
            try:
                order = await conn.create_order(
                    symbol=sym, side=order_side, positionSide=side,
                    order_type="MARKET", quantity=qty
                )
                pos["binance_demo_order_id"] = order.get("orderId")
                sync_logs.append(f"[API TESTNET V9] ABIERTA {side} {qty} {sym} (OID: {order.get('orderId')})")
                if float(pos.get("stop_loss", 0) or 0) > 0:
                    try:
                        await conn.create_order(
                            symbol=sym, side=exit_side, positionSide=side,
                            order_type="STOP_MARKET", quantity=qty,
                            stopPrice=float(pos["stop_loss"]), closePosition=False
                        )
                        pos["sl_synced_price"] = float(pos["stop_loss"])
                    except Exception as sl_err:
                        sync_logs.append(f"[API TESTNET V9] Aviso STOP_MARKET {sym}: {str(sl_err)[:60]}")
            except Exception as e:
                sync_logs.append(f"[API TESTNET V9] Error abriendo {sym}: {str(e)[:70]}")

    try:
        asyncio.run(_run_sync())
    except Exception as e:
        sync_logs.append(f"Error loop async sync V9: {e}")

    return sync_logs


def run_live_scan(state: Dict) -> Dict:
    """
    Ejecuta un ciclo completo del motor único V9 CTA Tendencia 4H:
    - Evalúa entradas y Trailing Stop exclusivamente sobre velas 4H CERRADAS (`klines[:-1]`).
    - Monitorea disparo de SL con precio en vivo.
    - Sincroniza 1:1 con Binance Futures Testnet.
    """
    v9 = V9CTAStrategy(V9_CONFIG)
    eng = state["engines"]["V9"]
    events: List[str] = []
    diagnostics: List[Dict] = []
    live_prices: Dict[str, float] = {}
    bar_data: Dict[str, Dict] = {}
    candidates = []

    for sym in V9_CONFIG["symbols"]:
        try:
            klines_4h = fetch_binance_klines(sym, "4h", limit=260)
            live_price = float(klines_4h[-1][4])
            live_prices[sym] = live_price

            sig, diag = v9.analyze_closed_4h(sym, klines_4h)
            bar_data[sym] = diag
            diagnostics.append({
                "symbol": sym,
                "price": live_price,
                "closed_close": diag["closed_close"],
                "adx": diag["adx"],
                "atr": diag["atr"],
                "trend_state": diag["trend_state"],
                "status": diag["status"],
            })

            if sym == "BTCUSDT" and diag["closed_close"] > 0:
                state["global_regime"] = "BULL" if diag["closed_close"] >= diag["ema200"] else "BEAR"

            if sig:
                last_ts = int(eng["last_signal_bar_ts"].get(sym, 0) or 0)
                if sig.bar_ts > last_ts:
                    candidates.append((sig.adx_4h, sig))
                else:
                    diagnostics[-1]["status"] = f"Señal {sig.side} ya procesada en esta vela 4H"
        except Exception as e:
            diagnostics.append({
                "symbol": sym, "price": 0.0, "closed_close": 0.0,
                "adx": 0.0, "atr": 0.0, "trend_state": "ERR",
                "status": f"Error: {str(e)[:40]}",
            })

    # 1. Actualizar PnL flotante, verificar SL en vivo y mover Trailing Stop solo en nueva vela 4H cerrada
    to_close = []
    for sym, pos in eng["open_positions"].items():
        price = live_prices.get(sym, float(pos["entry_price"]))
        pos["current_price"] = price
        side = pos["side"]
        entry = float(pos["entry_price"])
        qty = float(pos["quantity"])
        notional = float(pos["notional"])
        raw_pnl = (price - entry) * qty if side == "LONG" else (entry - price) * qty
        net_pnl = raw_pnl - notional * TAKER_FEE * 2
        pos["unrealized_pnl"] = round(net_pnl, 2)
        pos["unrealized_pnl_pct"] = round((net_pnl / float(pos["margin"])) * 100.0, 2) if float(pos["margin"]) > 0 else 0.0

        sl = float(pos.get("stop_loss", 0.0) or 0.0)
        hit_sl = (sl > 0 and price <= sl) if side == "LONG" else (sl > 0 and price >= sl)
        if hit_sl:
            to_close.append((sym, sl, "TRAILING_SL"))
            continue

        info = bar_data.get(sym)
        if info and info["bar_ts"] > int(pos.get("last_trail_bar_ts", 0) or 0):
            new_sl = v9.compute_trailing_sl(sym, side, sl, info["closed_close"], info["atr"])
            pos["last_trail_bar_ts"] = info["bar_ts"]
            if new_sl != sl:
                pos["stop_loss"] = new_sl
                events.append(f"[V9] 🔒 TRAILING SL 4H actualizado {sym} {side}: ${sl:,.4f} -> ${new_sl:,.4f}")

    for sym, close_px, reason in to_close:
        pos = eng["open_positions"].pop(sym)
        net = _record_closed_trade(eng, sym, pos, close_px, reason)
        events.append(f"[V9] CERRADA {pos['side']} {sym} @ ${close_px:,.4f} ({reason}) -> PnL Neto: ${net:+,.2f}")

    # 2. Abrir nuevas señales ordenadas por mayor ADX(4H) hasta max_open_positions = 4
    candidates.sort(key=lambda x: x[0], reverse=True)
    for _, sig in candidates:
        if sig.symbol in eng["open_positions"]:
            continue
        if len(eng["open_positions"]) >= V9_CONFIG["max_open_positions"]:
            break
        cur_unr = sum(float(p.get("unrealized_pnl", 0.0)) for p in eng["open_positions"].values())
        cur_eq = float(eng["cash_balance"]) + cur_unr
        live_entry = live_prices.get(sig.symbol, sig.entry_price)
        margin, notional, qty, lev = v9.calculate_position_sizing(cur_eq, live_entry, sig.sl_dist)
        if qty <= 0 or margin <= 0:
            continue

        eng["last_signal_bar_ts"][sig.symbol] = sig.bar_ts
        eng["open_positions"][sig.symbol] = {
            "symbol": sig.symbol,
            "side": sig.side,
            "entry_price": live_entry,
            "current_price": live_entry,
            "quantity": round(qty, 4),
            "margin": margin,
            "leverage": lev,
            "notional": notional,
            "stop_loss": sig.stop_loss,
            "take_profit": 0.0,
            "unrealized_pnl": 0.0,
            "unrealized_pnl_pct": 0.0,
            "reason": sig.reason,
            "signal_bar_ts": sig.bar_ts,
            "last_trail_bar_ts": sig.bar_ts,
            "opened_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        events.append(
            f"[V9] NUEVA ENTRADA {sig.side} {sig.symbol} @ ${live_entry:,.4f} | "
            f"Margen: ${margin:.0f} ({lev}x = ${notional:.0f}) | SL: ${sig.stop_loss:,.4f} | "
            f"Sin TP fijo (Trail 3.5x ATR) | ADX={sig.adx_4h:.1f}"
        )

    # 3. Sincronizar con Binance Demo Testnet
    events.extend(sync_positions_to_binance_demo_api(state))

    if events:
        send_telegram_alert("⚡ ACTUALIZACIÓN V9.0 CTA TENDENCIA 4H:\n" + "\n".join(f"• {e}" for e in events[:8]))

    state["scans_completed"] = int(state.get("scans_completed", 0)) + 1
    save_state(state)
    return {"diagnostics": diagnostics, "events": events}


def print_dashboard(state: Dict, scan_result: Optional[Dict] = None):
    eng = state["engines"]["V9"]
    unr = sum(float(p.get("unrealized_pnl", 0.0)) for p in eng["open_positions"].values())
    eq = float(eng["cash_balance"]) + unr
    init_cap = float(eng["initial_capital"])
    tot_roi = ((eq - init_cap) / init_cap * 100.0) if init_cap > 0 else 0.0
    v9_start = float(eng.get("v9_start_equity", eq))
    v9_pnl = eq - v9_start
    v9_roi = (v9_pnl / v9_start * 100.0) if v9_start > 0 else 0.0

    print("\n" + "═" * 100)
    print("🏦 PANEL DEMO BINANCE FUTURES — ANTIGRAVITY V9.0 CTA TENDENCIA 4H (UNIFICADO)")
    print(f"🕒 Actualizado: {state['last_updated']} | Escaneos: {state['scans_completed']} | Régimen BTC: {state.get('global_regime', 'NORMAL')}")
    print("═" * 100)
    print(
        f"💰 TOTAL HISTÓRICO: ${eq:,.2f} / ${init_cap:,.2f} ({tot_roi:+.2f}%) | "
        f"ETAPA V9 (desde {eng.get('v9_started_at', '-')}): ${v9_pnl:+,.2f} ({v9_roi:+.2f}%)"
    )
    print(
        f"📊 Posiciones: {len(eng['open_positions'])}/{V9_CONFIG['max_open_positions']} | "
        f"W/L V9: {eng['wins']}/{eng['losses']} | Flotante: ${unr:+,.2f} | "
        f"Riesgo/Trade: {V9_CONFIG['risk_per_trade_pct']*100:.1f}% | Trail: {V9_CONFIG['trail_atr_mult']:.1f}x ATR(4H)"
    )
    if eng["open_positions"]:
        print("-" * 100)
        for sym, p in eng["open_positions"].items():
            print(
                f"   👉 [{p['side']}] {sym}: Entrada ${p['entry_price']:,.4f} -> Actual ${p['current_price']:,.4f} | "
                f"Margen ${p['margin']:.0f} ({p['leverage']}x) | Trail SL ${p['stop_loss']:,.4f} | "
                f"PnL: ${p['unrealized_pnl']:+,.2f} ({p['unrealized_pnl_pct']:+.2f}%)"
            )
    print("═" * 100)

    if scan_result:
        if scan_result["events"]:
            print("\n⚡ EVENTOS:")
            for ev in scan_result["events"]:
                print(f"   ✅ {ev}")
        print("\n📡 RADAR 4H (VELAS CERRADAS — 9 ACTIVOS NATIVOS):")
        for d in scan_result["diagnostics"]:
            print(
                f"   • {d['symbol']:<10} | Vivo: ${d['price']:>9,.4f} | Cierre 4H: ${d['closed_close']:>9,.4f} | "
                f"ADX:{d['adx']:>4.1f} | {d['trend_state']:<12} | {d['status']}"
            )
    print("")


def _build_demo_telegram_text(state: Dict) -> str:
    eng = state["engines"]["V9"]
    unr = sum(float(p.get("unrealized_pnl", 0.0)) for p in eng["open_positions"].values())
    eq = float(eng["cash_balance"]) + unr
    init_cap = float(eng["initial_capital"])
    tot_roi = ((eq - init_cap) / init_cap * 100.0) if init_cap > 0 else 0.0
    v9_start = float(eng.get("v9_start_equity", eq))
    v9_pnl = eq - v9_start
    v9_roi = (v9_pnl / v9_start * 100.0) if v9_start > 0 else 0.0

    lines = [
        "🏦 *ANTIGRAVITY V9.0 — CTA TENDENCIA 4H*",
        f"🕒 `{state['last_updated']}` | Escaneos: `{state.get('scans_completed', 0)}` | BTC: *{state.get('global_regime', 'NORMAL')}*\n",
        f"💰 *TOTAL HISTÓRICO*: `${eq:,.2f}` / `${init_cap:,.2f}` (`{tot_roi:+.2f}%`)",
        f"🚀 *ETAPA V9* (`{eng.get('v9_started_at', '-')}`): `${v9_pnl:+,.2f}` (`{v9_roi:+.2f}%`)",
        f"📊 *Posiciones*: `{len(eng['open_positions'])}/{V9_CONFIG['max_open_positions']}` | *W/L*: `{eng['wins']}/{eng['losses']}` | *Flotante*: `${unr:+,.2f}`",
    ]
    if eng["open_positions"]:
        lines.append("")
        for sym, p in eng["open_positions"].items():
            lines.append(
                f"   • `{p['side']}` *{sym}*: `${p['entry_price']:,.4f}` → `${p['current_price']:,.4f}` "
                f"| SL: `${p['stop_loss']:,.4f}` | PnL: `${p['unrealized_pnl']:+,.2f}` (`{p['unrealized_pnl_pct']:+.2f}%`)"
            )
    else:
        lines.append("\nℹ️ _Sin posiciones abiertas — esperando cruce EMA20/50 + ADX≥22 en cierre 4H._")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Antigravity V9.0 CTA Tendencia 4H")
    parser.add_argument("--once", action="store_true", help="Escaneo único en vivo")
    parser.add_argument("--loop", action="store_true", help="Correr 24/7 cada N segundos")
    parser.add_argument("--interval", type=int, default=300, help="Segundos entre escaneos (default: 300)")
    parser.add_argument("--status", action="store_true", help="Mostrar estado guardado sin escanear")
    parser.add_argument("--reset", action="store_true", help="Reiniciar cuenta Demo V9 a $3,000")
    args = parser.parse_args()

    if args.reset:
        state = init_default_state(start_equity=3000.0)
        save_state(state)
        print("✅ Portafolio Demo V9 reiniciado a $3,000.00.")
        print_dashboard(state)
        return

    state = load_state()

    if args.status:
        print_dashboard(state)
        return

    if args.loop:
        print(f"🚀 Iniciando V9.0 CTA Tendencia 4H (Intervalo: {args.interval}s)...")
        try:
            while True:
                res = run_live_scan(state)
                print_dashboard(state, res)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\n🛑 V9.0 pausado por el usuario.")
        return

    res = run_live_scan(state)
    print_dashboard(state, res)


if __name__ == "__main__":
    main()
