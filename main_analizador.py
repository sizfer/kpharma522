import subprocess
import sys
import os
import time
import schedule
import logging
import glob
import asyncio
from datetime import datetime
from telegram import Bot
from telegram.error import TelegramError

# Configuración de logging
logging.basicConfig(
    level=logging.DEBUG,  # Cambiado a DEBUG para más información
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('analizador.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuración de Telegram
TELEGRAM_TOKEN = "8504003845:AAHFejAHSJXGM1B_ViJb1e0SFmXjcxYQwCo"
TELEGRAM_CHAT_ID = "6973082479"

# Rutas de los scripts
SCRIPT_MTCARLO = "mtcarlo.py"
SCRIPT_FINALEQUANT = "finalequant.py"
TICKERS_FILE = "tickers.txt"

class AnalizadorIntegrado:
    def __init__(self):
        self.bot = Bot(token=TELEGRAM_TOKEN)
        self.tickers = self.cargar_tickers()
        self.capturar_salidas = True
        
    def cargar_tickers(self):
        """Carga los tickers desde el archivo"""
        try:
            with open(TICKERS_FILE, 'r') as f:
                tickers = [line.strip() for line in f if line.strip()]
            logger.info(f"Cargados {len(tickers)} tickers")
            return tickers
        except FileNotFoundError:
            logger.error(f"No se encuentra el archivo {TICKERS_FILE}")
            tickers_default = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA']
            with open(TICKERS_FILE, 'w') as f:
                for ticker in tickers_default:
                    f.write(f"{ticker}\n")
            logger.info(f"Creado archivo {TICKERS_FILE}")
            return tickers_default
    
    async def enviar_mensaje_telegram(self, mensaje):
        """Envía un mensaje a Telegram"""
        try:
            await self.bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=mensaje)
            logger.info("Mensaje enviado a Telegram")
        except TelegramError as e:
            logger.error(f"Error enviando mensaje a Telegram: {e}")
    
    async def enviar_imagen_telegram(self, ruta_imagen, caption=""):
        """Envía una imagen a Telegram"""
        try:
            # Verificar que el archivo existe
            if not os.path.exists(ruta_imagen):
                logger.error(f"No se encuentra la imagen: {ruta_imagen}")
                # Listar archivos en el directorio actual
                archivos = os.listdir('.')
                logger.info(f"Archivos en directorio actual: {archivos[:10]}")
                return False
                
            # Verificar que no está vacío
            tamaño = os.path.getsize(ruta_imagen)
            if tamaño == 0:
                logger.error(f"La imagen está vacía: {ruta_imagen}")
                return False
                
            logger.info(f"Enviando imagen: {ruta_imagen} ({tamaño} bytes)")
                
            with open(ruta_imagen, 'rb') as foto:
                await self.bot.send_photo(
                    chat_id=TELEGRAM_CHAT_ID,
                    photo=foto,
                    caption=caption
                )
            logger.info(f"Imagen enviada a Telegram: {ruta_imagen}")
            return True
            
        except TelegramError as e:
            logger.error(f"Error de Telegram enviando imagen: {e}")
            return False
        except Exception as e:
            logger.error(f"Error enviando imagen: {e}")
            return False
    
    def ejecutar_mtcarlo(self, ticker):
        """Ejecuta el script mtcarlo.py para un ticker"""
        try:
            logger.info(f"Ejecutando Monte Carlo para {ticker}...")
            
            # Crear inputs para el script
            inputs = f"{ticker}\n5\n1\n1000\n5\n"
            
            # Configurar entorno para evitar errores de encoding
            env = os.environ.copy()
            env['PYTHONIOENCODING'] = 'utf-8'
            env['PYTHONUNBUFFERED'] = '1'
            
            # Ejecutar el script
            result = subprocess.run(
                [sys.executable, SCRIPT_MTCARLO],
                input=inputs,
                capture_output=True,
                text=True,
                timeout=300,
                cwd=os.getcwd(),
                env=env,
                encoding='utf-8'
            )
            
            # Mostrar salida del script para debug
            if result.stdout:
                logger.debug(f"Salida Monte Carlo:\n{result.stdout[:500]}")
            
            if result.returncode == 0:
                logger.info(f"Monte Carlo para {ticker} completado")
                
                # Buscar gráficos generados específicamente para este ticker
                patrones = [
                    f"mc_{ticker}_*.png",
                    f"*{ticker}*.png",
                    "mc_*.png",
                    "simulacion_*.png"
                ]
                
                graficos_generados = []
                for patron in patrones:
                    encontrados = glob.glob(patron)
                    if encontrados:
                        logger.info(f"Patron '{patron}': encontrados {len(encontrados)} archivos")
                        graficos_generados.extend(encontrados)
                
                # Mostrar todos los gráficos encontrados
                if graficos_generados:
                    logger.info(f"GRAFICOS ENCONTRADOS Monte Carlo: {len(graficos_generados)}")
                    for g in graficos_generados:
                        tamaño = os.path.getsize(g) if os.path.exists(g) else 0
                        logger.info(f"   - {g} ({tamaño} bytes)")
                else:
                    logger.warning(f"No se encontraron gráficos para Monte Carlo {ticker}")
                    # Listar todos los PNG en el directorio
                    todos_png = glob.glob("*.png")
                    if todos_png:
                        logger.info(f"Otros PNG en directorio: {todos_png}")
                
                return result.stdout, graficos_generados
            else:
                logger.error(f"Error en Monte Carlo para {ticker}: {result.stderr}")
                return None, []
                
        except subprocess.TimeoutExpired:
            logger.error(f"Timeout en Monte Carlo para {ticker}")
            return None, []
        except Exception as e:
            logger.error(f"Error ejecutando Monte Carlo para {ticker}: {e}")
            return None, []
    
    def ejecutar_finalequant(self, ticker):
        """Ejecuta el script finalequant.py para un ticker"""
        try:
            logger.info(f"Ejecutando analisis tecnico para {ticker}...")
            
            # Configurar entorno para evitar errores de encoding
            env = os.environ.copy()
            env['PYTHONIOENCODING'] = 'utf-8'
            env['PYTHONUNBUFFERED'] = '1'
            
            # Ejecutar el script
            result = subprocess.run(
                [sys.executable, SCRIPT_FINALEQUANT],
                input=f"{ticker}\n",
                capture_output=True,
                text=True,
                timeout=120,
                cwd=os.getcwd(),
                env=env,
                encoding='utf-8'
            )
            
            # Mostrar salida del script para debug
            if result.stdout:
                logger.debug(f"Salida Análisis Técnico:\n{result.stdout[:500]}")
            
            if result.returncode == 0:
                logger.info(f"Analisis tecnico para {ticker} completado")
                
                # Buscar gráficos generados específicamente para este ticker
                patrones = [
                    f"tecnico_{ticker}_*.png",
                    f"analisis_{ticker}_*.png",
                    f"*{ticker}*.png",
                    "tecnico_*.png",
                    "analisis_*.png"
                ]
                
                graficos_generados = []
                for patron in patrones:
                    encontrados = glob.glob(patron)
                    if encontrados:
                        logger.info(f"Patron '{patron}': encontrados {len(encontrados)} archivos")
                        graficos_generados.extend(encontrados)
                
                # Mostrar todos los gráficos encontrados
                if graficos_generados:
                    logger.info(f"GRAFICOS ENCONTRADOS Técnico: {len(graficos_generados)}")
                    for g in graficos_generados:
                        tamaño = os.path.getsize(g) if os.path.exists(g) else 0
                        logger.info(f"   - {g} ({tamaño} bytes)")
                else:
                    logger.warning(f"No se encontraron gráficos para análisis técnico {ticker}")
                
                return result.stdout, graficos_generados
            else:
                logger.error(f"Error en analisis tecnico para {ticker}: {result.stderr}")
                return None, []
                
        except subprocess.TimeoutExpired:
            logger.error(f"Timeout en analisis tecnico para {ticker}")
            return None, []
        except Exception as e:
            logger.error(f"Error ejecutando analisis tecnico para {ticker}: {e}")
            return None, []
    
    async def analizar_ticker(self, ticker):
        """Analiza un ticker con ambos scripts"""
        try:
            logger.info(f"Analizando {ticker}...")
            
            # Mensaje de inicio
            await self.enviar_mensaje_telegram(
                f"ANALIZANDO {ticker}\n"
                f"Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            
            # Ejecutar Monte Carlo
            output_mc, graficos_mc = self.ejecutar_mtcarlo(ticker)
            if output_mc:
                # Extraer resumen
                lineas = output_mc.split('\n')
                resumen = []
                for linea in lineas:
                    if any(p in linea for p in ['Precio actual', 'Precio medio', 'Probabilidad', 'COMPRA', 'VENTA', 'RECOMENDACION']):
                        resumen.append(linea)
                
                if resumen:
                    await self.enviar_mensaje_telegram(
                        f"Monte Carlo {ticker}\n" + "\n".join(resumen[:8])
                    )
            
            # Ejecutar análisis técnico
            output_tecnico, graficos_tecnico = self.ejecutar_finalequant(ticker)
            if output_tecnico:
                lineas = output_tecnico.split('\n')
                resumen = []
                for linea in lineas:
                    if any(p in linea for p in ['PUNTUACION', 'RECOMENDACION', 'MA20', 'MA50', 'RSI', 'MACD']):
                        linea_limpia = linea.replace('=', '').strip()
                        if linea_limpia:
                            resumen.append(linea_limpia)
                
                if resumen:
                    await self.enviar_mensaje_telegram(
                        f"Analisis Tecnico {ticker}\n" + "\n".join(resumen[-12:])
                    )
            
            # Enviar TODOS los gráficos encontrados
            todos_graficos = graficos_mc + graficos_tecnico
            logger.info(f"Total graficos a enviar para {ticker}: {len(todos_graficos)}")
            
            if todos_graficos:
                await self.enviar_mensaje_telegram(f"Enviando {len(todos_graficos)} graficos para {ticker}...")
                
                for i, grafico in enumerate(todos_graficos, 1):
                    # Verificar que el archivo existe antes de enviar
                    if not os.path.exists(grafico):
                        logger.error(f"El grafico {grafico} ya no existe")
                        continue
                    
                    tipo = "Monte Carlo" if "mc_" in grafico else "Tecnico"
                    logger.info(f"Enviando grafico {i}/{len(todos_graficos)}: {grafico}")
                    
                    exito = await self.enviar_imagen_telegram(
                        grafico,
                        caption=f"{ticker} - {tipo} ({i}/{len(todos_graficos)})"
                    )
                    
                    if exito:
                        logger.info(f"Grafico {i} enviado: {grafico}")
                        # Esperar entre envíos
                        await asyncio.sleep(3)
                    else:
                        logger.error(f"Error enviando grafico {i}: {grafico}")
            else:
                logger.warning(f"No hay graficos para enviar de {ticker}")
                await self.enviar_mensaje_telegram(f"No se generaron graficos para {ticker}")
            
            # Mensaje de finalización
            await self.enviar_mensaje_telegram(
                f"{ticker} completado\n"
                f"Graficos enviados: {len(todos_graficos)}"
            )
            
        except Exception as e:
            logger.error(f"Error analizando {ticker}: {e}")
            await self.enviar_mensaje_telegram(f"Error en {ticker}: {str(e)}")
    
    async def ejecutar_ciclo_completo(self):
        """Ejecuta el análisis para todos los tickers"""
        try:
            inicio = datetime.now()
            
            # Mensaje de inicio
            await self.enviar_mensaje_telegram(
                f"INICIANDO CICLO\n"
                f"Hora: {inicio.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"Tickers: {len(self.tickers)}"
            )
            
            # Analizar cada ticker
            for i, ticker in enumerate(self.tickers, 1):
                logger.info(f"[{i}/{len(self.tickers)}] Analizando {ticker}")
                
                await self.analizar_ticker(ticker)
                
                # Esperar entre tickers
                await asyncio.sleep(10)
            
            # Limpiar archivos antiguos
            self.limpiar_archivos_antiguos()
            
            duracion = (datetime.now() - inicio).total_seconds() / 60
            
            # Mensaje de finalización
            await self.enviar_mensaje_telegram(
                f"CICLO COMPLETADO\n"
                f"Duracion: {duracion:.1f} minutos\n"
                f"Tickers: {len(self.tickers)}"
            )
            
        except Exception as e:
            logger.error(f"Error en ciclo: {e}")
            await self.enviar_mensaje_telegram(f"Error en ciclo: {str(e)}")
    
    def limpiar_archivos_antiguos(self, horas=24):
        """Limpia archivos de gráficos más antiguos que X horas"""
        try:
            ahora = time.time()
            patrones = ["mc_*.png", "tecnico_*.png", "analisis_*.png"]
            
            eliminados = 0
            for patron in patrones:
                for archivo in glob.glob(patron):
                    if os.path.isfile(archivo):
                        tiempo_archivo = os.path.getmtime(archivo)
                        if (ahora - tiempo_archivo) > (horas * 3600):
                            os.remove(archivo)
                            eliminados += 1
                            logger.info(f"Eliminado: {archivo}")
            
            if eliminados > 0:
                logger.info(f"Limpiados {eliminados} archivos antiguos")
                
        except Exception as e:
            logger.error(f"Error limpiando archivos: {e}")
    
    def programar_ciclo(self):
        """Programa la ejecución cada 6 horas"""
        # Programar cada 6 horas
        schedule.every(6).hours.do(lambda: asyncio.run(self.ejecutar_ciclo_completo()))
        
        # Ejecutar primero ahora
        logger.info("Ejecutando primer ciclo...")
        asyncio.run(self.ejecutar_ciclo_completo())
        
        logger.info("Ciclo programado cada 6 horas")
        
        # Bucle principal
        while True:
            schedule.run_pending()
            time.sleep(60)  # Verificar cada minuto

def main():
    """Función principal"""
    print("="*80)
    print("ANALIZADOR INTEGRADO CON TELEGRAM")
    print("="*80)
    
    # Verificar scripts
    if not os.path.exists(SCRIPT_MTCARLO):
        print(f"Error: No se encuentra {SCRIPT_MTCARLO}")
        return
    
    if not os.path.exists(SCRIPT_FINALEQUANT):
        print(f"Error: No se encuentra {SCRIPT_FINALEQUANT}")
        return
    
    # Crear analizador
    analizador = AnalizadorIntegrado()
    
    print(f"\nConfiguracion:")
    print(f"   Tickers: {len(analizador.tickers)}")
    print(f"   Token: {TELEGRAM_TOKEN[:10]}...")
    print(f"   Chat ID: {TELEGRAM_CHAT_ID}")
    print(f"   Directorio: {os.getcwd()}")
    
    print("\nIniciando...")
    print("Ctrl+C para detener")
    
    try:
        analizador.programar_ciclo()
    except KeyboardInterrupt:
        print("\nPrograma detenido")
    except Exception as e:
        print(f"\nError: {e}")

if __name__ == "__main__":
    main()