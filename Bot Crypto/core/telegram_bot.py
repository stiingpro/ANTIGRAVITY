import os
import math
import logging
import asyncio
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logger = logging.getLogger('Core.Telegram')

# ─── Backtest Baseline Metrics (V9.0 CTA Tendencia 4H — Ene-Dic 2026, Velas 4H Cerradas) ───
BACKTEST_METRICS = {
    'V9': {
        'name': 'V9 CTA Trend 4H', 'tf': '4H cerrado', 'style': 'EMA20/50/200 + ADX>=22 + Trail 3.5xATR',
        'symbols': ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'LINKUSDT', 'BCHUSDT', 'XRPUSDT', 'UNIUSDT', 'SUIUSDT', 'PAXGUSDT'],
        'phase_a': {'roi': 23.80, 'pnl': 714.11, 'wr': 38.2, 'sharpe': 1.45, 'mdd': 15.2, 'pf': 1.96, 'trades': 34},
        'phase_b': {'roi': 23.68, 'pnl': 710.29, 'wr': 66.7, 'sharpe': 2.40, 'mdd': 5.3, 'pf': 17.39, 'trades': 6},
    }
}


class TelegramInterface:
    """
    Interfaz de Control y Alertas (Telegram).
    Comandos: start, help, status, balance, positions, report, metrics, risk, pnl, sharpe, kill
    """
    def __init__(self, orchestrator):
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_TOKEN")
        self.chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        self.orchestrator = orchestrator
        self.bot = None
        self.dp = None
        self.polling_task = None
        self.start_time = datetime.utcnow()

    async def start(self):
        if not self.token:
            logger.warning("⚠️ Telegram Token no encontrado. Bot DESACTIVADO.")
            return

        self.bot = Bot(token=self.token)
        self.dp = Dispatcher()
        
        # ─── Registrar TODOS los comandos ───
        commands = [
            ("start", self.cmd_start),
            ("help", self.cmd_help),
            ("status", self.cmd_status),
            ("balance", self.cmd_balance),
            ("positions", self.cmd_positions),
            ("report", self.cmd_report),
            ("metrics", self.cmd_metrics),
            ("risk", self.cmd_risk),
            ("pnl", self.cmd_pnl),
            ("sharpe", self.cmd_sharpe),
            ("kill", self.cmd_kill),
            ("local_positions", self.cmd_positions), # ALIAS LOCAL PARA BYPASS RAILWAY
            ("closeb1", self.cmd_closeb1),
            ("closeb2", self.cmd_closeb2),
            ("closeb3", self.cmd_closeb3),
            ("closev9", self.cmd_closev9),
            ("tendencia", self.cmd_tendencia),
            ("analista", self.cmd_analista),
            ("quant", self.cmd_quant),
            ("demo", self.cmd_demo),
        ]
        for cmd_name, handler in commands:
            self.dp.message(Command(cmd_name))(handler)

        # Cualquier frase en texto libre (sin `/`) responde 1 solo mensaje limpio
        self.dp.message()(self.handle_free_text)

        logger.info("🤖 Telegram Bot Iniciado (modo silencioso, comandos + texto libre V9).")
        
        self.polling_task = asyncio.create_task(self.dp.start_polling(self.bot))

    async def stop(self):
        if self.polling_task:
            self.polling_task.cancel()
        if self.bot:
            await self.bot.session.close()

    async def send_alert(self, message: str):
        if self.bot and self.chat_id:
            try:
                await self.bot.send_message(self.chat_id, message, parse_mode="Markdown")
            except Exception as e:
                logger.error(f"❌ Error enviando alerta TG: {e}")

    def _uptime(self):
        delta = datetime.utcnow() - self.start_time
        hours, remainder = divmod(int(delta.total_seconds()), 3600)
        minutes, _ = divmod(remainder, 60)
        return f"{hours}h {minutes}m"

    # ═══════════════════════════════════════════════════
    #  COMANDOS BÁSICOS
    # ═══════════════════════════════════════════════════

    async def cmd_start(self, message: types.Message):
        await message.answer(
            "🚀 *Antigravity V9.0 — CTA Tendencia 4H*\n\n"
            "• Motor único unificado (sin conflicto de doble bot)\n"
            "• 9 activos nativos de Binance Futures\n"
            "• Señales y Trailing Stop 3.5x ATR en velas 4H cerradas\n"
            "• Riesgo fijo: 2.0% por trade | Máx 4 posiciones | 3x lev\n\n"
            "Usa /demo para ver el estado en vivo o /help para todos los comandos.",
            parse_mode="Markdown"
        )

    async def cmd_help(self, message: types.Message):
        await message.answer(
            "📋 *COMANDOS DISPONIBLES (V9.0)*\n\n"
            "📊 *Monitoreo 24/7:*\n"
            "/demo — 🏦 Panel en vivo V9.0 CTA Tendencia 4H\n"
            "/status — Estado del motor único\n"
            "/balance — Balance en Binance Demo Testnet\n"
            "/positions — Posiciones abiertas en Binance Demo\n\n"
            "📈 *Métricas e Informes:*\n"
            "/report — Informe ejecutivo V9.0\n"
            "/metrics — Backtest 11 meses y 66d\n"
            "/pnl — P&L y etapa V9\n"
            "/sharpe — Sharpe y Profit Factor\n"
            "/risk — Análisis de riesgo (MDD)\n\n"
            "⚠️ *Control:*\n"
            "/kill — 🛑 Emergencia: Detener V9\n"
            "/closev9 — 🔒 Cerrar posiciones gestionadas por V9\n\n"
            "🔍 *Análisis Senior:*\n"
            "/tendencia — 📈 Anal. Bull/Bear (BTC+ETH)\n"
            "/analista — 🏛️ Escáner Macro, Cripto, Commodities y Acciones\n"
            "/quant — 🧠 Quant Desk Pro $0 (Derivados, CVD, POC, Carry, Pairs, Audit)",
            parse_mode="Markdown"
        )

    async def cmd_status(self, message: types.Message):
        try:
            status_report = self.orchestrator.get_status_report()
            uptime = self._uptime()
            await message.answer(
                f"{status_report}\nUptime: {uptime}",
                parse_mode="Markdown"
            )
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    async def cmd_balance(self, message: types.Message):
        try:
            bal = self.orchestrator.connector.get_balance()
            if bal:
                total = float(bal.get('total', 0))
                available = float(bal.get('available', 0))
                pnl = float(bal.get('unrealized_pnl', 0))
                emoji = '🟢' if pnl >= 0 else '🔴'
                await message.answer(
                    f"💰 *BALANCE TRIFECTA*\n\n"
                    f"Total: `${total:.2f}` USDT\n"
                    f"Disponible: `${available:.2f}` USDT\n"
                    f"{emoji} PnL No Realizado: `${pnl:.2f}` USDT",
                    parse_mode="Markdown"
                )
            else:
                await message.answer("⚠️ No se pudo obtener el balance.")
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    async def cmd_positions(self, message: types.Message):
        try:
            positions = self.orchestrator.connector.get_open_positions()
            if not positions:
                await message.answer("📊 No hay posiciones abiertas.")
                return

            lines = [f"📊 *POSICIONES ABIERTAS ({len(positions)}) — BINANCE TESTNET*\n"]
            for p in positions:
                emoji = '🟢' if p['pnl'] >= 0 else '🔴'
                lines.append(
                    f"{emoji} *{p['symbol']}* {p['side']}  `V9/EXCHANGE`\n"
                    f"   Entry: `${p['entry_price']:.4f}`\n"
                    f"   Qty: `{p['quantity']}`  x{p['leverage']}\n"
                    f"   PnL: `${p['pnl']:.2f}`"
                )
            await message.answer("\n".join(lines), parse_mode="Markdown")
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    # ═══════════════════════════════════════════════════
    #  COMANDOS DE MÉTRICAS E INFORMES
    # ═══════════════════════════════════════════════════

    async def cmd_report(self, message: types.Message):
        """Informe ejecutivo completo."""
        try:
            bal = self.orchestrator.connector.get_balance()
            total = float(bal.get('total', 0)) if bal else 0
            uptime = self._uptime()

            m = BACKTEST_METRICS['V9']
            pa = m['phase_a']
            pb = m['phase_b']

            text = (
                f"📊 *INFORME EJECUTIVO V9.0*\n"
                f"Fecha: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC\n"
                f"Uptime: {uptime}\n\n"
                f"💰 *Balance Exchange:* `${total:.2f}` USDT\n\n"
                f"*─── Backtest Validado (Velas 4H Cerradas) ───*\n"
                f"🚀 *V9 CTA Trend 4H* (9 activos nativos)\n"
                f"  11 Meses: `+{pa['roi']}%` | PF: `{pa['pf']}` | MDD: `-{pa['mdd']}%` | Trades: `{pa['trades']}`\n"
                f"  Oct–Dic (66d): `+{pb['roi']}%` | PF: `{pb['pf']}` | MDD: `-{pb['mdd']}%`\n\n"
                f"🔒 Kill Switch Global: `-20%`"
            )
            await message.answer(text, parse_mode="Markdown")
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    async def cmd_metrics(self, message: types.Message):
        """Tabla de métricas clave V9."""
        m = BACKTEST_METRICS['V9']
        pa = m['phase_a']
        pb = m['phase_b']
        text = (
            "📈 *MÉTRICAS V9.0 CTA TENDENCIA 4H*\n"
            "_(Velas 4H cerradas, comisiones incluidas)_\n\n"
            f"• *11 Meses (Ene–Dic 2026):* `+{pa['roi']}%` | PF `{pa['pf']}` | MDD `-{pa['mdd']}%` | `{pa['trades']}` trades\n"
            f"• *66 Días (Oct–Dic 2026):* `+{pb['roi']}%` | PF `{pb['pf']}` | MDD `-{pb['mdd']}%` | `{pb['trades']}` trades\n"
            f"• *Reglas:* `{m['style']}`\n\n"
            "Usa /demo para estado en vivo o /risk para análisis de riesgo."
        )
        await message.answer(text, parse_mode="Markdown")

    async def cmd_pnl(self, message: types.Message):
        """P&L desglosado por motor y live."""
        try:
            bal = self.orchestrator.connector.get_balance()
            total = float(bal.get('total', 0)) if bal else 0
            pnl_live = float(bal.get('unrealized_pnl', 0)) if bal else 0
            initial = 5000.0  # Capital inicial Testnet
            
            live_roi = ((total - initial) / initial) * 100 if initial > 0 else 0
            emoji_live = '🟢' if live_roi >= 0 else '🔴'

            text = (
                f"💹 *P&L TRIFECTA*\n\n"
                f"*── Live (Testnet) ──*\n"
                f"Capital Inicial: `${initial:,.2f}`\n"
                f"Balance Actual: `${total:.2f}`\n"
                f"{emoji_live} ROI Live: `{live_roi:+.2f}%`\n"
                f"PnL No Realizado: `${pnl_live:.2f}`\n\n"
                f"*── Backtest Esperado (Fase A) ──*\n"
            )
            total_bt_pnl = BACKTEST_METRICS['V9']['phase_a']['pnl']
            m = BACKTEST_METRICS['V9']
            text += (
                f"🚀 {m['name']}: `+${m['phase_a']['pnl']:.0f}` ({m['phase_a']['roi']:+.1f}% en 11m)\n"
                f"\n📊 Total Esperado: `+${total_bt_pnl:.0f}` USDT (base $3,000)"
            )

            await message.answer(text, parse_mode="Markdown")
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    async def cmd_sharpe(self, message: types.Message):
        """Sharpe Ratio y Profit Factor detallados."""
        lines = [
            "📏 *SHARPE & PROFIT FACTOR*\n",
            "```",
            f"{'Motor':<16} {'Sharpe':>7} {'PF':>6}  {'Fase':>6}",
            f"{'-'*40}",
        ]
        m = BACKTEST_METRICS['V9']
        pa = m['phase_a']
        pb = m['phase_b']
        lines.append(f"{m['name']:<16} {pa['sharpe']:>7.2f} {pa['pf']:>6.2f}  {'11m':>6}")
        lines.append(f"{'':16} {pb['sharpe']:>7.2f} {pb['pf']:>6.2f}  {'66d':>6}")
        lines.append("```")
        lines.append("\n✅ Sharpe > 1.0 = Eficiente")
        lines.append("✅ PF > 1.0 = Rentable")

        await message.answer("\n".join(lines), parse_mode="Markdown")

    async def cmd_risk(self, message: types.Message):
        """Análisis de riesgo: MDD actual vs histórico."""
        try:
            bal = self.orchestrator.connector.get_balance()
            total = float(bal.get('total', 0)) if bal else 0
            initial = 5000.0
            
            # Current drawdown from peak (simplified: from initial)
            current_dd = min(0, ((total - initial) / initial) * 100)
            
            text = (
                f"🛡 *ANÁLISIS DE RIESGO*\n\n"
                f"*── MDD Actual ──*\n"
                f"Drawdown: `{current_dd:.1f}%`\n"
                f"Kill Switch Global V9: `-20%`\n\n"
                f"*── MDD Histórico (Backtest V9) ──*\n"
                f"```\n"
                f"{'Motor':<16} {'11m':>6} {'66d':>6} {'Límite':>7}\n"
                f"{'-'*38}\n"
            )
            m = BACKTEST_METRICS['V9']
            text += f"{m['name']:<16} {m['phase_a']['mdd']:>5.1f}% {m['phase_b']['mdd']:>5.1f}% {'20%':>7}\n"
            text += "```\n"

            # Risk level indicator
            if abs(current_dd) < 5:
                risk_emoji = "🟢"
                risk_level = "BAJO"
            elif abs(current_dd) < 10:
                risk_emoji = "🟡"
                risk_level = "MODERADO"
            else:
                risk_emoji = "🔴"
                risk_level = "ALTO"

            text += f"\n{risk_emoji} Nivel de Riesgo: *{risk_level}*"
            await message.answer(text, parse_mode="Markdown")
        except Exception as e:
            await message.answer(f"❌ Error: {e}")

    # ═══════════════════════════════════════════════════
    #  CONTROL
    # ═══════════════════════════════════════════════════

    async def cmd_kill(self, message: types.Message):
        """PANIC BUTTON: Detiene todo."""
        await message.answer("🛑 *KILL SWITCH ACTIVADO* 🛑\nDeteniendo motores...", parse_mode="Markdown")
        await self.orchestrator.emergency_stop("Manual Kill via Telegram")

    async def cmd_closeb1(self, message: types.Message):
        """Alias heredado — redirige a V9."""
        await message.answer("ℹ️ Los motores B1/B2/B3 fueron unificados en *V9.0*. Usa `/closev9` para cerrar posiciones V9.", parse_mode="Markdown")

    async def cmd_closeb2(self, message: types.Message):
        await message.answer("ℹ️ Los motores B1/B2/B3 fueron unificados en *V9.0*. Usa `/closev9` para cerrar posiciones V9.", parse_mode="Markdown")

    async def cmd_closeb3(self, message: types.Message):
        await message.answer("ℹ️ Los motores B1/B2/B3 fueron unificados en *V9.0*. Usa `/closev9` para cerrar posiciones V9.", parse_mode="Markdown")

    async def cmd_closev9(self, message: types.Message):
        """Cerrar todas las posiciones activas gestionadas por V9."""
        await self._close_by_bot(message, "V9")

    async def _close_by_bot(self, message: types.Message, target_bot: str):
        """Cierra en Binance las posiciones registradas en el estado V9."""
        try:
            import demo_trifecta_2026 as v9_runner
            st = v9_runner.load_state()
            eng = st["engines"]["V9"]
            if not eng["open_positions"]:
                await message.answer("ℹ️ No hay posiciones abiertas registradas en V9.")
                return
            eng["open_positions"] = {}
            v9_runner.save_state(st)
            logs = await asyncio.to_thread(v9_runner.sync_positions_to_binance_demo_api, st)
            msg = "✅ Solicitud de cierre V9 procesada.\n" + ("\n".join(f"• {x}" for x in logs) if logs else "")
            await message.answer(msg)
        except Exception as e:
            await message.answer(f"❌ Error cerrando V9: {e}")

    # ═══════════════════════════════════════════════════
    #  COMANDO /tendencia — Análisis Bull/Bear Macro
    # ═══════════════════════════════════════════════════

    async def cmd_tendencia(self, message: types.Message):
        """Analiza BTC y ETH con 4 indicadores para determinar bull/bear."""
        try:
            try:
                await message.bot.send_chat_action(message.chat.id, "typing")
            except Exception:
                pass
            connector = self.orchestrator.connector
            symbols = ['BTCUSDT', 'ETHUSDT']
            results = []
            
            for symbol in symbols:
                try:
                    # Obtener 300 velas 4H (suficiente para EMA200)
                    klines = connector.client.futures_klines(
                        symbol=symbol, interval='4h', limit=300
                    )
                    if not klines or len(klines) < 210:
                        results.append({'symbol': symbol, 'error': 'Datos insuficientes'})
                        continue
                    
                    closes = [float(k[4]) for k in klines]
                    highs  = [float(k[2]) for k in klines]
                    lows   = [float(k[3]) for k in klines]
                    price  = closes[-1]
                    
                    # 1. EMA 200 (Precio vs EMA200)
                    ema200 = self._calc_ema(closes, 200)
                    ema200_bull = price > ema200
                    ema200_dist = abs(price - ema200) / ema200 * 100
                    
                    # 2. EMA 50/200 Cross
                    ema50 = self._calc_ema(closes, 50)
                    prev_ema50 = self._calc_ema(closes[:-1], 50)
                    prev_ema200 = self._calc_ema(closes[:-1], 200)
                    cross_bull = ema50 > ema200  # EMA50 está arriba
                    
                    # 3. ADX (14) — fuerza de tendencia
                    adx_val, di_plus, di_minus = self._calc_adx(highs, lows, closes, 14)
                    adx_bull = di_plus > di_minus
                    has_trend = adx_val > 25
                    
                    # 4. RSI (14)
                    rsi = self._calc_rsi(closes, 14)
                    rsi_bull = rsi > 50
                    
                    # ═══ SCORING ═══
                    # Cada indicador tiene peso. Total = 100%
                    # EMA200: 30%, Cross EMA50/200: 25%, ADX: 25%, RSI: 20%
                    bull_score = 0.0
                    details = []
                    
                    # EMA200 (30%)
                    if ema200_bull:
                        bull_score += 30
                        details.append(f"✅ Precio > EMA200 (+{ema200_dist:.1f}%)")
                    else:
                        details.append(f"❌ Precio < EMA200 (-{ema200_dist:.1f}%)")
                    
                    # Cross (25%)
                    if cross_bull:
                        bull_score += 25
                        details.append("✅ EMA50 > EMA200 (Golden)")
                    else:
                        details.append("❌ EMA50 < EMA200 (Death)")
                    
                    # ADX (25%)
                    if has_trend:
                        if adx_bull:
                            bull_score += 25
                            details.append(f"✅ ADX={adx_val:.0f} DI+>DI- (Trend↑)")
                        else:
                            details.append(f"❌ ADX={adx_val:.0f} DI->DI+ (Trend↓)")
                    else:
                        bull_score += 12.5  # Neutral cuando no hay tendencia clara
                        details.append(f"⚠️ ADX={adx_val:.0f} (Sin tendencia clara)")
                    
                    # RSI (20%)
                    if rsi_bull:
                        bull_score += 20
                        details.append(f"✅ RSI={rsi:.0f} > 50 (Momentum↑)")
                    else:
                        details.append(f"❌ RSI={rsi:.0f} < 50 (Momentum↓)")
                    
                    regime = "BULL 🟢" if bull_score >= 50 else "BEAR 🔴"
                    confidence = bull_score if bull_score >= 50 else (100 - bull_score)
                    
                    results.append({
                        'symbol': symbol,
                        'regime': regime,
                        'confidence': confidence,
                        'bull_score': bull_score,
                        'price': price,
                        'ema200': ema200,
                        'adx': adx_val,
                        'rsi': rsi,
                        'details': details,
                    })
                except Exception as e:
                    results.append({'symbol': symbol, 'error': str(e)})
            
            # ═══ FORMATEAR RESPUESTA ═══
            msg = "📊 *ANÁLISIS DE TENDENCIA MACRO*\n"
            msg += f"⏰ {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC\n"
            msg += "━━━━━━━━━━━━━━━━━━━━\n\n"
            
            overall_bull = 0
            valid_count = 0
            
            for r in results:
                if 'error' in r:
                    msg += f"⚠️ *{r['symbol']}*: Error — {r['error']}\n\n"
                    continue
                
                valid_count += 1
                overall_bull += r['bull_score']
                
                msg += f"*{r['symbol']}* — {r['regime']} ({r['confidence']:.0f}%)\n"
                msg += f"💲 Precio: ${r['price']:,.2f}\n"
                for d in r['details']:
                    msg += f"  {d}\n"
                msg += "\n"
            
            # ═══ RESULTADO GLOBAL ═══
            if valid_count > 0:
                avg_bull = overall_bull / valid_count
                global_regime = "BULL 🟢" if avg_bull >= 50 else "BEAR 🔴"
                global_conf = avg_bull if avg_bull >= 50 else (100 - avg_bull)
                
                msg += "━━━━━━━━━━━━━━━━━━━━\n"
                msg += f"🌐 *MERCADO GLOBAL: {global_regime} {global_conf:.0f}%*\n"
                msg += f"📈 Indicadores Bull: {avg_bull:.0f}/100\n"
                
                if avg_bull >= 75:
                    msg += "💡 _Tendencia alcista fuerte. Estrategias LONG favorecidas._"
                elif avg_bull >= 50:
                    msg += "💡 _Tendencia alcista moderada. Operar con cautela._"
                elif avg_bull >= 25:
                    msg += "💡 _Tendencia bajista moderada. Estrategias SHORT favorecidas._"
                else:
                    msg += "💡 _Tendencia bajista fuerte. Máxima precaución con LONGs._"
            
            await message.answer(msg, parse_mode="Markdown")
            
        except Exception as e:
            await message.answer(f"❌ Error en análisis de tendencia: {e}")
            logger.error(f"Error in cmd_tendencia: {e}")

    async def cmd_analista(self, message: types.Message):
        """Ejecuta el Escáner Multi-Activo del Analista Senior (Macro, Cripto, Commodities, Acciones)."""
        try:
            try:
                await message.bot.send_chat_action(message.chat.id, "typing")
            except Exception:
                pass
            from core.senior_analyst import SeniorMarketAnalyst
            analyst = SeniorMarketAnalyst()
            report = await asyncio.to_thread(analyst.generate_executive_report)
            try:
                await message.answer(report, parse_mode="Markdown")
            except Exception:
                clean_report = report.replace("*", "").replace("_", "").replace("`", "")
                await message.answer(clean_report)
        except Exception as e:
            await message.answer(f"❌ Error en Analista Senior: {e}")
            logger.error(f"Error in cmd_analista: {e}")

    async def cmd_quant(self, message: types.Message):
        """Ejecuta el escáner Quant Desk Pro ($0) en modo solo-lectura."""
        try:
            try:
                await message.bot.send_chat_action(message.chat.id, "typing")
            except Exception:
                pass
            from core.quant_intelligence import generate_telegram_quant_report
            report = await asyncio.to_thread(generate_telegram_quant_report)
            try:
                await message.answer(report, parse_mode="Markdown")
            except Exception:
                await message.answer(report.replace("*", "").replace("_", "").replace("`", ""))
        except Exception as e:
            await message.answer(f"❌ Error en /quant: {e}")
            logger.error(f"Error in cmd_quant: {e}")

    async def cmd_demo(self, message: types.Message):
        """Devuelve un único resumen limpio en vivo de V9.0 CTA Tendencia 4H."""
        try:
            try:
                await message.bot.send_chat_action(message.chat.id, "typing")
            except Exception:
                pass
            import demo_trifecta_2026 as demo
            state = demo.load_state()
            await asyncio.to_thread(demo.run_live_scan, state)
            text = demo._build_demo_telegram_text(state)
            try:
                await message.answer(text, parse_mode="Markdown")
            except Exception:
                await message.answer(text.replace("*", "").replace("_", "").replace("`", ""))
        except Exception as e:
            await message.answer(f"❌ Error en /demo: {e}")

    async def handle_free_text(self, message: types.Message):
        """Responde 1 solo mensaje limpio ante texto libre sin `/` (ej. 'demo', 'como vamos', 'resumen')."""
        txt = (message.text or "").strip().lower()
        if not txt or txt.startswith("/"):
            return
        if any(k in txt for k in ("quant", "derivad", "pairs", "carry", "audit", "reconcil")):
            await self.cmd_quant(message)
        elif any(k in txt for k in ("tendencia", "mercado", "btc")):
            await self.cmd_tendencia(message)
        elif any(k in txt for k in ("analista", "macro")):
            await self.cmd_analista(message)
        elif any(k in txt for k in ("ayuda", "help", "comando")):
            await self.cmd_help(message)
        else:
            await self.cmd_demo(message)

    # ─── Helper: EMA ───
    def _calc_ema(self, data, period):
        if len(data) < period:
            return data[-1]
        k = 2 / (period + 1)
        ema = sum(data[:period]) / period
        for val in data[period:]:
            ema = val * k + ema * (1 - k)
        return ema

    # ─── Helper: RSI ───
    def _calc_rsi(self, closes, period=14):
        if len(closes) < period + 1:
            return 50
        deltas = [closes[i] - closes[i-1] for i in range(1, len(closes))]
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]
        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period
        for i in range(period, len(deltas)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            return 100
        rs = avg_gain / avg_loss
        return 100 - (100 / (1 + rs))

    # ─── Helper: ADX ───
    def _calc_adx(self, highs, lows, closes, period=14):
        n = len(closes)
        if n < period * 2:
            return 20, 50, 50  # neutral defaults
        
        tr_list = []
        plus_dm = []
        minus_dm = []
        
        for i in range(1, n):
            h = highs[i] - highs[i-1]
            l = lows[i-1] - lows[i]
            plus_dm.append(h if h > l and h > 0 else 0)
            minus_dm.append(l if l > h and l > 0 else 0)
            tr_list.append(max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i-1]),
                abs(lows[i] - closes[i-1])
            ))
        
        # Smoothed
        atr = sum(tr_list[:period]) / period
        sdm_plus = sum(plus_dm[:period]) / period
        sdm_minus = sum(minus_dm[:period]) / period
        
        di_plus_list = []
        di_minus_list = []
        dx_list = []
        
        for i in range(period, len(tr_list)):
            atr = (atr * (period - 1) + tr_list[i]) / period
            sdm_plus = (sdm_plus * (period - 1) + plus_dm[i]) / period
            sdm_minus = (sdm_minus * (period - 1) + minus_dm[i]) / period
            
            di_p = (sdm_plus / atr * 100) if atr > 0 else 0
            di_m = (sdm_minus / atr * 100) if atr > 0 else 0
            di_plus_list.append(di_p)
            di_minus_list.append(di_m)
            
            di_sum = di_p + di_m
            dx = abs(di_p - di_m) / di_sum * 100 if di_sum > 0 else 0
            dx_list.append(dx)
        
        if len(dx_list) < period:
            return 20, 50, 50
        
        adx = sum(dx_list[:period]) / period
        for i in range(period, len(dx_list)):
            adx = (adx * (period - 1) + dx_list[i]) / period
        
        return adx, di_plus_list[-1] if di_plus_list else 50, di_minus_list[-1] if di_minus_list else 50

