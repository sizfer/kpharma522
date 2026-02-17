import yfinance as yf
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import os
import time
import schedule
import asyncio
import logging
import json
from telegram import Bot
from telegram.error import TelegramError
from dotenv import load_dotenv
import warnings
warnings.filterwarnings('ignore')

# Cargar variables de entorno
load_dotenv()

# Configuración de Telegram
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN', "8504003845:AAHFejAHSJXGM1B_ViJb1e0SFmXjcxYQwCo")
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', "6973082479")
TICKERS_FILE = os.getenv('TICKERS_FILE', 'tickers.txt')

# Configuración de logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('trading_bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==================== CONFIGURACIÓN DE LA ESTRATEGIA ====================

class Estrategia52:
    """
    Estrategia de inversión basada en probabilidad > 52%
    Cada ticker se analiza individualmente
    """
    
    def __init__(self, ticker):
        self.ticker = ticker
        self.capital_asignado = 0  # Capital específico para este ticker
        self.acciones = 0
        self.precio_compra = 0
        self.fecha_compra = None
        self.ultima_prob = 0
        self.ultimo_precio = 0
        self.historial_ticker = []  # Historial solo de este ticker
        self.invertido_total = 0
        self.ganancias_perdidas = 0
        
    def calcular_probabilidad_diaria(self, años_historicos=5):
        """
        Calcula la probabilidad de subida para este ticker específico
        """
        try:
            fecha_fin = datetime.now()
            fecha_inicio = fecha_fin - timedelta(days=365*años_historicos)
            
            datos = yf.download(self.ticker, start=fecha_inicio, end=fecha_fin, progress=False)
            
            if datos.empty:
                logger.warning(f"❌ {self.ticker}: No hay datos")
                return None, None
            
            # Calcular retornos diarios
            datos['Retorno'] = datos['Close'].pct_change()
            retornos = datos['Retorno'].dropna()
            
            # Probabilidad histórica total
            dias_subida = len(retornos[retornos > 0])
            total_dias = len(retornos)
            prob_historica = (dias_subida / total_dias) * 100 if total_dias > 0 else 0
            
            # Probabilidad reciente (últimos 30 días para tendencia)
            retornos_recientes = retornos.tail(30)
            prob_reciente = (len(retornos_recientes[retornos_recientes > 0]) / 30) * 100
            
            # Probabilidad ponderada (70% histórica, 30% reciente)
            prob_final = prob_historica * 0.7 + prob_reciente * 0.3
            
            # Precio actual
            precio_actual = float(datos['Close'].iloc[-1])
            
            # Estadísticas adicionales para análisis
            media_retorno = retornos.mean() * 100
            volatilidad = retornos.std() * 100
            
            logger.info(f"📊 {self.ticker} - Prob: {prob_final:.1f}% (Hist: {prob_historica:.1f}%, Reciente: {prob_reciente:.1f}%) | Precio: ${precio_actual:.2f}")
            
            self.ultima_prob = prob_final
            self.ultimo_precio = precio_actual
            
            return prob_final, precio_actual
            
        except Exception as e:
            logger.error(f"Error calculando probabilidad para {self.ticker}: {e}")
            return None, None
    
    def decidir_accion(self, prob_subida, precio_actual, capital_disponible_global):
        """
        Decide qué hacer con este ticker individual
        Retorna: ('COMPRAR'/'VENDER'/'MANTENER', cantidad, razón)
        """
        if prob_subida is None or precio_actual is None:
            return 'MANTENER', 0, "Datos no disponibles"
        
        # CASO 1: Ya tenemos posición en este ticker
        if self.acciones > 0:
            # Calcular rendimiento actual
            rendimiento = (precio_actual - self.precio_compra) / self.precio_compra * 100
            
            # VENDER por take-profit (10%)
            if rendimiento >= 10:
                return 'VENDER', self.acciones, f"Take-profit +{rendimiento:.1f}%"
            
            # VENDER por stop-loss (-5%)
            if rendimiento <= -5:
                return 'VENDER', self.acciones, f"Stop-loss {rendimiento:.1f}%"
            
            # Promediar a la baja si probabilidad es muy alta y estamos perdiendo
            if prob_subida > 60 and rendimiento < -3:
                cantidad_extra = int((capital_disponible_global * 0.05) / precio_actual)
                if cantidad_extra > 0:
                    return 'COMPRAR', cantidad_extra, f"Promediar (prob: {prob_subida:.1f}%, perdida: {rendimiento:.1f}%)"
            
            return 'MANTENER', 0, f"En posición ({rendimiento:+.1f}%)"
        
        # CASO 2: No tenemos posición - decidir si comprar
        else:
            if prob_subida > 52:
                # Calcular cantidad a comprar (5% del capital global)
                cantidad = int((capital_disponible_global * 0.05) / precio_actual)
                if cantidad > 0:
                    return 'COMPRAR', cantidad, f"Probabilidad {prob_subida:.1f}% > 52%"
            
            return 'MANTENER', 0, f"Probabilidad {prob_subida:.1f}% ≤ 52%"
    
    def ejecutar_compra(self, cantidad, precio, fecha):
        """Ejecuta una compra para este ticker"""
        self.acciones += cantidad
        # Precio de compra ponderado
        valor_total_anterior = self.precio_compra * (self.acciones - cantidad)
        valor_nueva_compra = precio * cantidad
        valor_total = valor_total_anterior + valor_nueva_compra
        
        self.precio_compra = valor_total / self.acciones if self.acciones > 0 else precio
        self.fecha_compra = fecha
        self.invertido_total += precio * cantidad
        
        self.historial_ticker.append({
            'fecha': fecha,
            'accion': 'COMPRA',
            'cantidad': cantidad,
            'precio': precio,
            'total': precio * cantidad,
            'probabilidad': self.ultima_prob
        })
        
        logger.info(f"✅ {self.ticker} - COMPRA {cantidad} acc @ ${precio:.2f} (Total invertido: ${self.invertido_total:.2f})")
    
    def ejecutar_venta(self, cantidad, precio, fecha, razon):
        """Ejecuta una venta para este ticker"""
        if cantidad > self.acciones:
            cantidad = self.acciones
        
        valor_venta = precio * cantidad
        ganancia = valor_venta - (self.precio_compra * cantidad)
        
        self.acciones -= cantidad
        self.ganancias_perdidas += ganancia
        
        self.historial_ticker.append({
            'fecha': fecha,
            'accion': 'VENTA',
            'cantidad': cantidad,
            'precio': precio,
            'total': valor_venta,
            'ganancia': ganancia,
            'razon': razon,
            'probabilidad': self.ultima_prob
        })
        
        logger.info(f"✅ {self.ticker} - VENTA {cantidad} acc @ ${precio:.2f} (Ganancia: ${ganancia:.2f}) - {razon}")
        
        return valor_venta
    
    def valor_posicion(self):
        """Valor actual de la posición en este ticker"""
        if self.acciones > 0 and self.ultimo_precio > 0:
            return self.acciones * self.ultimo_precio
        return 0
    
    def rendimiento_ticker(self):
        """Rendimiento porcentual de este ticker"""
        if self.acciones > 0 and self.precio_compra > 0:
            return ((self.ultimo_precio - self.precio_compra) / self.precio_compra) * 100
        return 0
    
    def resumen_ticker(self):
        """Resumen de la situación de este ticker"""
        if self.acciones > 0:
            valor = self.valor_posicion()
            rend = self.rendimiento_ticker()
            emoji = "🟢" if rend >= 0 else "🔴"
            return f"{emoji} *{self.ticker}:* {self.acciones} acc | Invertido: ${self.invertido_total:.2f} | Actual: ${valor:.2f} | {rend:+.1f}%"
        else:
            return f"⚪ *{self.ticker}:* Sin posición | Última prob: {self.ultima_prob:.1f}% | Precio: ${self.ultimo_precio:.2f}"


