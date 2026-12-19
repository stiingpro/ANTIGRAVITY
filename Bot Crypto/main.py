"""
ANTIGRAVITY V9.0 — ORQUESTADOR ÚNICO (CTA TENDENCIA 4H)
======================================================
CORRECCIÓN CRÍTICA:
- Se eliminó definitivamente la ejecución paralela por WebSocket (DataFeed -> B1/B2/B3 viejos),
  que causaba la "guerra civil" en Binance Demo Testnet (cierres fantasma y doble comisión).
- Existe UN SOLO cerebro y UN SOLO ejecutor de órdenes: `_v9_scan_loop()` -> `demo_trifecta_2026.py`
  evaluando exclusivamente velas 4H CERRADAS (`klines[:-1]`) sobre los 9 activos nativos.
"""

import asyncio
import logging
import os
import signal
from dotenv import load_dotenv

from core.telegram_bot import TelegramInterface
from core.webhook_server import WebhookServer
from exchange_connector import ExchangeConnector

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('MAIN')


class TrifectaOrchestrator:
    def __init__(self):
        load_dotenv('.env.testnet')

        self.running = False

        ak = os.getenv('BINANCE_API_KEY') or os.getenv('B2_TESTNET_API_KEY') or os.getenv('B1_TESTNET_API_KEY')
        ask = os.getenv('BINANCE_API_SECRET') or os.getenv('B2_TESTNET_API_SECRET') or os.getenv('B1_TESTNET_API_SECRET')
        is_testnet = os.getenv('BINANCE_TESTNET', 'true').lower() == 'true'

        self.connector = ExchangeConnector(
            motor='TRIFECTA',
            api_key=ak,
            api_secret=ask,
            testnet=is_testnet
        )
        self.telegram = TelegramInterface(self)
        self.webhook = WebhookServer(self)

        # Compatibilidad con referencias heredadas (motores antiguos DESACTIVADOS en V9)
        self.data_feed = None
        self.b1 = None
        self.b2 = None
        self.b3 = None

        # Kill switch global conservador sobre capital inicial real detectado al arrancar
        self.initial_capital = 3000.0
        self.current_equity = 3000.0
        self.kill_switch_threshold = 0.80  # -20% global de emergencia

    async def start(self):
        env_label = 'TESTNET' if self.connector.config['is_testnet'] else 'PRODUCTION'
        logger.info(f"🚀 INICIANDO ANTIGRAVITY V9.0 CTA TENDENCIA 4H (RAILWAY/{env_label})")
        logger.info("🛡️ Modo Motor Único activo — DataFeed paralelo B1/B2/B3 DESACTIVADO.")

        if not self.connector.connect():
            logger.critical("❌ FAILED TO CONNECT TO EXCHANGE. STOPPING.")
            return

        # Establecer referencia real del balance de exchange para el kill switch global
        try:
            bal = await asyncio.to_thread(self.connector.get_balance)
            if bal:
                live_eq = float(bal.get('total', 0)) + float(bal.get('unrealized_pnl', 0))
                if live_eq > 0:
                    self.initial_capital = live_eq
                    self.current_equity = live_eq
                    logger.info(f"💰 Balance base de exchange para Kill Switch (-20%): ${live_eq:,.2f}")
        except Exception as e:
            logger.warning(f"⚠️ No se pudo leer balance inicial: {e}")

        await self.telegram.start()

        port = int(os.getenv('PORT', 8080))
        await self.webhook.start(port=port)

        self.running = True
        asyncio.create_task(self._v9_scan_loop())
        await self._monitor_loop()

    async def _v9_scan_loop(self):
        """ÚNICO cerebro y ejecutor 24/7: escaneo V9 cada 5 minutos (velas 4H cerradas)."""
        import demo_trifecta_2026 as v9_runner
        while self.running:
            try:
                state = v9_runner.load_state()
                await asyncio.to_thread(v9_runner.run_live_scan, state)
            except Exception as e:
                logger.warning(f"⚠️ V9 scan loop warning: {e}")
            await asyncio.sleep(300)

    async def _monitor_loop(self):
        """Monitor de salud y Kill Switch global cada 60 segundos."""
        while self.running:
            try:
                try:
                    bal = await asyncio.to_thread(self.connector.get_balance)
                except Exception as bal_err:
                    logger.warning(f"⚠️ Balance check failed (will retry): {bal_err}")
                    bal = None

                if bal:
                    self.current_equity = float(bal.get('total', 0)) + float(bal.get('unrealized_pnl', 0))
                    if self.current_equity > 0 and self.current_equity < (self.initial_capital * self.kill_switch_threshold):
                        logger.critical(
                            f"🛑 Kill Switch Global: Equity ${self.current_equity:.2f} < "
                            f"${self.initial_capital * self.kill_switch_threshold:.2f} (-20%)"
                        )
                        await self.emergency_stop("Global Kill Switch Triggered (-20%)")
                        break

                await asyncio.sleep(60)
            except Exception as e:
                logger.error(f"Error in monitor loop: {e}")
                await asyncio.sleep(10)

    async def emergency_stop(self, reason="Unknown"):
        logger.critical(f"🛑 EMERGENCY STOP: {reason}")
        self.running = False
        try:
            await self.telegram.send_alert(f"🛑 *BOT V9 DETENIDO*: {reason}")
        except Exception:
            pass

    def get_status_report(self):
        try:
            import demo_trifecta_2026 as v9_runner
            st = v9_runner.load_state()
            eng = st["engines"]["V9"]
            unr = sum(p.get("unrealized_pnl", 0.0) for p in eng["open_positions"].values())
            eq = eng["cash_balance"] + unr
            base = eng["initial_capital"]
            roi = ((eq - base) / base * 100.0) if base > 0 else 0.0
            v9_start = eng.get("v9_start_equity", eq)
            v9_roi = ((eq - v9_start) / v9_start * 100.0) if v9_start > 0 else 0.0
            return (
                f"*V9.0 CTA TENDENCIA 4H*\n"
                f"Estado: `{'running' if self.running else 'stopped'}`\n"
                f"Régimen BTC: `{st.get('global_regime', 'NORMAL')}`\n"
                f"Equity Demo: `${eq:,.2f}` / `${base:,.2f}` (`{roi:+.2f}%`)\n"
                f"Etapa V9: `{v9_roi:+.2f}%` (desde `${v9_start:,.2f}`)\n"
                f"Posiciones: `{len(eng['open_positions'])}/4` | W/L: `{eng['wins']}/{eng['losses']}`"
            )
        except Exception as e:
            return f"*V9.0 CTA TENDENCIA 4H*\nEstado: `running`\nEquity Exchange: `${self.current_equity:,.2f}` ({e})"


if __name__ == "__main__":
    orchestrator = TrifectaOrchestrator()
    loop = asyncio.get_event_loop()

    def handle_signal():
        asyncio.create_task(orchestrator.emergency_stop("Manual Shutdown"))

    try:
        loop.add_signal_handler(signal.SIGINT, handle_signal)
        loop.add_signal_handler(signal.SIGTERM, handle_signal)
    except NotImplementedError:
        logger.warning("⚠️ Signal handlers not supported on this platform - Use Ctrl+C to stop.")

    loop.run_until_complete(orchestrator.start())
