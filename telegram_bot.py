import os
import asyncio
import logging
import subprocess
import sys
import glob
import json
import time
import re
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

# Configuración
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
AUTHORIZED_CHAT_ID = int(os.getenv('TELEGRAM_CHAT_ID', '0'))
TICKERS_FILE = os.getenv('TICKERS_FILE', 'tickers.txt')

# Configuración de logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Rutas de los scripts
SCRIPT_MTCARLO = "mtcarlo.py"
SCRIPT_FINALEQUANT = "finalequant.py"

# Estado de los análisis
analisis_en_curso = False
ultimo_analisis = None

# Estado de configuración por usuario
configuracion_usuario = {}

class AnalizadorTelegram:
    def __init__(self):
        self.tickers = self.cargar_tickers()
        
    def cargar_tickers(self):
        """Carga los tickers desde el archivo"""
        try:
            with open(TICKERS_FILE, 'r', encoding='utf-8') as f:
                tickers = [line.strip() for line in f if line.strip()]
            return tickers
        except FileNotFoundError:
            # Crear archivo con tickers por defecto
            tickers_default = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA']
            with open(TICKERS_FILE, 'w', encoding='utf-8') as f:
                for ticker in tickers_default:
                    f.write(f"{ticker}\n")
            return tickers_default
    
    def guardar_tickers(self, tickers):
        """Guarda la lista de tickers"""
        with open(TICKERS_FILE, 'w', encoding='utf-8') as f:
            for ticker in tickers:
                f.write(f"{ticker}\n")
        self.tickers = tickers
    
    def limpiar_imagenes_antiguas(self, horas=1):
        """Elimina imágenes más antiguas que X horas"""
        try:
            ahora = time.time()
            patrones = ["mc_*.png", "tecnico_*.png", "analisis_*.png", "test_*.png"]
            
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
                return eliminados
            return 0
        except Exception as e:
            logger.error(f"Error limpiando archivos: {e}")
            return 0

# Instancia global del analizador
analizador = AnalizadorTelegram()

# ==================== FUNCIONES PARA EJECUTAR SCRIPTS ====================