# ==================== SIMULADOR PRINCIPAL ====================

class SimuladorCartera52:
    def __init__(self):
        self.bot = Bot(token=TELEGRAM_TOKEN)
        self.tickers = self.cargar_tickers()
        self.estrategias = {}  # {ticker: Estrategia52}
        self.capital_inicial = 10000  # 10,000€ iniciales
        self.capital_disponible = self.capital_inicial
        self.fecha_inicio = datetime.now()
        
        # Inicializar una estrategia para cada ticker
        for ticker in self.tickers:
            self.estrategias[ticker] = Estrategia52(ticker)
        
        logger.info(f"🚀 Simulador inicializado con {len(self.tickers)} tickers")
        logger.info(f"💰 Capital inicial: ${self.capital_inicial:,.2f}")
    
    def cargar_tickers(self):
        """Carga los tickers desde el archivo"""
        try:
            with open(TICKERS_FILE, 'r', encoding='utf-8') as f:
                tickers = [line.strip() for line in f if line.strip() and not line.startswith('#')]
            logger.info(f"📋 Cargados {len(tickers)} tickers: {', '.join(tickers[:10])}...")
            return tickers
        except FileNotFoundError:
            # Tickeres por defecto (incluyendo ETFs de defensa y Vaneck)
            tickers_default = [
                # Acciones tecnológicas
                'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA', 'META', 'NVDA',
                # ETFs de defensa
                'ITA', 'PPA', 'XAR', 'DFNS',
                # ETFs de Vaneck
                'GDX', 'SMH', 'MOO', 'OIH', 'SLX', 'VNM',
                # ETFs generales
                'SPY', 'QQQ', 'VOO'
            ]
            with open(TICKERS_FILE, 'w', encoding='utf-8') as f:
                for ticker in tickers_default:
                    f.write(f"{ticker}\n")
            logger.info(f"✅ Creado archivo {TICKERS_FILE} con {len(tickers_default)} tickers")
            return tickers_default
    
    def ejecutar_ciclo_diario(self):
        """Ejecuta un ciclo diario de análisis para TODOS los tickers"""
        logger.info("\n" + "="*70)
        logger.info(f"📅 CICLO DIARIO - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("="*70)
        
        operaciones_hoy = []
        total_invertido_hoy = 0
        total_recuperado_hoy = 0
        
        # PRIMERO: Calcular probabilidades para todos los tickers
        logger.info("\n📊 CALCULANDO PROBABILIDADES...")
        for ticker, estrategia in self.estrategias.items():
            prob, precio = estrategia.calcular_probabilidad_diaria()
        
        # SEGUNDO: Ejecutar ventas (primero ventas, para liberar capital)
        logger.info("\n📉 EJECUTANDO VENTAS...")
        for ticker, estrategia in self.estrategias.items():
            if estrategia.acciones > 0:  # Solo si tiene posición
                prob = estrategia.ultima_prob
                precio = estrategia.ultimo_precio
                
                accion, cantidad, razon = estrategia.decidir_accion(prob, precio, self.capital_disponible)
                
                if accion == 'VENDER':
                    recuperado = estrategia.ejecutar_venta(cantidad, precio, datetime.now(), razon)
                    self.capital_disponible += recuperado
                    total_recuperado_hoy += recuperado
                    operaciones_hoy.append({
                        'ticker': ticker,
                        'tipo': 'VENTA',
                        'cantidad': cantidad,
                        'precio': precio,
                        'total': recuperado,
                        'razon': razon
                    })
        
        # TERCERO: Ejecutar compras
        logger.info("\n📈 EJECUTANDO COMPRAS...")
        for ticker, estrategia in self.estrategias.items():
            prob = estrategia.ultima_prob
            precio = estrategia.ultimo_precio
            
            accion, cantidad, razon = estrategia.decidir_accion(prob, precio, self.capital_disponible)
            
            if accion == 'COMPRAR' and cantidad > 0 and (cantidad * precio) <= self.capital_disponible:
                estrategia.ejecutar_compra(cantidad, precio, datetime.now())
                gasto = cantidad * precio
                self.capital_disponible -= gasto
                total_invertido_hoy += gasto
                operaciones_hoy.append({
                    'ticker': ticker,
                    'tipo': 'COMPRA',
                    'cantidad': cantidad,
                    'precio': precio,
                    'total': gasto,
                    'razon': razon
                })
        
        # CUARTO: Generar resumen
        resumen = self.generar_resumen_diario(operaciones_hoy, total_invertido_hoy, total_recuperado_hoy)
        
        # QUINTO: Enviar a Telegram
        asyncio.run(self.enviar_telegram(resumen))
        
        return resumen
    
    def generar_resumen_diario(self, operaciones, invertido_hoy, recuperado_hoy):
        """Genera un resumen detallado del día"""
        fecha = datetime.now().strftime('%d/%m/%Y')
        
        # Calcular valor total de la cartera
        valor_cartera = self.capital_disponible
        for estrategia in self.estrategias.values():
            valor_cartera += estrategia.valor_posicion()
        
        # Calcular P&L total
        pnl_total = valor_cartera - self.capital_inicial
        pnl_porcentaje = (pnl_total / self.capital_inicial) * 100
        
        # Clasificar tickers por estado
        posiciones_abiertas = [e for e in self.estrategias.values() if e.acciones > 0]
        posiciones_cerradas = [e for e in self.estrategias.values() if e.acciones == 0 and e.invertido_total > 0]
        
        # Top probabilidades
        top_probs = sorted(
            [(t, e.ultima_prob) for t, e in self.estrategias.items() if e.ultima_prob > 0],
            key=lambda x: x[1], reverse=True
        )[:10]
        
        # Construir mensaje
        mensaje = f"📊 *RESUMEN DIARIO - {fecha}*\n\n"
        
        # Estado global
        mensaje += f"💰 *Capital:* ${self.capital_disponible:,.2f} disponible | ${valor_cartera:,.2f} total\n"
        if pnl_total >= 0:
            mensaje += f"🟢 *P&L Total:* +${pnl_total:,.2f} (+{pnl_porcentaje:+.2f}%)\n\n"
        else:
            mensaje += f"🔴 *P&L Total:* -${abs(pnl_total):,.2f} ({pnl_porcentaje:+.2f}%)\n\n"
        
        # Operaciones de hoy
        if operaciones:
            mensaje += "🔄 *Operaciones Hoy:*\n"
            for op in operaciones:
                if op['tipo'] == 'COMPRA':
                    mensaje += f"   🟢 COMPRA {op['ticker']}: {op['cantidad']} @ ${op['precio']:.2f} (${op['total']:.2f})\n"
                else:
                    mensaje += f"   🔴 VENTA {op['ticker']}: {op['cantidad']} @ ${op['precio']:.2f} (${op['total']:.2f}) - {op['razon']}\n"
            mensaje += "\n"
        
        # Posiciones abiertas
        if posiciones_abiertas:
            mensaje += "📋 *Posiciones Abiertas:*\n"
            for e in sorted(posiciones_abiertas, key=lambda x: x.valor_posicion(), reverse=True)[:10]:
                mensaje += f"   {e.resumen_ticker()}\n"
            mensaje += "\n"
        
        # Top probabilidades
        if top_probs:
            mensaje += "📈 *Top Probabilidades (>52%):*\n"
            for ticker, prob in top_probs[:5]:
                if prob > 52:
                    mensaje += f"   • {ticker}: {prob:.1f}%\n"
        
        # Resumen por sector (opcional)
        mensaje += "\n📊 *Estadísticas:*\n"
        mensaje += f"   • Tickers analizados: {len(self.tickers)}\n"
        mensaje += f"   • Posiciones abiertas: {len(posiciones_abiertas)}\n"
        mensaje += f"   • Capital invertido: ${self.capital_inicial - self.capital_disponible:,.2f}\n"
        
        return mensaje
    
    async def enviar_telegram(self, mensaje):
        """Envía el resumen a Telegram"""
        try:
            await self.bot.send_message(
                chat_id=TELEGRAM_CHAT_ID,
                text=mensaje,
                parse_mode='Markdown'
            )
            logger.info("✅ Resumen enviado a Telegram")
        except Exception as e:
            logger.error(f"❌ Error enviando a Telegram: {e}")
    
    def generar_reporte_completo(self):
        """Genera un reporte completo con el histórico"""
        print("\n" + "="*80)
        print("📊 REPORTE COMPLETO DE LA CARTERA")
        print("="*80)
        
        valor_total = self.capital_disponible
        for e in self.estrategias.values():
            valor_total += e.valor_posicion()
        
        print(f"\n💰 Capital Inicial: ${self.capital_inicial:,.2f}")
        print(f"💰 Capital Disponible: ${self.capital_disponible:,.2f}")
        print(f"💰 Valor Cartera: ${valor_total:,.2f}")
        print(f"📈 P&L Total: ${valor_total - self.capital_inicial:,.2f}")
        
        print("\n📋 POSICIONES ABIERTAS:")
        for e in self.estrategias.values():
            if e.acciones > 0:
                print(f"   {e.resumen_ticker()}")
        
        print("\n📈 TOP PROBABILIDADES:")
        for ticker, e in sorted(self.estrategias.items(), key=lambda x: x[1].ultima_prob, reverse=True)[:10]:
            if e.ultima_prob > 0:
                print(f"   {ticker}: {e.ultima_prob:.1f}% - ${e.ultimo_precio:.2f}")
    
    def programar_ejecucion(self):
        """Programa la ejecución diaria"""
        # Ejecutar inmediatamente
        self.ejecutar_ciclo_diario()
        
        # Programar cada 24 horas
        schedule.every(6).hours.do(self.ejecutar_ciclo_diario)
        
        logger.info("⏰ Programación: Ejecución cada 6 horas")
        
        while True:
            schedule.run_pending()
            time.sleep(60)  # Verificar cada minuto


# ==================== FUNCIÓN PRINCIPAL ====================

def main():
    print("="*80)
    print("🚀 SIMULADOR DE INVERSIÓN - ESTRATEGIA DEL 52%")
    print("="*80)
    print("\n📋 Configuración:")
    print(f"   • Capital inicial: ${CAPITAL_INICIAL:,.2f}")
    print(f"   • Probabilidad mínima: 52%")
    print(f"   • Take-profit: 10%")
    print(f"   • Stop-loss: -5%")
    print(f"   • Inversión por operación: 5% del capital disponible")
    
    # Verificar token de Telegram
    if TELEGRAM_TOKEN == "TU_TOKEN_AQUI":
        print("\n⚠️  Token de Telegram no configurado. Los mensajes solo se mostrarán en consola.")
    
    # Crear simulador
    simulador = SimuladorCartera52()
    
    print(f"\n✅ Simulador iniciado con {len(simulador.tickers)} tickers")
    print("⏰ Esperando primera ejecución...\n")
    
    try:
        simulador.programar_ejecucion()
    except KeyboardInterrupt:
        print("\n\n👋 Simulador detenido por el usuario")
        simulador.generar_reporte_completo()
    except Exception as e:
        print(f"\n❌ Error: {e}")

if __name__ == "__main__":
    # Configuración global
    CAPITAL_INICIAL = 10000
    main()