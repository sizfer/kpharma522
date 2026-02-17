import yfinance as yf
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import os
import warnings
warnings.filterwarnings('ignore')


class AnalizadorDecisionInversion:

    def __init__(self, ticker):
        """
        Inicializa el analizador para una acción específica
        """
        self.ticker = ticker
        self.datos = None
        self.precio_actual = None
        self.fecha_actual = None


    def descargar_datos_recientes(self, dias_historicos=252):
        """
        Descarga datos recientes de yfinance
        """
        print(f"\n📊 Descargando datos de {self.ticker}...")

        fecha_fin = datetime.now()
        fecha_inicio = fecha_fin - timedelta(days=dias_historicos)

        try:
            self.datos = yf.download(self.ticker,
                                     start=fecha_inicio,
                                     end=fecha_fin,
                                     progress=False)

            # Manejar MultiIndex si existe
            if isinstance(self.datos.columns, pd.MultiIndex):
                self.datos.columns = self.datos.columns.get_level_values(0)

            # Eliminar filas con NaN (primeras filas pueden tener NaN)
            self.datos = self.datos.dropna()

            if self.datos.empty:
                raise ValueError("No hay datos suficientes")

            self.precio_actual = float(self.datos['Close'].iloc[-1])
            self.fecha_actual = self.datos.index[-1]

            print(f"✅ Datos: {len(self.datos)} días")
            print(f"   Precio actual: ${self.precio_actual:.2f}")
            print(f"   Fecha: {self.fecha_actual.strftime('%Y-%m-%d')}")

            return True

        except Exception as e:
            print(f"❌ Error: {e}")
            return False


    def calcular_metricas_tecnicas(self):
        """
        Calcula todos los indicadores técnicos - VERSIÓN CORREGIDA
        """
        # Crear DataFrame con el mismo índice
        df = pd.DataFrame(index=self.datos.index)

        # Asignar valores asegurando que sean 1-dimensionales
        df['Close'] = self.datos['Close'].values.ravel()
        df['High'] = self.datos['High'].values.ravel()
        df['Low'] = self.datos['Low'].values.ravel()
        df['Volume'] = self.datos['Volume'].values.ravel()

        # Calcular retornos
        df['Retorno'] = df['Close'].pct_change()

        # Medias móviles (necesitan al menos 200 días)
        df['MA20'] = df['Close'].rolling(window=20, min_periods=20).mean()
        df['MA50'] = df['Close'].rolling(window=50, min_periods=50).mean()
        df['MA200'] = df['Close'].rolling(window=200, min_periods=200).mean()

        # RSI (necesita 14 días)
        delta = df['Close'].diff()
        gain = delta.clip(lower=0).rolling(window=14, min_periods=14).mean()
        loss = (-delta.clip(upper=0)).rolling(window=14, min_periods=14).mean()
        
        # Evitar división por cero
        rs = gain / loss.replace(0, np.nan)
        df['RSI'] = 100 - (100 / (1 + rs))

        # Bandas de Bollinger (necesitan 20 días)
        df['BB_medio'] = df['Close'].rolling(window=20, min_periods=20).mean()
        bb_std = df['Close'].rolling(window=20, min_periods=20).std()
        df['BB_superior'] = df['BB_medio'] + 2 * bb_std
        df['BB_inferior'] = df['BB_medio'] - 2 * bb_std

        # MACD (necesita 26 días para EMA26)
        ema12 = df['Close'].ewm(span=12, adjust=False).mean()
        ema26 = df['Close'].ewm(span=26, adjust=False).mean()
        df['MACD'] = ema12 - ema26
        df['MACD_signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
        df['MACD_hist'] = df['MACD'] - df['MACD_signal']

        # Volumen (necesita 20 días)
        df['Volumen_promedio'] = df['Volume'].rolling(window=20, min_periods=20).mean()
        df['Volumen_relativo'] = df['Volume'] / df['Volumen_promedio'].replace(0, np.nan)

        # Soportes y resistencias (necesitan 50 días)
        df['Max_50d'] = df['High'].rolling(window=50, min_periods=50).max()
        df['Min_50d'] = df['Low'].rolling(window=50, min_periods=50).min()

        # Distancias a soportes/resistencias
        df['Distancia_max'] = (df['Max_50d'] - df['Close']) / df['Max_50d'] * 100
        df['Distancia_min'] = (df['Close'] - df['Min_50d']) / df['Min_50d'] * 100

        # En lugar de eliminar todas las filas con NaN, 
        # nos quedamos con las últimas filas que tienen todos los datos
        # o al menos los más importantes
        
        # Verificar cuántas filas tienen MA200 (el indicador más exigente)
        filas_validas = df['MA200'].notna().sum()
        
        if filas_validas == 0:
            print(f"⚠️ No hay suficientes datos para MA200 (necesita 200 días)")
            # Usar los últimos 100 días que tienen la mayoría de indicadores
            df = df.tail(100).copy()
        else:
            # Quedarnos con las filas que tienen MA200 (las más recientes)
            df = df[df['MA200'].notna()].copy()
        
        # Verificar que no esté vacío
        if df.empty:
            print("❌ No hay suficientes datos después de calcular indicadores")
            return None

        self.datos = df
        print(f"✅ Indicadores calculados: {len(df)} días válidos")
        print(f"   Último día: {df.index[-1].strftime('%Y-%m-%d')}")
        
        return df.iloc[-1]


    def analizar_tendencia(self):
        """
        Analiza tendencia basada en medias móviles
        """
        if self.datos is None or len(self.datos) == 0:
            return 0

        ultimo = self.datos.iloc[-1]
        ultimos_5 = self.datos.tail(5)

        precio = float(ultimo['Close'])
        
        print(f"\n📊 ANÁLISIS DE TENDENCIA:")

        puntuacion = 0

        # MA20
        if pd.notna(ultimo['MA20']):
            ma20 = float(ultimo['MA20'])
            if precio > ma20:
                puntuacion += 15
                print(f"   ✅ MA20: ${ma20:.2f} (+15)")
            else:
                puntuacion -= 15
                print(f"   ❌ MA20: ${ma20:.2f} (-15)")
        else:
            print(f"   ⚠️ MA20 no disponible")

        # MA50
        if pd.notna(ultimo['MA50']):
            ma50 = float(ultimo['MA50'])
            if precio > ma50:
                puntuacion += 15
                print(f"   ✅ MA50: ${ma50:.2f} (+15)")
            else:
                puntuacion -= 15
                print(f"   ❌ MA50: ${ma50:.2f} (-15)")
        else:
            print(f"   ⚠️ MA50 no disponible")

        # MA200
        if pd.notna(ultimo['MA200']):
            ma200 = float(ultimo['MA200'])
            if precio > ma200:
                puntuacion += 20
                print(f"   ✅ MA200: ${ma200:.2f} (+20)")
            else:
                puntuacion -= 20
                print(f"   ❌ MA200: ${ma200:.2f} (-20)")
            
            # Orden de medias móviles (solo si todas están disponibles)
            if pd.notna(ultimo['MA20']) and pd.notna(ultimo['MA50']):
                if ma20 > ma50 > ma200:
                    puntuacion += 15
                    print(f"   ✅ Orden alcista (+15)")
                elif ma20 < ma50 < ma200:
                    puntuacion -= 15
                    print(f"   ❌ Orden bajista (-15)")
        else:
            print(f"   ⚠️ MA200 no disponible")

        # Pendiente últimos 5 días
        if len(ultimos_5) >= 5:
            pendiente = ((ultimos_5['Close'].iloc[-1] - ultimos_5['Close'].iloc[0]) / 
                         ultimos_5['Close'].iloc[0]) * 100

            if pendiente > 2:
                puntuacion += 10
                print(f"   ✅ Impulso: +{pendiente:.2f}% (+10)")
            elif pendiente < -2:
                puntuacion -= 10
                print(f"   ❌ Impulso: {pendiente:.2f}% (-10)")
            else:
                print(f"   ➖ Impulso neutral: {pendiente:.2f}% (0)")

        print(f"   Puntuación tendencia: {puntuacion}")
        return puntuacion


    def analizar_momentum(self):
        """
        Analiza indicadores de momentum (RSI, MACD)
        """
        if self.datos is None or len(self.datos) == 0:
            return 0

        ultimo = self.datos.iloc[-1]
        puntuacion = 0

        print(f"\n📊 ANÁLISIS DE MOMENTUM:")

        # RSI
        if pd.notna(ultimo['RSI']):
            rsi = float(ultimo['RSI'])
            print(f"   RSI: {rsi:.2f}")

            if rsi > 70:
                puntuacion -= 15
                print(f"   ⚠️  Sobrecomprado (-15)")
            elif rsi < 30:
                puntuacion += 15
                print(f"   💪 Sobrevendido (+15)")
            else:
                print(f"   ➖ RSI neutral (0)")
        else:
            print(f"   ⚠️ RSI no disponible")

        # MACD
        if pd.notna(ultimo['MACD']) and pd.notna(ultimo['MACD_signal']):
            if float(ultimo['MACD']) > float(ultimo['MACD_signal']):
                puntuacion += 15
                print(f"   ✅ MACD alcista (+15)")
            else:
                puntuacion -= 15
                print(f"   ❌ MACD bajista (-15)")
        else:
            print(f"   ⚠️ MACD no disponible")

        print(f"   Puntuación momentum: {puntuacion}")
        return puntuacion


    def analizar_bandas_bollinger(self):
        """
        Analiza posición respecto a Bandas de Bollinger
        """
        if self.datos is None or len(self.datos) == 0:
            return 0

        ultimo = self.datos.iloc[-1]
        puntuacion = 0

        print(f"\n📊 BANDAS DE BOLLINGER:")

        if (pd.notna(ultimo['BB_superior']) and 
            pd.notna(ultimo['BB_inferior']) and 
            pd.notna(ultimo['Close'])):

            precio = float(ultimo['Close'])
            bb_sup = float(ultimo['BB_superior'])
            bb_inf = float(ultimo['BB_inferior'])

            print(f"   Precio: ${precio:.2f}")
            print(f"   Banda superior: ${bb_sup:.2f}")
            print(f"   Banda inferior: ${bb_inf:.2f}")

            if precio >= bb_sup:
                puntuacion -= 10
                print(f"   ⚠️  Tocando banda superior (-10)")
            elif precio <= bb_inf:
                puntuacion += 10
                print(f"   💪 Tocando banda inferior (+10)")
            else:
                print(f"   ➖ Dentro de bandas (0)")
        else:
            print(f"   ⚠️ Bandas de Bollinger no disponibles")

        return puntuacion


    def analizar_soporte_resistencia(self):
        """
        Analiza proximidad a soportes y resistencias
        """
        if self.datos is None or len(self.datos) == 0:
            return 0

        ultimo = self.datos.iloc[-1]
        puntuacion = 0

        print(f"\n📊 SOPORTES Y RESISTENCIAS:")

        if (pd.notna(ultimo['Distancia_max']) and 
            pd.notna(ultimo['Distancia_min'])):

            dist_max = float(ultimo['Distancia_max'])
            dist_min = float(ultimo['Distancia_min'])

            print(f"   Distancia a resistencia: {dist_max:.2f}%")
            print(f"   Distancia a soporte: {dist_min:.2f}%")

            if dist_max < 3:
                puntuacion -= 8
                print(f"   ⚠️  Cerca de resistencia (-8)")
            elif dist_min < 3:
                puntuacion += 8
                print(f"   💪 Cerca de soporte (+8)")
            else:
                print(f"   ➖ Zona media (0)")
        else:
            print(f"   ⚠️ Datos de soporte/resistencia no disponibles")

        return puntuacion


    def analizar_volumen(self):
        """
        Analiza volumen de trading
        """
        if self.datos is None or len(self.datos) == 0:
            return 0

        ultimo = self.datos.iloc[-1]
        puntuacion = 0

        print(f"\n📊 ANÁLISIS DE VOLUMEN:")

        if (pd.notna(ultimo['Volumen_relativo']) and 
            pd.notna(ultimo['Retorno'])):

            vol_rel = float(ultimo['Volumen_relativo'])
            retorno = float(ultimo['Retorno'])

            print(f"   Volumen relativo: {vol_rel:.2f}x del promedio")

            if vol_rel > 1.5:
                if retorno > 0:
                    puntuacion += 10
                    print(f"   ✅ Volumen alto en subida (+10)")
                else:
                    puntuacion -= 10
                    print(f"   ⚠️  Volumen alto en bajada (-10)")
            else:
                print(f"   ➖ Volumen normal (0)")
        else:
            print(f"   ⚠️ Datos de volumen no disponibles")

        return puntuacion


    def generar_recomendacion(self, score):
        """
        Genera recomendación basada en puntuación total
        """
        print("\n" + "="*50)
        print(f"📊 PUNTUACIÓN TOTAL: {score}")
        print("="*50)

        if score >= 50:
            print("\n🟢 RECOMENDACIÓN: COMPRA FUERTE")
            print("   Confianza: ALTA")
            print("   Acción: Comprar con convicción")
        elif score >= 25:
            print("\n🟢 RECOMENDACIÓN: COMPRA")
            print("   Confianza: MODERADA")
            print("   Acción: Comprar")
        elif score >= 10:
            print("\n🟡 RECOMENDACIÓN: COMPRA LIGERA")
            print("   Confianza: BAJA")
            print("   Acción: Comprar parcialmente")
        elif score >= -10:
            print("\n🟡 RECOMENDACIÓN: MANTENER")
            print("   Confianza: NEUTRAL")
            print("   Acción: Esperar mejor oportunidad")
        elif score >= -25:
            print("\n🟠 RECOMENDACIÓN: VENTA LIGERA")
            print("   Confianza: BAJA")
            print("   Acción: Vender parcialmente")
        else:
            print("\n🔴 RECOMENDACIÓN: VENTA")
            print("   Confianza: ALTA")
            print("   Acción: Vender")


    def visualizar_analisis(self, guardar=True, tiempo_visualizacion=2):
        """
        Crea visualización del análisis y opcionalmente guarda la imagen
        La imagen se muestra durante 'tiempo_visualizacion' segundos y se cierra automáticamente
        
        Args:
            guardar (bool): Si True, guarda la imagen como archivo
            tiempo_visualizacion (int): Segundos que se muestra la imagen antes de cerrarse
        """
        if self.datos is None or len(self.datos) < 50:
            print("⚠️ No hay suficientes datos para visualizar")
            return

        try:
            # Activar modo interactivo
            plt.ion()
            
            # Crear figura con 3 subplots
            fig, axes = plt.subplots(3, 1, figsize=(12, 10))
            
            # Últimos 100 días o todos si hay menos
            n_dias = min(100, len(self.datos))
            ultimos_n = self.datos.tail(n_dias)
            
            # 1. Precio y medias móviles
            ax1 = axes[0]
            ax1.plot(ultimos_n.index, ultimos_n['Close'], 'b-', label='Precio', linewidth=2)
            
            if 'MA20' in ultimos_n.columns and pd.notna(ultimos_n['MA20'].iloc[-1]):
                ax1.plot(ultimos_n.index, ultimos_n['MA20'], 'g--', label='MA20', alpha=0.7)
            if 'MA50' in ultimos_n.columns and pd.notna(ultimos_n['MA50'].iloc[-1]):
                ax1.plot(ultimos_n.index, ultimos_n['MA50'], 'r--', label='MA50', alpha=0.7)
            
            ax1.set_title(f'{self.ticker} - Precio y Medias Móviles')
            ax1.set_ylabel('Precio ($)')
            ax1.legend()
            ax1.grid(True, alpha=0.3)
            
            # 2. RSI
            ax2 = axes[1]
            if 'RSI' in ultimos_n.columns and pd.notna(ultimos_n['RSI'].iloc[-1]):
                ax2.plot(ultimos_n.index, ultimos_n['RSI'], 'purple', linewidth=2)
                ax2.axhline(y=70, color='r', linestyle='--', alpha=0.5, label='Sobrecompra')
                ax2.axhline(y=30, color='g', linestyle='--', alpha=0.5, label='Sobrevendido')
                ax2.fill_between(ultimos_n.index, 30, 70, alpha=0.1, color='gray')
                ax2.set_title('RSI (14 días)')
                ax2.set_ylabel('RSI')
                ax2.set_ylim([0, 100])
                ax2.legend()
                ax2.grid(True, alpha=0.3)
            
            # 3. MACD
            ax3 = axes[2]
            if 'MACD' in ultimos_n.columns and pd.notna(ultimos_n['MACD'].iloc[-1]):
                ax3.plot(ultimos_n.index, ultimos_n['MACD'], 'b-', label='MACD', linewidth=2)
                ax3.plot(ultimos_n.index, ultimos_n['MACD_signal'], 'r-', label='Señal', linewidth=2)
                
                # Colores para histograma
                if 'MACD_hist' in ultimos_n.columns:
                    colors = ['g' if x > 0 else 'r' for x in ultimos_n['MACD_hist']]
                    ax3.bar(ultimos_n.index, ultimos_n['MACD_hist'], 
                            color=colors, alpha=0.5, label='Histograma')
                ax3.axhline(y=0, color='k', linestyle='-', alpha=0.3)
                ax3.set_title('MACD')
                ax3.set_ylabel('MACD')
                ax3.legend()
                ax3.grid(True, alpha=0.3)
            
            plt.xticks(rotation=45)
            plt.tight_layout()
            
            # Guardar imagen si se solicita
            if guardar:
                nombre_archivo = f"tecnico_{self.ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                plt.savefig(nombre_archivo, dpi=300, bbox_inches='tight')
                print(f"📸 GRAFICO GUARDADO: {nombre_archivo}")
                print(f"   Ruta completa: {os.path.abspath(nombre_archivo)}")
            
            # Mostrar la imagen y esperar el tiempo especificado
            print(f"   Mostrando gráfico durante {tiempo_visualizacion} segundos...")
            plt.draw()
            plt.pause(tiempo_visualizacion)
            
            # Cerrar la figura automáticamente
            plt.close(fig)
            print("   Gráfico cerrado automáticamente")
            
            # Desactivar modo interactivo
            plt.ioff()
            
        except Exception as e:
            print(f"⚠️ Error al generar visualizaciones: {e}")
            plt.ioff()  # Asegurar que se desactive el modo interactivo en caso de error


    def ejecutar_analisis_completo(self):
        """
        Ejecuta el análisis completo
        """
        print("\n" + "="*70)
        print(f"🔍 ANÁLISIS DE INVERSIÓN PARA {self.ticker}")
        print("="*70)

        # Descargar datos
        if not self.descargar_datos_recientes():
            return

        # Calcular métricas
        ultimo = self.calcular_metricas_tecnicas()
        
        if ultimo is None:
            print("❌ No se pudieron calcular los indicadores")
            return

        print(f"\n📈 ANÁLISIS DE INDICADORES")
        print("="*40)

        # Calcular puntuación total
        score = 0
        score += self.analizar_tendencia()
        score += self.analizar_momentum()
        score += self.analizar_bandas_bollinger()
        score += self.analizar_soporte_resistencia()
        score += self.analizar_volumen()

        # Generar recomendación
        self.generar_recomendacion(score)

        # Visualizar y guardar gráfico (se muestra 2 segundos y se cierra)
        print(f"\n📊 Generando gráficos...")
        self.visualizar_analisis(guardar=True, tiempo_visualizacion=2)


def main():
    """
    Función principal
    """
    print("="*80)
    print("🎯 ANALIZADOR DE DECISIONES DE INVERSIÓN - ¿COMPRAR O VENDER?")
    print("="*80)

    # Solicitar ticker
    ticker = input("\n🔍 Introduce el ticker de la acción (ej: AAPL, GOOGL, MSFT): ").upper()

    # Crear y ejecutar analizador
    analizador = AnalizadorDecisionInversion(ticker)
    analizador.ejecutar_analisis_completo()


if __name__ == "__main__":
    main()