def ejecutar_script_con_encoding(script_path, input_data, timeout=300):
    """Ejecuta un script manejando correctamente el encoding"""
    try:
        # Configurar el entorno para evitar problemas de encoding
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUTF8'] = '1'
        
        # En Windows, necesitamos configurar el código de página
        if sys.platform == 'win32':
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)  # UTF-8
            kernel32.SetConsoleCP(65001)  # UTF-8
        
        # Ejecutar el script
        process = subprocess.Popen(
            [sys.executable, script_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=os.getcwd()
        )
        
        try:
            stdout, stderr = process.communicate(
                input=input_data.encode('utf-8') if input_data else None,
                timeout=timeout
            )
            
            # Decodificar la salida ignorando errores
            stdout_str = stdout.decode('utf-8', errors='ignore') if stdout else ""
            stderr_str = stderr.decode('utf-8', errors='ignore') if stderr else ""
            
            return process.returncode, stdout_str, stderr_str
            
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            return -1, "", "Timeout expired"
            
    except Exception as e:
        logger.error(f"Error ejecutando script: {e}")
        return -1, "", str(e)

# ==================== FUNCIÓN PARA EXTRAER PROBABILIDADES ====================

def extraer_probabilidades(output):
    """Extrae las probabilidades de subida/bajada de la salida del script"""
    prob_subida = None
    prob_bajada = None
    precio_actual = None
    
    # Buscar líneas con probabilidades
    lineas = output.split('\n')
    for linea in lineas:
        # Buscar precio actual
        if 'Precio actual:' in linea or 'precio actual:' in linea.lower():
            match = re.search(r'\$?(\d+\.?\d*)', linea)
            if match:
                precio_actual = float(match.group(1))
        
        # Buscar probabilidad de subida
        if 'probabilidad de subida' in linea.lower() or 'Probabilidad de subida' in linea:
            match = re.search(r'(\d+\.?\d*)%', linea)
            if match:
                prob_subida = float(match.group(1))
        
        # Buscar probabilidad de bajada
        if 'probabilidad de bajada' in linea.lower() or 'Probabilidad de bajada' in linea:
            match = re.search(r'(\d+\.?\d*)%', linea)
            if match:
                prob_bajada = float(match.group(1))
        
        # También buscar en el formato de estadísticas
        if 'Probabilidad de subida:' in linea:
            match = re.search(r'(\d+\.?\d*)%', linea)
            if match:
                prob_subida = float(match.group(1))
        
        if 'Probabilidad de bajada:' in linea:
            match = re.search(r'(\d+\.?\d*)%', linea)
            if match:
                prob_bajada = float(match.group(1))
    
    return prob_subida, prob_bajada, precio_actual

# ==================== COMANDOS DEL BOT ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /start - Muestra mensaje de bienvenida"""
    user_id = update.effective_user.id
    
    # Verificar si el usuario está autorizado
    if user_id != AUTHORIZED_CHAT_ID:
        await update.message.reply_text("⛔ You are not authorized to use this bot.")
        return
    
    mensaje = (
        "🤖 *Welcome to Stock Analyzer Bot*\n\n"
        "Available commands:\n"
        "🔹 `/analyze` - Start analysis with custom parameters\n"
        "🔹 `/config` - Configure analysis parameters\n"
        "🔹 `/stock TICKER` - Analyze a specific stock (e.g., /stock AAPL)\n"
        "🔹 `/prob TICKER` - Get probability of price movement for tomorrow\n"
        "🔹 `/list` - View ticker list\n"
        "🔹 `/add TICKER` - Add new ticker to list\n"
        "🔹 `/remove TICKER` - Remove a ticker from list\n"
        "🔹 `/status` - Check analysis status\n"
        "🔹 `/clean` - Clean old images\n"
        "🔹 `/help` - Show this help\n\n"
        "Select an option to begin:"
    )
    
    # Crear teclado inline
    keyboard = [
        [InlineKeyboardButton("📊 Start Analysis", callback_data='analyze')],
        [InlineKeyboardButton("⚙️ Configure Parameters", callback_data='config')],
        [InlineKeyboardButton("🔍 Analyze Custom Stock", callback_data='custom_stock')],
        [InlineKeyboardButton("📈 Get Probability Only", callback_data='probability_only')],
        [InlineKeyboardButton("📋 View Tickers", callback_data='view_tickers')],
        [InlineKeyboardButton("➕ Add Ticker", callback_data='add_prompt')],
        [InlineKeyboardButton("🗑️ Clean Images", callback_data='clean')],
        [InlineKeyboardButton("ℹ️ Status", callback_data='status')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /help - Muestra ayuda"""
    await start(update, context)

async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /analyze - Inicia análisis con parámetros configurados"""
    await iniciar_analisis(update, context)

async def config_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /config - Configura parámetros de análisis"""
    await mostrar_menu_configuracion(update, context)

async def prob_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /prob - Obtiene solo la probabilidad de movimiento del precio"""
    if len(context.args) == 0:
        await update.message.reply_text("❌ Usage: /prob TICKER (e.g., /prob AAPL)")
        return
    
    ticker = context.args[0].upper()
    await obtener_probabilidad_solo(update, context, ticker)

async def stock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /stock - Analiza un stock específico"""
    if len(context.args) == 0:
        await update.message.reply_text("❌ Usage: /stock TICKER (e.g., /stock AAPL)")
        return
    
    ticker = context.args[0].upper()
    await analizar_stock_personalizado(update, context, ticker)

async def list_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /list - Muestra lista de tickers"""
    await mostrar_tickers(update, context)

async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /add - Añade un ticker"""
    if len(context.args) == 0:
        await update.message.reply_text("❌ Usage: /add TICKER (e.g., /add NFLX)")
        return
    
    ticker = context.args[0].upper()
    if ticker in analizador.tickers:
        await update.message.reply_text(f"⚠️ {ticker} is already in the list.")
        return
    
    analizador.tickers.append(ticker)
    analizador.guardar_tickers(analizador.tickers)
    await update.message.reply_text(f"✅ {ticker} added to the list.")

async def remove_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /remove - Quita un ticker"""
    if len(context.args) == 0:
        await update.message.reply_text("❌ Usage: /remove TICKER (e.g., /remove TSLA)")
        return
    
    ticker = context.args[0].upper()
    if ticker not in analizador.tickers:
        await update.message.reply_text(f"⚠️ {ticker} is not in the list.")
        return
    
    analizador.tickers.remove(ticker)
    analizador.guardar_tickers(analizador.tickers)
    await update.message.reply_text(f"✅ {ticker} removed from the list.")

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /status - Muestra estado del análisis"""
    await mostrar_estado(update, context)

async def clean_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando /clean - Limpia imágenes antiguas"""
    await limpiar_imagenes(update, context)

# ==================== FUNCIÓN PARA OBTENER SOLO PROBABILIDAD ====================

async def obtener_probabilidad_solo(update: Update, context: ContextTypes.DEFAULT_TYPE, ticker):
    """Obtiene solo la probabilidad de movimiento del precio para el día siguiente"""
    global analisis_en_curso
    
    user_id = update.effective_user.id
    
    # Verificar si hay un análisis en curso
    if analisis_en_curso:
        await update.message.reply_text("⚠️ An analysis is already in progress. Please wait.")
        return
    
    # Obtener configuración del usuario (usamos valores mínimos para ser rápidos)
    if user_id not in configuracion_usuario:
        configuracion_usuario[user_id] = {
            'años_historicos': 3,  # Reducido para ser más rápido
            'años_prediccion': 0.1,  # Mínimo
            'n_rachas': 3,
            'num_simulaciones': 500  # Menos simulaciones para ser rápido
        }
    
    config = configuracion_usuario[user_id]
    
    # Mensaje de inicio
    mensaje_inicio = await update.message.reply_text(
        f"📊 *Calculando probabilidades para {ticker}...*\n\n"
        f"⏳ Por favor espera...",
        parse_mode='Markdown'
    )
    
    analisis_en_curso = True
    
    try:
        # Ejecutar Monte Carlo con parámetros personalizados (solo para obtener probabilidades)
        input_mc = f"{ticker}\n{config['años_historicos']}\n{0.1}\n{config['num_simulaciones']}\n{config['n_rachas']}\n"
        
        returncode, stdout, stderr = ejecutar_script_con_encoding(
            SCRIPT_MTCARLO,
            input_mc,
            timeout=180  # Timeout reducido
        )
        
        # Extraer probabilidades
        prob_subida, prob_bajada, precio_actual = extraer_probabilidades(stdout)
        
        # Si no encontramos las probabilidades, intentamos calcularlas manualmente
        if prob_subida is None or prob_bajada is None:
            # Intentar extraer de las estadísticas históricas
            lineas = stdout.split('\n')
            for linea in lineas:
                if 'Probabilidad de subida' in linea:
                    match = re.search(r'(\d+\.?\d*)%', linea)
                    if match:
                        prob_subida = float(match.group(1))
                if 'Probabilidad de bajada' in linea:
                    match = re.search(r'(\d+\.?\d*)%', linea)
                    if match:
                        prob_bajada = float(match.group(1))
                if 'Precio actual' in linea or 'precio actual' in linea.lower():
                    match = re.search(r'\$?(\d+\.?\d*)', linea)
                    if match:
                        precio_actual = float(match.group(1))
        
        # Determinar la tendencia
        if prob_subida is not None and prob_bajada is not None:
            if prob_subida > prob_bajada:
                tendencia = "📈 ALCISTA"
                emoji = "🟢"
                consejo = "Considera comprar"
            elif prob_bajada > prob_subida:
                tendencia = "📉 BAJISTA"
                emoji = "🔴"
                consejo = "Considera vender o esperar"
            else:
                tendencia = "➖ NEUTRAL"
                emoji = "🟡"
                consejo = "Mantente al margen"
            
            # Calcular el ratio
            ratio = prob_subida / prob_bajada if prob_bajada > 0 else 999
            
            # Mensaje de probabilidad
            mensaje_prob = (
                f"📊 *ANÁLISIS DE PROBABILIDAD PARA {ticker}*\n\n"
                f"💰 Precio actual: ${precio_actual:.2f}\n\n"
                f"📈 Probabilidad de SUBIDA: {prob_subida:.1f}%\n"
                f"📉 Probabilidad de BAJADA: {prob_bajada:.1f}%\n"
                f"⚖️ Ratio Subida/Bajada: {ratio:.2f}\n\n"
                f"🎯 Tendencia: {emoji} {tendencia}\n"
                f"💡 Consejo: {consejo}\n\n"
                f"_Basado en datos históricos de los últimos {config['años_historicos']} años_"
            )
            
            await mensaje_inicio.edit_text(mensaje_prob, parse_mode='Markdown')
        else:
            await mensaje_inicio.edit_text(
                f"❌ No se pudieron calcular las probabilidades para {ticker}.\n"
                f"Intenta con /stock {ticker} para un análisis completo."
            )
        
    except Exception as e:
        await mensaje_inicio.edit_text(f"❌ Error calculando probabilidades: {str(e)}")
        logger.error(f"Error en probability only: {e}")
    finally:
        analisis_en_curso = False
        # Limpiar imágenes generadas
        analizador.limpiar_imagenes_antiguas(horas=0)

# ==================== FUNCIÓN PARA ANALIZAR STOCK PERSONALIZADO ====================

async def analizar_stock_personalizado(update: Update, context: ContextTypes.DEFAULT_TYPE, ticker):
    """Analiza un stock específico introducido por el usuario y muestra probabilidades"""
    global analisis_en_curso
    
    user_id = update.effective_user.id
    
    # Verificar si hay un análisis en curso
    if analisis_en_curso:
        await update.message.reply_text("⚠️ An analysis is already in progress. Please wait.")
        return
    
    # Obtener configuración del usuario
    if user_id not in configuracion_usuario:
        configuracion_usuario[user_id] = {
            'años_historicos': 5,
            'años_prediccion': 1,
            'n_rachas': 5,
            'num_simulaciones': 1000
        }
    
    config = configuracion_usuario[user_id]
    
    # Mensaje de inicio
    mensaje_inicio = await update.message.reply_text(
        f"🔍 *Analizando stock personalizado: {ticker}*\n\n"
        f"📊 Usando tu configuración:\n"
        f"• Años históricos: {config['años_historicos']}\n"
        f"• Años predicción: {config['años_prediccion']}\n"
        f"• Días de racha (n): {config['n_rachas']}\n"
        f"• Simulaciones: {config['num_simulaciones']}\n\n"
        f"🔄 Iniciando análisis...",
        parse_mode='Markdown'
    )
    
    analisis_en_curso = True
    
    try:
        # Ejecutar Monte Carlo con parámetros personalizados
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"📊 Ejecutando Monte Carlo para {ticker}..."
        )
        
        input_mc = f"{ticker}\n{config['años_historicos']}\n{config['años_prediccion']}\n{config['num_simulaciones']}\n{config['n_rachas']}\n"
        
        returncode, stdout, stderr = ejecutar_script_con_encoding(
            SCRIPT_MTCARLO,
            input_mc,
            timeout=300
        )
        
        # Extraer probabilidades
        prob_subida, prob_bajada, precio_actual = extraer_probabilidades(stdout)
        
        if returncode == 0:
            # Buscar y enviar gráficos de MC
            imagenes_mc = glob.glob(f"mc_{ticker}_*.png") + glob.glob(f"*{ticker}*.png")
            imagenes_mc = list(set(imagenes_mc))
            
            if imagenes_mc:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"📸 Enviando {len(imagenes_mc)} gráficos de Monte Carlo..."
                )
                for img in imagenes_mc:
                    if os.path.exists(img):
                        with open(img, 'rb') as f:
                            await context.bot.send_photo(
                                chat_id=update.effective_chat.id,
                                photo=f,
                                caption=f"📈 Monte Carlo - {ticker}"
                            )
        
        # Ejecutar análisis técnico
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"📊 Ejecutando análisis técnico para {ticker}..."
        )
        
        returncode, stdout, stderr = ejecutar_script_con_encoding(
            SCRIPT_FINALEQUANT,
            f"{ticker}\n",
            timeout=120
        )
        
        if returncode == 0:
            # Buscar y enviar gráficos técnicos
            imagenes_tec = glob.glob(f"tecnico_{ticker}_*.png") + glob.glob(f"analisis_{ticker}_*.png")
            imagenes_tec = list(set(imagenes_tec))
            
            if imagenes_tec:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"📸 Enviando {len(imagenes_tec)} gráficos de análisis técnico..."
                )
                for img in imagenes_tec:
                    if os.path.exists(img):
                        with open(img, 'rb') as f:
                            await context.bot.send_photo(
                                chat_id=update.effective_chat.id,
                                photo=f,
                                caption=f"📉 Análisis Técnico - {ticker}"
                            )
        
        # Mostrar probabilidades como mensaje final
        if prob_subida is not None and prob_bajada is not None and precio_actual is not None:
            if prob_subida > prob_bajada:
                tendencia = "📈 ALCISTA"
                emoji = "🟢"
                consejo = "Considera comprar"
            elif prob_bajada > prob_subida:
                tendencia = "📉 BAJISTA"
                emoji = "🔴"
                consejo = "Considera vender o esperar"
            else:
                tendencia = "➖ NEUTRAL"
                emoji = "🟡"
                consejo = "Mantente al margen"
            
            ratio = prob_subida / prob_bajada if prob_bajada > 0 else 999
            
            mensaje_final = (
                f"📊 *RESUMEN FINAL - {ticker}*\n\n"
                f"💰 Precio actual: ${precio_actual:.2f}\n\n"
                f"📈 Probabilidad de SUBIDA: {prob_subida:.1f}%\n"
                f"📉 Probabilidad de BAJADA: {prob_bajada:.1f}%\n"
                f"⚖️ Ratio Subida/Bajada: {ratio:.2f}\n\n"
                f"🎯 Tendencia: {emoji} {tendencia}\n"
                f"💡 Consejo: {consejo}\n\n"
                f"📊 Total gráficos generados: {len(imagenes_mc) + len(imagenes_tec)}\n"
                f"⚙️ Usa /config para cambiar parámetros o /prob {ticker} para solo probabilidades."
            )
        else:
            mensaje_final = (
                f"✅ *Análisis completado para {ticker}!*\n\n"
                f"📊 Total gráficos generados: {len(imagenes_mc) + len(imagenes_tec)}\n"
                f"💡 No se pudieron extraer las probabilidades automáticamente.\n"
                f"⚙️ Usa /config para cambiar parámetros."
            )
        
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=mensaje_final,
            parse_mode='Markdown'
        )
        
    except Exception as e:
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"❌ Error analizando {ticker}: {str(e)}"
        )
        logger.error(f"Error in custom stock analysis: {e}")
    finally:
        analisis_en_curso = False
        # Limpiar imágenes (opcional)
        # analizador.limpiar_imagenes_antiguas(horas=0)

