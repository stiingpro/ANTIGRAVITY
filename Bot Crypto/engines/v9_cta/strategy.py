"""
V9.0 CTA TENDENCIA 4H UNIFICADO
================================
Motor único institucional de seguimiento de tendencia sobre velas 4H CERRADAS.

Filosofía:
- Un solo pool unificado ($3,000 base), sin fragmentación entre motores opuestos.
- 9 activos 100% nativos de Binance Futures (sin errores TradFi -4411/-1121).
- Señales evaluadas EXCLUSIVAMENTE sobre velas 4H cerradas (klines[:-1]).
- Sin Take Profit fijo: las tendencias corren hasta que el Trailing Stop 3.5x ATR(4H) las saca.
- Sizing por riesgo fijo (2.0% del equity al SL, máx 4 posiciones, 3x leverage, tope 0.72x equity nocional/pos).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import math


V9_CONFIG: Dict = {
    "motor_id": "V9_CTA_TREND_4H",
    "version": "9.0",
    "timeframe": "4h",
    "symbols": [
        "BTCUSDT", "ETHUSDT", "SOLUSDT",
        "LINKUSDT", "BCHUSDT", "XRPUSDT",
        "UNIUSDT", "SUIUSDT", "PAXGUSDT",
    ],
    "ema_fast": 20,
    "ema_mid": 50,
    "ema_macro": 200,
    "atr_period": 14,
    "adx_period": 14,
    "adx_min": 22.0,
    "trail_atr_mult": 3.5,
    "risk_per_trade_pct": 0.020,       # 2.0% del equity en riesgo por SL
    "min_sl_pct": 0.020,               # Mínimo 2.0% de distancia de SL
    "max_sl_pct": 0.060,               # Máximo 6.0% de distancia de SL
    "max_open_positions": 4,
    "leverage": 3,
    "max_notional_pct_per_pos": 0.72,  # 4 * 0.72 = 2.88x máx agregado (colchón vs -2019)
    "taker_fee": 0.0004,               # 0.04% por lado (0.08% round-trip)
}

PRICE_PRECISION: Dict[str, int] = {
    "BTCUSDT": 1, "ETHUSDT": 2, "SOLUSDT": 2,
    "LINKUSDT": 3, "BCHUSDT": 2, "XRPUSDT": 4,
    "UNIUSDT": 3, "SUIUSDT": 4, "PAXGUSDT": 2,
}


@dataclass
class V9Signal:
    symbol: str
    side: str          # "LONG" or "SHORT"
    entry_price: float
    stop_loss: float
    sl_dist: float
    atr_4h: float
    adx_4h: float
    bar_ts: int
    reason: str


class V9CTAStrategy:
    """Estrategia CTA Tendencia 4H (EMA20/50/200 + ADX>=22 + Trailing 3.5x ATR)."""

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or V9_CONFIG
        self.ema_fast = int(self.config.get("ema_fast", 20))
        self.ema_mid = int(self.config.get("ema_mid", 50))
        self.ema_macro = int(self.config.get("ema_macro", 200))
        self.atr_period = int(self.config.get("atr_period", 14))
        self.adx_period = int(self.config.get("adx_period", 14))
        self.adx_min = float(self.config.get("adx_min", 22.0))
        self.trail_atr_mult = float(self.config.get("trail_atr_mult", 3.5))
        self.risk_per_trade_pct = float(self.config.get("risk_per_trade_pct", 0.020))
        self.min_sl_pct = float(self.config.get("min_sl_pct", 0.020))
        self.max_sl_pct = float(self.config.get("max_sl_pct", 0.060))
        self.max_open_positions = int(self.config.get("max_open_positions", 4))
        self.leverage = int(self.config.get("leverage", 3))
        self.max_notional_pct = float(self.config.get("max_notional_pct_per_pos", 0.72))

    @staticmethod
    def _ema_series(closes: List[float], period: int) -> List[float]:
        """EMA exacta con semilla closes[0] (consistente con el backtest 11 meses V9)."""
        if not closes:
            return []
        k = 2.0 / (period + 1.0)
        out = [closes[0]]
        for val in closes[1:]:
            out.append(val * k + out[-1] * (1.0 - k))
        return out

    @staticmethod
    def _atr_last(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> float:
        """ATR simple sobre las últimas `period` barras (consistente con el backtest V9)."""
        n = len(closes)
        if n < 2:
            return 0.0
        trs = [highs[0] - lows[0]]
        for i in range(1, n):
            trs.append(max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            ))
        window = trs[-period:] if len(trs) >= period else trs
        return sum(window) / len(window)

    @staticmethod
    def _adx_last(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> float:
        """ADX de Wilder (consistente con el backtest 11 meses V9)."""
        n = len(closes)
        if n <= period:
            return 20.0
        pdm = [0.0] * n
        mdm = [0.0] * n
        tr = [0.0] * n
        tr[0] = highs[0] - lows[0]
        for i in range(1, n):
            up = highs[i] - highs[i - 1]
            dn = lows[i - 1] - lows[i]
            pdm[i] = up if (up > dn and up > 0.0) else 0.0
            mdm[i] = dn if (dn > up and dn > 0.0) else 0.0
            tr[i] = max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        atr_s = sum(tr[:period]) / period
        p_s = sum(pdm[:period]) / period
        m_s = sum(mdm[:period]) / period
        adx_val = 20.0
        for i in range(period, n):
            atr_s = (atr_s * (period - 1) + tr[i]) / period
            p_s = (p_s * (period - 1) + pdm[i]) / period
            m_s = (m_s * (period - 1) + mdm[i]) / period
            if atr_s > 0.0:
                pdi = 100.0 * p_s / atr_s
                mdi = 100.0 * m_s / atr_s
                denom = pdi + mdi
                dx = (100.0 * abs(pdi - mdi) / denom) if denom > 0.0 else 0.0
                adx_val = (adx_val * (period - 1) + dx) / period
        return adx_val

    def compute_indicators(self, klines_closed: List) -> Dict[str, float]:
        """Calcula indicadores exclusivamente sobre una serie de velas 4H ya cerradas."""
        highs = [float(k[2]) for k in klines_closed]
        lows = [float(k[3]) for k in klines_closed]
        closes = [float(k[4]) for k in klines_closed]

        e20_s = self._ema_series(closes, self.ema_fast)
        e50_s = self._ema_series(closes, self.ema_mid)
        e200_s = self._ema_series(closes, self.ema_macro)
        atr_val = self._atr_last(highs, lows, closes, self.atr_period)
        adx_val = self._adx_last(highs, lows, closes, self.adx_period)

        return {
            "bar_ts": int(klines_closed[-1][0]),
            "closed_close": closes[-1],
            "ema20": e20_s[-1],
            "ema50": e50_s[-1],
            "ema200": e200_s[-1],
            "prev_ema20": e20_s[-2],
            "prev_ema50": e50_s[-2],
            "atr": atr_val,
            "adx": adx_val,
        }

    def analyze_closed_4h(self, symbol: str, klines_4h: List) -> Tuple[Optional[V9Signal], Dict]:
        """
        Analiza un par descartando SIEMPRE la última vela abierta (`klines_4h[:-1]`).
        Retorna (V9Signal | None, diag_dict).
        """
        if not klines_4h or len(klines_4h) < 207:
            return None, {
                "symbol": symbol, "bar_ts": 0, "closed_close": 0.0,
                "ema20": 0.0, "ema50": 0.0, "ema200": 0.0,
                "atr": 0.0, "adx": 0.0, "trend_state": "N/A",
                "status": "Insuficientes velas 4H cerradas",
            }

        closed = klines_4h[:-1]
        ind = self.compute_indicators(closed)
        cl = ind["closed_close"]
        e20 = ind["ema20"]
        e50 = ind["ema50"]
        e200 = ind["ema200"]
        pe20 = ind["prev_ema20"]
        pe50 = ind["prev_ema50"]
        atr = ind["atr"]
        adx = ind["adx"]
        bar_ts = ind["bar_ts"]

        if cl > e20 > e50 > e200:
            trend_state = "BULL_ALIGNED"
        elif cl < e20 < e50 < e200:
            trend_state = "BEAR_ALIGNED"
        elif cl >= e200:
            trend_state = "BULL_MIXED"
        else:
            trend_state = "BEAR_MIXED"

        diag = {
            "symbol": symbol,
            "bar_ts": bar_ts,
            "closed_close": cl,
            "ema20": e20,
            "ema50": e50,
            "ema200": e200,
            "atr": atr,
            "adx": adx,
            "trend_state": trend_state,
            "status": f"Esperando cruce EMA20/50 ({trend_state})",
        }

        if atr <= 0.0 or cl <= 0.0 or math.isnan(atr) or math.isnan(adx):
            diag["status"] = "Indicadores inválidos (ATR/ADX)"
            return None, diag

        if adx < self.adx_min:
            diag["status"] = f"Sin fuerza de tendencia (ADX {adx:.1f} < {self.adx_min:.0f})"
            return None, diag

        prec = PRICE_PRECISION.get(symbol, 2)
        sl_dist = max(cl * self.min_sl_pct, min(cl * self.max_sl_pct, self.trail_atr_mult * atr))

        if cl > e20 > e50 > e200 and pe20 <= pe50:
            sl = round(cl - sl_dist, prec)
            reason = f"V9 CTA LONG 4H: EMA20x50↑ > EMA200 | ADX={adx:.1f} | Trail={self.trail_atr_mult:.1f}xATR"
            diag["status"] = f"SEÑAL LONG (ADX {adx:.1f})"
            return V9Signal(
                symbol=symbol, side="LONG", entry_price=cl,
                stop_loss=sl, sl_dist=sl_dist, atr_4h=atr,
                adx_4h=adx, bar_ts=bar_ts, reason=reason,
            ), diag

        if cl < e20 < e50 < e200 and pe20 >= pe50:
            sl = round(cl + sl_dist, prec)
            reason = f"V9 CTA SHORT 4H: EMA20x50↓ < EMA200 | ADX={adx:.1f} | Trail={self.trail_atr_mult:.1f}xATR"
            diag["status"] = f"SEÑAL SHORT (ADX {adx:.1f})"
            return V9Signal(
                symbol=symbol, side="SHORT", entry_price=cl,
                stop_loss=sl, sl_dist=sl_dist, atr_4h=atr,
                adx_4h=adx, bar_ts=bar_ts, reason=reason,
            ), diag

        return None, diag

    def compute_trailing_sl(
        self, symbol: str, side: str, current_sl: float, closed_close: float, closed_atr: float
    ) -> float:
        """Trailing Stop monotónico 3.5x ATR(4H): nunca retrocede en contra de la posición."""
        if closed_atr <= 0.0 or closed_close <= 0.0:
            return current_sl
        prec = PRICE_PRECISION.get(symbol, 2)
        if side == "LONG":
            candidate = round(closed_close - self.trail_atr_mult * closed_atr, prec)
            return candidate if (current_sl <= 0.0 or candidate > current_sl) else current_sl
        else:
            candidate = round(closed_close + self.trail_atr_mult * closed_atr, prec)
            return candidate if (current_sl <= 0.0 or candidate < current_sl) else current_sl

    def calculate_position_sizing(
        self, equity: float, entry_price: float, sl_dist: float
    ) -> Tuple[float, float, float, int]:
        """
        Retorna (margin, notional, qty, leverage) con riesgo fijo (2.0% del equity al SL)
        y tope nocional de 0.72x equity por posición (2.88x máx agregado con 4 cupos).
        """
        if equity <= 0.0 or entry_price <= 0.0 or sl_dist <= 0.0:
            return 0.0, 0.0, 0.0, self.leverage
        sl_pct = sl_dist / entry_price
        risk_usd = equity * self.risk_per_trade_pct
        max_notional = equity * self.max_notional_pct
        notional = min(max_notional, risk_usd / sl_pct)
        margin = notional / float(self.leverage)
        qty = notional / entry_price
        return round(margin, 2), round(notional, 2), qty, self.leverage