# ==================== FUNCIONES DE CONFIGURACIÓN ====================

async def mostrar_menu_configuracion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Muestra menú de configuración de parámetros"""
    user_id = update.effective_user.id
    
    # Inicializar configuración si no existe
    if user_id not in configuracion_usuario:
        configuracion_usuario[user_id] = {
            'años_historicos': 5,
            'años_prediccion': 1,
            'n_rachas': 5,
            'num_simulaciones': 1000
        }
    
    config = configuracion_usuario[user_id]
    
    mensaje = (
        f"⚙️ *Configuración Actual*\n\n"
        f"📅 Años históricos: {config['años_historicos']}\n"
        f"🔮 Años predicción: {config['años_prediccion']}\n"
        f"📊 Días de racha (n): {config['n_rachas']}\n"
        f"🎲 Simulaciones: {config['num_simulaciones']}\n\n"
        f"Selecciona un parámetro para cambiar:"
    )
    
    keyboard = [
        [InlineKeyboardButton(f"📅 Años históricos ({config['años_historicos']})", callback_data='config_historicos')],
        [InlineKeyboardButton(f"🔮 Años predicción ({config['años_prediccion']})", callback_data='config_prediccion')],
        [InlineKeyboardButton(f"📊 Días de racha ({config['n_rachas']})", callback_data='config_rachas')],
        [InlineKeyboardButton(f"🎲 Simulaciones ({config['num_simulaciones']})", callback_data='config_simulaciones')],
        [InlineKeyboardButton("✅ Guardar y volver", callback_data='config_save')],
        [InlineKeyboardButton("🔙 Atrás", callback_data='back')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Verificar si es callback o mensaje
    if update.callback_query:
        await update.callback_query.edit_message_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await update.message.reply_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def configurar_parametro(update: Update, context: ContextTypes.DEFAULT_TYPE, parametro, mensaje):
    """Inicia la configuración de un parámetro específico"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    context.user_data['configurando'] = parametro
    
    await query.edit_message_text(
        f"{mensaje}\n\n"
        f"Envíame el nuevo valor (o /cancel para cancelar)"
    )

# ==================== MANEJADORES DE CALLBACKS ====================

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Maneja los botones inline"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == 'analyze':
        await iniciar_analisis_callback(query, context)
    elif data == 'config':
        await mostrar_menu_configuracion(update, context)
    elif data == 'custom_stock':
        await query.edit_message_text(
            "🔍 *Analizar Stock Personalizado*\n\n"
            "Envíame el ticker que quieres analizar (ej: AAPL, GOOGL, TSLA)\n"
            "O escribe /cancel para volver",
            parse_mode='Markdown'
        )
        context.user_data['waiting_for_stock'] = True
    elif data == 'probability_only':
        await query.edit_message_text(
            "📈 *Obtener Probabilidad Solamente*\n\n"
            "Envíame el ticker para calcular la probabilidad (ej: AAPL, GOOGL)\n"
            "O escribe /cancel para volver",
            parse_mode='Markdown'
        )
        context.user_data['waiting_for_prob'] = True
    elif data == 'config_historicos':
        await configurar_parametro(update, context, 'años_historicos', 
                                   "📅 Introduce el número de años históricos a analizar (recomendado: 5):")
    elif data == 'config_prediccion':
        await configurar_parametro(update, context, 'años_prediccion',
                                   "🔮 Introduce el número de años a predecir (ej: 1, 2, 5):")
    elif data == 'config_rachas':
        await configurar_parametro(update, context, 'n_rachas',
                                   "📊 Introduce la longitud de racha (n) a analizar (ej: 5, 10, 15):")
    elif data == 'config_simulaciones':
        await configurar_parametro(update, context, 'num_simulaciones',
                                   "🎲 Introduce el número de simulaciones a ejecutar (recomendado: 1000):")
    elif data == 'config_save':
        await mostrar_menu_configuracion(update, context)
    elif data == 'view_tickers':
        await mostrar_tickers_callback(query)
    elif data == 'add_prompt':
        await query.edit_message_text(
            "✏️ Envíame el ticker que quieres añadir a la lista (ej: NFLX)\n"
            "O escribe /cancel para volver"
        )
        context.user_data['waiting_for_ticker'] = 'add'
    elif data == 'clean':
        await limpiar_imagenes_callback(query)
    elif data == 'status':
        await mostrar_estado_callback(query)
    elif data.startswith('analyze_'):
        # Analizar un ticker específico de la lista
        ticker = data.replace('analyze_', '')
        await analizar_ticker_individual(query, context, ticker)
    elif data == 'analyze_all':
        await analizar_todos_handler(update, context)
    elif data == 'analyze_mc':
        await analizar_mc_handler(update, context)
    elif data == 'analyze_technical':
        await analizar_tecnico_handler(update, context)
    elif data == 'select_ticker':
        await seleccionar_ticker_handler(update, context)
    elif data == 'back':
        await volver_menu_principal(query)

async def mensaje_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Maneja mensajes de texto"""
    texto = update.message.text
    
    # Verificar si estamos esperando un stock personalizado
    if 'waiting_for_stock' in context.user_data:
        if texto.lower() == '/cancel':
            context.user_data.pop('waiting_for_stock')
            await update.message.reply_text("❌ Operación cancelada.")
            await start(update, context)
            return
        
        ticker = texto.upper()
        context.user_data.pop('waiting_for_stock')
        await analizar_stock_personalizado(update, context, ticker)
        return
    
    # Verificar si estamos esperando solo probabilidad
    if 'waiting_for_prob' in context.user_data:
        if texto.lower() == '/cancel':
            context.user_data.pop('waiting_for_prob')
            await update.message.reply_text("❌ Operación cancelada.")
            await start(update, context)
            return
        
        ticker = texto.upper()
        context.user_data.pop('waiting_for_prob')
        await obtener_probabilidad_solo(update, context, ticker)
        return
    
    # Verificar si estamos configurando un parámetro
    if 'configurando' in context.user_data:
        if texto.lower() == '/cancel':
            context.user_data.pop('configurando')
            await update.message.reply_text("❌ Configuración cancelada.")
            await start(update, context)
            return
        
        parametro = context.user_data['configurando']
        user_id = update.effective_user.id
        
        try:
            if parametro == 'años_historicos':
                valor = int(texto)
                if valor <= 0:
                    raise ValueError("Debe ser positivo")
                configuracion_usuario[user_id]['años_historicos'] = valor
                await update.message.reply_text(f"✅ Años históricos establecidos en {valor}")
                
            elif parametro == 'años_prediccion':
                valor = float(texto)
                if valor <= 0:
                    raise ValueError("Debe ser positivo")
                configuracion_usuario[user_id]['años_prediccion'] = valor
                await update.message.reply_text(f"✅ Años predicción establecidos en {valor}")
                
            elif parametro == 'n_rachas':
                valor = int(texto)
                if valor <= 0:
                    raise ValueError("Debe ser positivo")
                configuracion_usuario[user_id]['n_rachas'] = valor
                await update.message.reply_text(f"✅ Días de racha establecidos en {valor}")
                
            elif parametro == 'num_simulaciones':
                valor = int(texto)
                if valor <= 0:
                    raise ValueError("Debe ser positivo")
                configuracion_usuario[user_id]['num_simulaciones'] = valor
                await update.message.reply_text(f"✅ Simulaciones establecidas en {valor}")
            
            context.user_data.pop('configurando')
            await mostrar_menu_configuracion(update, context)
            
        except ValueError:
            await update.message.reply_text("❌ Valor inválido. Por favor, introduce un número positivo.")
        return
    
    # Verificar si estamos esperando un ticker para añadir
    if 'waiting_for_ticker' in context.user_data:
        if texto.lower() == '/cancel':
            context.user_data.pop('waiting_for_ticker')
            await update.message.reply_text("❌ Operación cancelada.")
            await start(update, context)
            return
        
        accion = context.user_data['waiting_for_ticker']
        if accion == 'add':
            ticker = texto.upper()
            if ticker in analizador.tickers:
                await update.message.reply_text(f"⚠️ {ticker} ya está en la lista.")
            else:
                analizador.tickers.append(ticker)
                analizador.guardar_tickers(analizador.tickers)
                await update.message.reply_text(f"✅ {ticker} añadido a la lista.")
            
            context.user_data.pop('waiting_for_ticker')
            await start(update, context)

# ==================== FUNCIONES AUXILIARES (ANÁLISIS COMPLETO) ====================

async def volver_menu_principal(query):
    """Vuelve al menú principal"""
    keyboard = [
        [InlineKeyboardButton("📊 Iniciar Análisis", callback_data='analyze')],
        [InlineKeyboardButton("⚙️ Configurar Parámetros", callback_data='config')],
        [InlineKeyboardButton("🔍 Analizar Stock Personalizado", callback_data='custom_stock')],
        [InlineKeyboardButton("📈 Solo Probabilidad", callback_data='probability_only')],
        [InlineKeyboardButton("📋 Ver Tickers", callback_data='view_tickers')],
        [InlineKeyboardButton("➕ Añadir Ticker", callback_data='add_prompt')],
        [InlineKeyboardButton("🗑️ Limpiar Imágenes", callback_data='clean')],
        [InlineKeyboardButton("ℹ️ Estado", callback_data='status')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "🤖 *Menú Principal*\n\nSelecciona una opción:",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def mostrar_tickers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Muestra la lista de tickers"""
    tickers_list = "\n".join([f"• {t}" for t in analizador.tickers])
    mensaje = f"📋 *Lista de Tickers ({len(analizador.tickers)})*\n\n{tickers_list}\n\n💡 Usa /stock TICKER para analizar cualquier acción, aunque no esté en la lista."
    
    keyboard = [[InlineKeyboardButton("🔙 Atrás", callback_data='back')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def mostrar_tickers_callback(query):
    """Muestra la lista de tickers (callback)"""
    tickers_list = "\n".join([f"• {t}" for t in analizador.tickers])
    mensaje = f"📋 *Lista de Tickers ({len(analizador.tickers)})*\n\n{tickers_list}\n\n💡 Usa /stock TICKER para analizar cualquier acción, aunque no esté en la lista."
    
    keyboard = [[InlineKeyboardButton("🔙 Atrás", callback_data='back')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def mostrar_estado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Muestra el estado actual"""
    await mostrar_estado_callback(None, update)

async def mostrar_estado_callback(query, update=None):
    """Muestra el estado (callback)"""
    global analisis_en_curso, ultimo_analisis
    
    estado = "🟢 *Disponible*" if not analisis_en_curso else "🔴 *En Progreso*"
    
    if ultimo_analisis:
        ultimo = f"Último análisis: {ultimo_analisis}"
    else:
        ultimo = "Sin análisis previos"
    
    # Contar imágenes
    imagenes = glob.glob("*.png")
    
    mensaje = (
        f"📊 *Estado del Sistema*\n\n"
        f"Estado: {estado}\n"
        f"{ultimo}\n"
        f"Tickers en lista: {len(analizador.tickers)}\n"
        f"Imágenes en carpeta: {len(imagenes)}\n\n"
        f"Usa /analyze para iniciar análisis o /stock TICKER para stocks personalizados."
    )
    
    keyboard = [[InlineKeyboardButton("🔙 Atrás", callback_data='back')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if query:
        await query.edit_message_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await update.message.reply_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def limpiar_imagenes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Limpia imágenes antiguas"""
    await limpiar_imagenes_callback(None, update)

async def limpiar_imagenes_callback(query, update=None):
    """Limpia imágenes antiguas (callback)"""
    eliminadas = analizador.limpiar_imagenes_antiguas(horas=0)  # Eliminar todas
    
    mensaje = f"✅ Eliminadas {eliminadas} imágenes antiguas."
    
    keyboard = [[InlineKeyboardButton("🔙 Atrás", callback_data='back')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if query:
        await query.edit_message_text(mensaje, reply_markup=reply_markup)
    else:
        await update.message.reply_text(mensaje, reply_markup=reply_markup)

async def iniciar_analisis(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Inicia el análisis completo"""
    await iniciar_analisis_callback(None, context, update)

async def iniciar_analisis_callback(query, context, update=None):
    """Inicia el análisis completo (callback)"""
    global analisis_en_curso, ultimo_analisis
    
    if analisis_en_curso:
        mensaje = "⚠️ Ya hay un análisis en curso. Por favor espera."
        if query:
            await query.edit_message_text(mensaje)
        else:
            await update.message.reply_text(mensaje)
        return
    
    # Mostrar opciones de análisis
    keyboard = [
        [InlineKeyboardButton("📊 Análisis Completo (Todos en lista)", callback_data='analyze_all')],
        [InlineKeyboardButton("📈 Solo Monte Carlo", callback_data='analyze_mc')],
        [InlineKeyboardButton("📉 Solo Técnico", callback_data='analyze_technical')],
        [InlineKeyboardButton("🎯 Seleccionar de Lista", callback_data='select_ticker')],
        [InlineKeyboardButton("🔍 Stock Personalizado", callback_data='custom_stock')],
        [InlineKeyboardButton("📈 Solo Probabilidad", callback_data='probability_only')],
        [InlineKeyboardButton("🔙 Cancelar", callback_data='back')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    mensaje = "🤔 *¿Qué tipo de análisis quieres realizar?*\n\n💡 También puedes usar /stock TICKER directamente para cualquier acción."
    
    if query:
        await query.edit_message_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await update.message.reply_text(mensaje, parse_mode='Markdown', reply_markup=reply_markup)

async def seleccionar_ticker_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Muestra menú para seleccionar ticker de la lista"""
    query = update.callback_query
    
    # Crear botones para cada ticker
    keyboard = []
    fila = []
    for i, ticker in enumerate(analizador.tickers):
        fila.append(InlineKeyboardButton(ticker, callback_data=f'analyze_{ticker}'))
        if (i + 1) % 3 == 0:  # 3 por fila
            keyboard.append(fila)
            fila = []
    if fila:
        keyboard.append(fila)
    
    keyboard.append([InlineKeyboardButton("🔍 Stock Personalizado", callback_data='custom_stock')])
    keyboard.append([InlineKeyboardButton("📈 Solo Probabilidad", callback_data='probability_only')])
    keyboard.append([InlineKeyboardButton("🔙 Atrás", callback_data='back')])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "🎯 *Selecciona un ticker para analizar:*\n\n💡 También puedes analizar cualquier acción que no esté en la lista con la opción 'Stock Personalizado'.",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def analizar_ticker_individual(query, context, ticker):
    """Analiza un ticker específico de la lista con la configuración del usuario y muestra probabilidades"""
    global analisis_en_curso
    
    user_id = query.from_user.id
    
    # Obtener configuración del usuario
    if user_id not in configuracion_usuario:
        configuracion_usuario[user_id] = {
            'años_historicos': 5,
            'años_prediccion': 1,
            'n_rachas': 5,
            'num_simulaciones': 1000
        }
    
    config = configuracion_usuario[user_id]
    
    await query.edit_message_text(f"🔄 Iniciando análisis de {ticker}...")
    
    # Mostrar configuración utilizada
    await context.bot.send_message(
        chat_id=query.message.chat_id,
        text=(
            f"📊 *Parámetros de Análisis*\n"
            f"• Años históricos: {config['años_historicos']}\n"
            f"• Años predicción: {config['años_prediccion']}\n"
            f"• Días de racha (n): {config['n_rachas']}\n"
            f"• Simulaciones: {config['num_simulaciones']}"
        ),
        parse_mode='Markdown'
    )
    
    analisis_en_curso = True
    
    try:
        # Ejecutar Monte Carlo
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"📊 Ejecutando Monte Carlo para {ticker}..."
        )
        
        input_mc = f"{ticker}\n{config['años_historicos']}\n{config['años_prediccion']}\n{config['num_simulaciones']}\n{config['n_rachas']}\n"
        
        returncode, stdout, stderr = ejecutar_script_con_encoding(
            SCRIPT_MTCARLO,
            input_mc,
            timeout=300
        )
        
        # Extraer probabilidades
        prob_subida, prob_bajada, precio_actual = extraer_probabilidades(stdout)
        
        # Buscar y enviar gráficos de MC
        imagenes_mc = glob.glob(f"mc_{ticker}_*.png") + glob.glob(f"*{ticker}*.png")
        imagenes_mc = list(set(imagenes_mc))
        
        for img in imagenes_mc:
            if os.path.exists(img):
                with open(img, 'rb') as f:
                    await context.bot.send_photo(
                        chat_id=query.message.chat_id,
                        photo=f,
                        caption=f"📈 Monte Carlo - {ticker}"
                    )
        
        # Ejecutar análisis técnico
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"📊 Ejecutando análisis técnico para {ticker}..."
        )
        
        returncode, stdout, stderr = ejecutar_script_con_encoding(
            SCRIPT_FINALEQUANT,
            f"{ticker}\n",
            timeout=120
        )
        
        # Buscar y enviar gráficos técnicos
        imagenes_tec = glob.glob(f"tecnico_{ticker}_*.png") + glob.glob(f"analisis_{ticker}_*.png")
        imagenes_tec = list(set(imagenes_tec))
        
        for img in imagenes_tec:
            if os.path.exists(img):
                with open(img, 'rb') as f:
                    await context.bot.send_photo(
                        chat_id=query.message.chat_id,
                        photo=f,
                        caption=f"📉 Análisis Técnico - {ticker}"
                    )
        
        # Mostrar probabilidades como mensaje final
        if prob_subida is not None and prob_bajada is not None and precio_actual is not None:
            if prob_subida > prob_bajada:
                tendencia = "📈 ALCISTA"
                emoji = "🟢"
                consejo = "Considera comprar"
            elif prob_bajada > prob_subida:
                tendencia = "📉 BAJISTA"
                emoji = "🔴"
                consejo = "Considera vender o esperar"
            else:
                tendencia = "➖ NEUTRAL"
                emoji = "🟡"
                consejo = "Mantente al margen"
            
            ratio = prob_subida / prob_bajada if prob_bajada > 0 else 999
            
            mensaje_final = (
                f"📊 *RESUMEN FINAL - {ticker}*\n\n"
                f"💰 Precio actual: ${precio_actual:.2f}\n\n"
                f"📈 Probabilidad de SUBIDA: {prob_subida:.1f}%\n"
                f"📉 Probabilidad de BAJADA: {prob_bajada:.1f}%\n"
                f"⚖️ Ratio Subida/Bajada: {ratio:.2f}\n\n"
                f"🎯 Tendencia: {emoji} {tendencia}\n"
                f"💡 Consejo: {consejo}\n\n"
                f"📊 Total gráficos: {len(imagenes_mc) + len(imagenes_tec)}"
            )
        else:
            mensaje_final = f"✅ Análisis de {ticker} completado."
        
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=mensaje_final,
            parse_mode='Markdown'
        )
        
    except Exception as e:
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=f"❌ Error analizando {ticker}: {str(e)}"
        )
    finally:
        analisis_en_curso = False
        # Limpiar imágenes
        analizador.limpiar_imagenes_antiguas(horas=0)

# Las funciones analizar_todos_handler, analizar_mc_handler y analizar_tecnico_handler
# se mantienen igual que en la versión anterior, pero también deberían mostrar probabilidades al final

# ==================== CONFIGURACIÓN DEL BOT ====================

def main():
    """Función principal"""
    print("="*60)
    print("🤖 TELEGRAM BOT - STOCK ANALYZER")
    print("="*60)
    
    if not TELEGRAM_TOKEN:
        print("❌ Error: TELEGRAM_TOKEN no configurado")
        return
    
    print(f"✅ Token configurado")
    print(f"✅ Chat ID autorizado: {AUTHORIZED_CHAT_ID}")
    print(f"✅ Tickers en lista: {len(analizador.tickers)}")
    
    # Configurar encoding para Windows
    if sys.platform == 'win32':
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)  # UTF-8
        kernel32.SetConsoleCP(65001)  # UTF-8
    
    # Crear aplicación
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    # Añadir manejadores de comandos
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("analyze", analyze_command))
    application.add_handler(CommandHandler("config", config_command))
    application.add_handler(CommandHandler("stock", stock_command))
    application.add_handler(CommandHandler("prob", prob_command))
    application.add_handler(CommandHandler("list", list_command))
    application.add_handler(CommandHandler("add", add_command))
    application.add_handler(CommandHandler("remove", remove_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("clean", clean_command))
    application.add_handler(CommandHandler("cancel", lambda u,c: u.message.reply_text("✅ Cancelado.")))
    
    # Añadir manejador de botones
    application.add_handler(CallbackQueryHandler(button_handler))
    
    # Añadir manejador de mensajes de texto
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mensaje_handler))
    
    print("\n🚀 Bot iniciado. Esperando mensajes...")
    print("Presiona Ctrl+C para detener")
    
    # Iniciar bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()