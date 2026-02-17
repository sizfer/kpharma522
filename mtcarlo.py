import yfinance as yf
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from collections import Counter
import os
import warnings
warnings.filterwarnings('ignore')

class SimuladorPreciosAcciones:
    def __init__(self, ticker, años_historicos=5):
        """
        Inicializa el simulador con datos de una acción
        
        ticker: símbolo de la acción (ej: 'AAPL', 'GOOGL', 'MSFT')
        años_historicos: años de datos históricos para calcular probabilidades
        """
        self.ticker = ticker
        self.años_historicos = años_historicos
        self.datos = None
        self.prob_subida = None
        self.prob_bajada = None
        self.volatilidad = None
        self.retorno_medio = None
        
    def descargar_datos(self):
        """Descarga datos históricos de yfinance"""
        print(f"\n📊 Descargando datos de {self.ticker}...")
        
        fecha_fin = datetime.now()
        fecha_inicio = fecha_fin - timedelta(days=365*self.años_historicos)
        
        try:
            self.datos = yf.download(self.ticker, start=fecha_inicio, end=fecha_fin, progress=False)
            if self.datos.empty:
                raise ValueError("No se encontraron datos para este ticker")
            
            print(f"✅ Datos descargados: {len(self.datos)} días de trading")
            return True
            
        except Exception as e:
            print(f"❌ Error descargando datos: {e}")
            return False
    
    def calcular_probabilidades_historicas(self):
        """
        Calcula las probabilidades de subida/bajada basadas en el histórico
        """
        if self.datos is None:
            print("❌ Primero debes descargar los datos")
            return
        
        # Calcular retornos diarios
        self.datos['Retorno'] = self.datos['Close'].pct_change()
        self.datos['Retorno_Log'] = np.log(self.datos['Close']/self.datos['Close'].shift(1))
        
        # Eliminar NaN
        retornos = self.datos['Retorno'].dropna()
        
        # Calcular probabilidades de subida/bajada
        dias_subida = len(retornos[retornos > 0])
        dias_bajada = len(retornos[retornos < 0])
        dias_igual = len(retornos[retornos == 0])
        total_dias = len(retornos)
        
        self.prob_subida = dias_subida / total_dias if total_dias > 0 else 0
        self.prob_bajada = dias_bajada / total_dias if total_dias > 0 else 0
        self.prob_igual = dias_igual / total_dias if total_dias > 0 else 0
        
        # Calcular estadísticas importantes
        self.retorno_medio = retornos.mean()
        self.volatilidad = retornos.std()
        
        print(f"\n📈 Estadísticas históricas de {self.ticker}:")
        print(f"   Días de trading analizados: {total_dias}")
        print(f"   Probabilidad de subida: {self.prob_subida*100:.2f}%")
        print(f"   Probabilidad de bajada: {self.prob_bajada*100:.2f}%")
        print(f"   Probabilidad de sin cambio: {self.prob_igual*100:.2f}%")
        print(f"   Retorno medio diario: {self.retorno_medio*100:.4f}%")
        print(f"   Volatilidad diaria: {self.volatilidad*100:.2f}%")
        
        # Mostrar rachas históricas
        self.analizar_rachas_historicas_detallado(retornos)
        
        # Analizar probabilidades condicionales después de rachas
        self.analizar_probabilidades_condicionales(retornos)
    
    def analizar_rachas_historicas_detallado(self, retornos):
        """
        Analiza las rachas de subidas y bajadas en el histórico de forma detallada
        """
        rachas_subida = []
        rachas_bajada = []
        racha_actual = 0
        tipo_racha = None  # 'subida' o 'bajada'
        fecha_inicio_racha = None
        fechas_rachas = []
        
        for i, retorno in enumerate(retornos):
            if retorno > 0:
                if tipo_racha == 'subida':
                    racha_actual += 1
                else:
                    if tipo_racha == 'bajada' and racha_actual > 0:
                        rachas_bajada.append(racha_actual)
                        fechas_rachas.append((fecha_inicio_racha, i-1, 'bajada', racha_actual))
                    racha_actual = 1
                    tipo_racha = 'subida'
                    fecha_inicio_racha = i
            elif retorno < 0:
                if tipo_racha == 'bajada':
                    racha_actual += 1
                else:
                    if tipo_racha == 'subida' and racha_actual > 0:
                        rachas_subida.append(racha_actual)
                        fechas_rachas.append((fecha_inicio_racha, i-1, 'subida', racha_actual))
                    racha_actual = 1
                    tipo_racha = 'bajada'
                    fecha_inicio_racha = i
        
        # Añadir última racha
        if tipo_racha == 'subida' and racha_actual > 0:
            rachas_subida.append(racha_actual)
            fechas_rachas.append((fecha_inicio_racha, len(retornos)-1, 'subida', racha_actual))
        elif tipo_racha == 'bajada' and racha_actual > 0:
            rachas_bajada.append(racha_actual)
            fechas_rachas.append((fecha_inicio_racha, len(retornos)-1, 'bajada', racha_actual))
        
        print(f"\n📊 ANÁLISIS DETALLADO DE RACHAS HISTÓRICAS:")
        print(f"   {'='*50}")
        
        # Estadísticas de rachas de subida
        if rachas_subida:
            print(f"\n   📈 RACHAS DE SUBIDA:")
            print(f"      Total de rachas: {len(rachas_subida)}")
            print(f"      Máxima racha: {max(rachas_subida)} días")
            print(f"      Mínima racha: {min(rachas_subida)} días")
            print(f"      Media de rachas: {np.mean(rachas_subida):.2f} días")
            print(f"      Mediana de rachas: {np.median(rachas_subida):.0f} días")
            
            # Distribución de rachas de subida
            contador_subida = Counter(rachas_subida)
            print(f"\n      Distribución de rachas de subida:")
            for longitud in sorted(contador_subida.keys()):
                print(f"         {longitud} días: {contador_subida[longitud]} veces")
        else:
            print(f"\n   📈 No hubo rachas de subida")
        
        # Estadísticas de rachas de bajada
        if rachas_bajada:
            print(f"\n   📉 RACHAS DE BAJADA:")
            print(f"      Total de rachas: {len(rachas_bajada)}")
            print(f"      Máxima racha: {max(rachas_bajada)} días")
            print(f"      Mínima racha: {min(rachas_bajada)} días")
            print(f"      Media de rachas: {np.mean(rachas_bajada):.2f} días")
            print(f"      Mediana de rachas: {np.median(rachas_bajada):.0f} días")
            
            # Distribución de rachas de bajada
            contador_bajada = Counter(rachas_bajada)
            print(f"\n      Distribución de rachas de bajada:")
            for longitud in sorted(contador_bajada.keys()):
                print(f"         {longitud} días: {contador_bajada[longitud]} veces")
        else:
            print(f"\n   📉 No hubo rachas de bajada")
        
        # Mostrar las rachas más largas
        print(f"\n   🏆 TOP 5 RACHAS MÁS LARGAS:")
        todas_rachas = [(longitud, 'subida') for longitud in rachas_subida] + [(longitud, 'bajada') for longitud in rachas_bajada]
        todas_rachas.sort(reverse=True)
        
        for i, (longitud, tipo) in enumerate(todas_rachas[:5]):
            emoji = '📈' if tipo == 'subida' else '📉'
            print(f"      {i+1}. {emoji} {longitud} días de {tipo}")
    
    def analizar_probabilidades_condicionales(self, retornos):
        """
        Analiza la probabilidad de que después de una racha de n días,
        el día n+1 continúe la misma tendencia
        """
        print(f"\n🎲 PROBABILIDADES CONDICIONALES (Después de una racha de n días):")
        print(f"   {'='*60}")
        
        # Máxima racha a analizar
        max_racha_analizar = 10
        
        resultados_condicionales = {}
        
        for n in range(1, max_racha_analizar + 1):
            continuaciones_subida = 0
            total_rachas_subida = 0
            continuaciones_bajada = 0
            total_rachas_bajada = 0
            
            i = n
            while i < len(retornos):
                # Verificar si hay una racha de n días de subida
                if i >= n:
                    es_racha_subida = all(retornos[i-j] > 0 for j in range(1, n+1))
                    if es_racha_subida:
                        total_rachas_subida += 1
                        # Verificar el día siguiente
                        if i + 1 < len(retornos):
                            if retornos[i+1] > 0:
                                continuaciones_subida += 1
                
                # Verificar si hay una racha de n días de bajada
                if i >= n:
                    es_racha_bajada = all(retornos[i-j] < 0 for j in range(1, n+1))
                    if es_racha_bajada:
                        total_rachas_bajada += 1
                        # Verificar el día siguiente
                        if i + 1 < len(retornos):
                            if retornos[i+1] < 0:
                                continuaciones_bajada += 1
                
                i += 1
            
            # Calcular probabilidades
            prob_continuacion_subida = (continuaciones_subida / total_rachas_subida * 100) if total_rachas_subida > 0 else 0
            prob_continuacion_bajada = (continuaciones_bajada / total_rachas_bajada * 100) if total_rachas_bajada > 0 else 0
            
            resultados_condicionales[n] = {
                'subida': prob_continuacion_subida,
                'bajada': prob_continuacion_bajada,
                'total_subida': total_rachas_subida,
                'total_bajada': total_rachas_bajada
            }
            
            if total_rachas_subida > 0 or total_rachas_bajada > 0:
                print(f"\n   📊 Después de {n} días de racha:")
                if total_rachas_subida > 0:
                    print(f"      📈 Subida: {prob_continuacion_subida:.1f}% de continuar ({continuaciones_subida}/{total_rachas_subida} veces)")
                if total_rachas_bajada > 0:
                    print(f"      📉 Bajada: {prob_continuacion_bajada:.1f}% de continuar ({continuaciones_bajada}/{total_rachas_bajada} veces)")
        
        # Visualizar probabilidades condicionales
        self.visualizar_probabilidades_condicionales(resultados_condicionales)
        
        return resultados_condicionales
    
    def visualizar_probabilidades_condicionales(self, resultados, guardar=True, tiempo_visualizacion=2):
        """
        Visualiza las probabilidades condicionales y opcionalmente guarda la imagen
        La imagen se muestra durante 'tiempo_visualizacion' segundos y se cierra automáticamente
        """
        # Activar modo interactivo
        plt.ion()
        
        fig, ax = plt.subplots(figsize=(12, 6))
        
        n_values = list(resultados.keys())
        prob_subida = [resultados[n]['subida'] for n in n_values]
        prob_bajada = [resultados[n]['bajada'] for n in n_values]
        
        x = np.arange(len(n_values))
        width = 0.35
        
        ax.bar(x - width/2, prob_subida, width, label='Continuar subida', color='green', alpha=0.7)
        ax.bar(x + width/2, prob_bajada, width, label='Continuar bajada', color='red', alpha=0.7)
        
        ax.set_xlabel('Longitud de la racha (n días)')
        ax.set_ylabel('Probabilidad de continuación (%)')
        ax.set_title(f'{self.ticker} - Probabilidad de continuar la tendencia después de n días')
        ax.set_xticks(x)
        ax.set_xticklabels(n_values)
        ax.legend()
        ax.grid(True, alpha=0.3)
        ax.set_ylim([0, 100])
        
        # Añadir línea de probabilidad base
        ax.axhline(y=self.prob_subida*100, color='green', linestyle='--', alpha=0.5, label=f'Prob base subida ({self.prob_subida*100:.1f}%)')
        ax.axhline(y=self.prob_bajada*100, color='red', linestyle='--', alpha=0.5, label=f'Prob base bajada ({self.prob_bajada*100:.1f}%)')
        
        plt.tight_layout()
        
        # Guardar imagen si se solicita
        if guardar:
            nombre_archivo = f"mc_prob_cond_{self.ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            plt.savefig(nombre_archivo, dpi=300, bbox_inches='tight')
            print(f"📸 Gráfico guardado: {nombre_archivo}")
        
        # Mostrar la imagen y esperar el tiempo especificado
        print(f"   Mostrando gráfico de probabilidades condicionales durante {tiempo_visualizacion} segundos...")
        plt.draw()
        plt.pause(tiempo_visualizacion)
        
        # Cerrar la figura automáticamente
        plt.close(fig)
        print("   Gráfico cerrado automáticamente")
        
        # Desactivar modo interactivo
        plt.ioff()
    
    def simular_precios_futuros(self, años_prediccion=1, num_simulaciones=1000):
        """
        Simula precios futuros usando las probabilidades históricas
        """
        if self.datos is None:
            print("❌ Primero debes descargar los datos")
            return None, None, None, None
        
        # Calcular días de trading por año (aproximadamente 252)
        dias_por_año = 252
        dias_totales = int(años_prediccion * dias_por_año)
        
        # Último precio conocido
        precio_actual = float(self.datos['Close'].iloc[-1])
        fecha_actual = self.datos.index[-1]
        
        print(f"\n🎲 Simulando {num_simulaciones} escenarios para {años_prediccion} años...")
        print(f"   Precio actual: ${precio_actual:.2f}")
        print(f"   Días a simular: {dias_totales}")
        
        # Matriz para almacenar todas las simulaciones
        simulaciones = np.zeros((num_simulaciones, dias_totales + 1))
        simulaciones[:, 0] = precio_actual
        
        # Estadísticas de retornos para la simulación
        retornos_historicos = self.datos['Retorno_Log'].dropna().values
        
        # Verificar que tenemos datos suficientes
        if len(retornos_historicos) == 0:
            print("❌ No hay suficientes datos históricos para simular")
            return None, None, None, None
        
        for i in range(num_simulaciones):
            for d in range(1, dias_totales + 1):
                # Decidir si sube o baja según probabilidades históricas
                rand = np.random.random()
                
                if rand < self.prob_subida:
                    # Usar un retorno positivo aleatorio del histórico
                    retornos_positivos = retornos_historicos[retornos_historicos > 0]
                    if len(retornos_positivos) > 0:
                        retorno = np.random.choice(retornos_positivos)
                    else:
                        retorno = self.retorno_medio + np.random.randn() * self.volatilidad
                
                elif rand < self.prob_subida + self.prob_bajada:
                    # Usar un retorno negativo aleatorio del histórico
                    retornos_negativos = retornos_historicos[retornos_historicos < 0]
                    if len(retornos_negativos) > 0:
                        retorno = np.random.choice(retornos_negativos)
                    else:
                        retorno = self.retorno_medio - abs(np.random.randn() * self.volatilidad)
                else:
                    # Sin cambio
                    retorno = 0
                
                # Actualizar precio
                simulaciones[i, d] = simulaciones[i, d-1] * np.exp(retorno)
        
        return simulaciones, dias_totales, precio_actual, fecha_actual
    
    def analizar_rachas_en_simulaciones(self, simulaciones, n):
        """
        Analiza cuántas veces hay rachas de n días seguidos de ganancia o pérdida
        en las simulaciones
        """
        if simulaciones is None:
            print("❌ No hay simulaciones para analizar")
            return None
            
        num_simulaciones = simulaciones.shape[0]
        dias = simulaciones.shape[1]
        
        # Contadores para rachas de exactamente n días
        rachas_n_ganancia = 0
        rachas_n_perdida = 0
        
        # Contadores para rachas de más de n días
        rachas_mas_n_ganancia = 0
        rachas_mas_n_perdida = 0
        
        # Distribución de todas las rachas
        todas_rachas_ganancia = []
        todas_rachas_perdida = []
        
        # Análisis de probabilidades condicionales en simulaciones
        prob_condicionales_simulaciones = self.analizar_probabilidades_condicionales_simulaciones(simulaciones)
        
        for i in range(num_simulaciones):
            racha_actual = 0
            tendencia_actual = None  # 'ganancia' o 'perdida'
            
            for d in range(1, dias):
                if simulaciones[i, d] > simulaciones[i, d-1]:  # Ganancia
                    if tendencia_actual == 'ganancia':
                        racha_actual += 1
                    else:
                        # Guardar racha anterior si existía
                        if tendencia_actual == 'perdida' and racha_actual > 0:
                            todas_rachas_perdida.append(racha_actual)
                            if racha_actual == n:
                                rachas_n_perdida += 1
                            elif racha_actual > n:
                                rachas_mas_n_perdida += 1
                        
                        racha_actual = 1
                        tendencia_actual = 'ganancia'
                
                elif simulaciones[i, d] < simulaciones[i, d-1]:  # Pérdida
                    if tendencia_actual == 'perdida':
                        racha_actual += 1
                    else:
                        # Guardar racha anterior si existía
                        if tendencia_actual == 'ganancia' and racha_actual > 0:
                            todas_rachas_ganancia.append(racha_actual)
                            if racha_actual == n:
                                rachas_n_ganancia += 1
                            elif racha_actual > n:
                                rachas_mas_n_ganancia += 1
                        
                        racha_actual = 1
                        tendencia_actual = 'perdida'
            
            # Guardar última racha
            if tendencia_actual == 'ganancia' and racha_actual > 0:
                todas_rachas_ganancia.append(racha_actual)
                if racha_actual == n:
                    rachas_n_ganancia += 1
                elif racha_actual > n:
                    rachas_mas_n_ganancia += 1
            elif tendencia_actual == 'perdida' and racha_actual > 0:
                todas_rachas_perdida.append(racha_actual)
                if racha_actual == n:
                    rachas_n_perdida += 1
                elif racha_actual > n:
                    rachas_mas_n_perdida += 1
        
        # Calcular total de rachas de exactamente n días
        rachas_n_ganancia_total = rachas_n_ganancia
        rachas_n_perdida_total = rachas_n_perdida
        
        # Calcular promedios por simulación
        promedio_rachas_n_ganancia = rachas_n_ganancia_total / num_simulaciones if num_simulaciones > 0 else 0
        promedio_rachas_n_perdida = rachas_n_perdida_total / num_simulaciones if num_simulaciones > 0 else 0
        
        print(f"\n🎲 ANÁLISIS DE RACHAS DE EXACTAMENTE {n} DÍAS EN SIMULACIONES:")
        print(f"   {'='*60}")
        print(f"   Total de simulaciones analizadas: {num_simulaciones}")
        
        print(f"\n   📈 RACHAS DE GANANCIA:")
        print(f"      Total de rachas de exactamente {n} días: {rachas_n_ganancia_total}")
        print(f"      Promedio por simulación: {promedio_rachas_n_ganancia:.2f}")
        print(f"      Total de rachas de más de {n} días: {rachas_mas_n_ganancia}")
        
        print(f"\n   📉 RACHAS DE PÉRDIDA:")
        print(f"      Total de rachas de exactamente {n} días: {rachas_n_perdida_total}")
        print(f"      Promedio por simulación: {promedio_rachas_n_perdida:.2f}")
        print(f"      Total de rachas de más de {n} días: {rachas_mas_n_perdida}")
        
        # Análisis de probabilidades
        if todas_rachas_ganancia or todas_rachas_perdida:
            prob_al_menos_una_ganancia = (len([1 for r in todas_rachas_ganancia if r >= n]) / num_simulaciones) * 100 if todas_rachas_ganancia else 0
            prob_al_menos_una_perdida = (len([1 for r in todas_rachas_perdida if r >= n]) / num_simulaciones) * 100 if todas_rachas_perdida else 0
        else:
            prob_al_menos_una_ganancia = 0
            prob_al_menos_una_perdida = 0
        
        print(f"\n   📊 PROBABILIDADES:")
        print(f"      Probabilidad de tener al menos una racha de {n}+ días de ganancia: {prob_al_menos_una_ganancia:.1f}%")
        print(f"      Probabilidad de tener al menos una racha de {n}+ días de pérdida: {prob_al_menos_una_perdida:.1f}%")
        
        # Distribución de rachas largas
        print(f"\n   📊 DISTRIBUCIÓN DE RACHAS LARGAS (TODAS LAS SIMULACIONES):")
        if todas_rachas_ganancia:
            print(f"      Rachas de ganancia - Máxima: {max(todas_rachas_ganancia)} días, Media: {np.mean(todas_rachas_ganancia):.2f} días")
        if todas_rachas_perdida:
            print(f"      Rachas de pérdida - Máxima: {max(todas_rachas_perdida)} días, Media: {np.mean(todas_rachas_perdida):.2f} días")
        
        return {
            'rachas_n_ganancia': rachas_n_ganancia_total,
            'rachas_n_perdida': rachas_n_perdida_total,
            'promedio_ganancia': promedio_rachas_n_ganancia,
            'promedio_perdida': promedio_rachas_n_perdida,
            'prob_ganancia': prob_al_menos_una_ganancia,
            'prob_perdida': prob_al_menos_una_perdida,
            'max_ganancia': max(todas_rachas_ganancia) if todas_rachas_ganancia else 0,
            'max_perdida': max(todas_rachas_perdida) if todas_rachas_perdida else 0,
            'prob_condicionales': prob_condicionales_simulaciones
        }
    
    def analizar_probabilidades_condicionales_simulaciones(self, simulaciones):
        """
        Analiza probabilidades condicionales en las simulaciones
        """
        print(f"\n🎲 PROBABILIDADES CONDICIONALES EN SIMULACIONES:")
        print(f"   {'='*60}")
        
        num_simulaciones = simulaciones.shape[0]
        dias = simulaciones.shape[1]
        max_racha_analizar = min(10, dias // 10)  # No analizar rachas demasiado largas
        
        resultados = {}
        
        for n in range(1, max_racha_analizar + 1):
            total_continuaciones_ganancia = 0
            total_rachas_ganancia = 0
            total_continuaciones_perdida = 0
            total_rachas_perdida = 0
            
            for i in range(num_simulaciones):
                for d in range(n, dias - 1):
                    # Verificar racha de n días de ganancia
                    es_racha_ganancia = all(simulaciones[i, d-j] > simulaciones[i, d-j-1] for j in range(n))
                    if es_racha_ganancia:
                        total_rachas_ganancia += 1
                        if simulaciones[i, d+1] > simulaciones[i, d]:
                            total_continuaciones_ganancia += 1
                    
                    # Verificar racha de n días de pérdida
                    es_racha_perdida = all(simulaciones[i, d-j] < simulaciones[i, d-j-1] for j in range(n))
                    if es_racha_perdida:
                        total_rachas_perdida += 1
                        if simulaciones[i, d+1] < simulaciones[i, d]:
                            total_continuaciones_perdida += 1
            
            prob_continuacion_ganancia = (total_continuaciones_ganancia / total_rachas_ganancia * 100) if total_rachas_ganancia > 0 else 0
            prob_continuacion_perdida = (total_continuaciones_perdida / total_rachas_perdida * 100) if total_rachas_perdida > 0 else 0
            
            resultados[n] = {
                'ganancia': prob_continuacion_ganancia,
                'perdida': prob_continuacion_perdida
            }
            
            if total_rachas_ganancia > 0 or total_rachas_perdida > 0:
                print(f"\n   📊 Después de {n} días de racha (simulaciones):")
                if total_rachas_ganancia > 0:
                    print(f"      📈 Ganancia: {prob_continuacion_ganancia:.1f}% de continuar")
                if total_rachas_perdida > 0:
                    print(f"      📉 Pérdida: {prob_continuacion_perdida:.1f}% de continuar")
        
        return resultados
    
    def analizar_resultados(self, simulaciones, dias_totales, precio_actual, fecha_actual):
        """
        Analiza los resultados de las simulaciones
        """
        if simulaciones is None:
            print("❌ No hay simulaciones para analizar")
            return None
            
        # Precios finales de todas las simulaciones
        precios_finales = simulaciones[:, -1]
        
        # Estadísticas
        precio_medio = np.mean(precios_finales)
        precio_mediana = np.median(precios_finales)
        precio_min = np.min(precios_finales)
        precio_max = np.max(precios_finales)
        
        percentil_5 = np.percentile(precios_finales, 5)
        percentil_95 = np.percentile(precios_finales, 95)
        
        # Probabilidad de ganancia/pérdida
        prob_ganancia = np.mean(precios_finales > precio_actual) * 100
        prob_perdida = np.mean(precios_finales < precio_actual) * 100
        
        # Retorno esperado
        retorno_esperado = (precio_medio / precio_actual - 1) * 100
        retorno_anualizado = ((precio_medio / precio_actual) ** (1/(dias_totales/252)) - 1) * 100 if dias_totales > 0 else 0
        
        print(f"\n📊 RESULTADOS DE LA SIMULACIÓN")
        print(f"   {'='*40}")
        print(f"   Precio actual: ${precio_actual:.2f}")
        print(f"   Precio medio esperado: ${precio_medio:.2f}")
        print(f"   Precio mediana: ${precio_mediana:.2f}")
        print(f"   Rango de precios: ${precio_min:.2f} - ${precio_max:.2f}")
        print(f"   Intervalo de confianza 90%: ${percentil_5:.2f} - ${percentil_95:.2f}")
        print(f"   Probabilidad de ganancia: {prob_ganancia:.1f}%")
        print(f"   Probabilidad de pérdida: {prob_perdida:.1f}%")
        print(f"   Retorno total esperado: {retorno_esperado:.2f}%")
        print(f"   Retorno anualizado esperado: {retorno_anualizado:.2f}%")
        
        return {
            'precio_actual': precio_actual,
            'precio_medio': precio_medio,
            'precio_mediana': precio_mediana,
            'percentil_5': percentil_5,
            'percentil_95': percentil_95,
            'prob_ganancia': prob_ganancia,
            'retorno_anualizado': retorno_anualizado
        }
    
    def visualizar_simulaciones(self, simulaciones, dias_totales, precio_actual, fecha_actual, num_simulaciones_mostrar=100, guardar=True, tiempo_visualizacion=2):
        """
        Visualiza las simulaciones y opcionalmente guarda la imagen
        La imagen se muestra durante 'tiempo_visualizacion' segundos y se cierra automáticamente
        """
        if simulaciones is None:
            print("❌ No hay simulaciones para visualizar")
            return
        
        # Activar modo interactivo
        plt.ion()
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        
        # 1. Líneas de simulación
        ax1 = axes[0, 0]
        for i in range(min(num_simulaciones_mostrar, simulaciones.shape[0])):
            ax1.plot(simulaciones[i], alpha=0.3, linewidth=0.5)
        ax1.axhline(y=precio_actual, color='red', linestyle='--', label='Precio actual')
        ax1.set_title(f'{self.ticker} - Simulaciones de precios ({num_simulaciones_mostrar} escenarios)')
        ax1.set_xlabel('Días')
        ax1.set_ylabel('Precio ($)')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # 2. Histograma de precios finales
        ax2 = axes[0, 1]
        precios_finales = simulaciones[:, -1]
        ax2.hist(precios_finales, bins=50, alpha=0.7, color='skyblue', edgecolor='black')
        ax2.axvline(x=precio_actual, color='red', linestyle='--', label='Precio actual')
        ax2.axvline(x=np.mean(precios_finales), color='green', linestyle='--', label='Media')
        ax2.set_title('Distribución de precios finales')
        ax2.set_xlabel('Precio ($)')
        ax2.set_ylabel('Frecuencia')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        
        # 3. Box plot de precios finales
        ax3 = axes[1, 0]
        ax3.boxplot(precios_finales, vert=False)
        ax3.axvline(x=precio_actual, color='red', linestyle='--', label='Precio actual')
        ax3.set_title('Box Plot - Precios finales')
        ax3.set_xlabel('Precio ($)')
        ax3.legend()
        ax3.grid(True, alpha=0.3)
        
        # 4. Probabilidad acumulada
        ax4 = axes[1, 1]
        sorted_prices = np.sort(precios_finales)
        cumulative = np.arange(1, len(sorted_prices) + 1) / len(sorted_prices)
        ax4.plot(sorted_prices, cumulative, 'b-', linewidth=2)
        ax4.axhline(y=0.5, color='gray', linestyle='--', alpha=0.5, label='Mediana')
        ax4.axvline(x=precio_actual, color='red', linestyle='--', label='Precio actual')
        ax4.set_title('Probabilidad acumulada de precios finales')
        ax4.set_xlabel('Precio ($)')
        ax4.set_ylabel('Probabilidad acumulada')
        ax4.legend()
        ax4.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        # Guardar imagen si se solicita
        if guardar:
            nombre_archivo = f"mc_simulaciones_{self.ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            plt.savefig(nombre_archivo, dpi=300, bbox_inches='tight')
            print(f"📸 GRAFICO GUARDADO: {nombre_archivo}")
            print(f"   Ruta completa: {os.path.abspath(nombre_archivo)}")
        
        # Mostrar la imagen y esperar el tiempo especificado
        print(f"   Mostrando gráfico de simulaciones durante {tiempo_visualizacion} segundos...")
        plt.draw()
        plt.pause(tiempo_visualizacion)
        
        # Cerrar la figura automáticamente
        plt.close(fig)
        print("   Gráfico cerrado automáticamente")
        
        # Gráfico adicional: Comparación histórico vs simulación
        fig2, ax = plt.subplots(figsize=(12, 6))
        
        # Datos históricos recientes
        datos_recientes = self.datos.tail(252)  # Último año
        ax.plot(datos_recientes.index, datos_recientes['Close'], 'b-', linewidth=2, label='Histórico')
        
        # Proyección futura (media de simulaciones)
        fechas_futuras = pd.date_range(start=fecha_actual, periods=dias_totales+1, freq='B')
        media_simulaciones = np.mean(simulaciones, axis=0)
        std_simulaciones = np.std(simulaciones, axis=0)
        
        ax.plot(fechas_futuras, media_simulaciones, 'r-', linewidth=2, label='Proyección (media)')
        ax.fill_between(fechas_futuras, 
                        media_simulaciones - std_simulaciones,
                        media_simulaciones + std_simulaciones,
                        color='red', alpha=0.2, label='±1 Desviación')
        
        ax.set_title(f'{self.ticker} - Histórico y proyección')
        ax.set_xlabel('Fecha')
        ax.set_ylabel('Precio ($)')
        ax.legend()
        ax.grid(True, alpha=0.3)
        plt.xticks(rotation=45)
        plt.tight_layout()
        
        # Guardar imagen adicional si se solicita
        if guardar:
            nombre_archivo2 = f"mc_proyeccion_{self.ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            plt.savefig(nombre_archivo2, dpi=300, bbox_inches='tight')
            print(f"📸 GRAFICO GUARDADO: {nombre_archivo2}")
        
        # Mostrar la segunda imagen y esperar
        print(f"   Mostrando gráfico de proyección durante {tiempo_visualizacion} segundos...")
        plt.draw()
        plt.pause(tiempo_visualizacion)
        
        # Cerrar la segunda figura
        plt.close(fig2)
        print("   Gráfico cerrado automáticamente")
        
        # Desactivar modo interactivo
        plt.ioff()
    
    def visualizar_rachas(self, rachas_historicas_ganancia, rachas_historicas_perdida, resultados_rachas, n, guardar=True, tiempo_visualizacion=2):
        """
        Visualiza la distribución de rachas y opcionalmente guarda la imagen
        La imagen se muestra durante 'tiempo_visualizacion' segundos y se cierra automáticamente
        """
        if resultados_rachas is None:
            print("❌ No hay datos de rachas para visualizar")
            return
        
        # Activar modo interactivo
        plt.ion()
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        
        # 1. Histograma de rachas históricas
        ax1 = axes[0, 0]
        if rachas_historicas_ganancia:
            ax1.hist(rachas_historicas_ganancia, bins=20, alpha=0.7, color='green', label='Ganancias', edgecolor='black')
        if rachas_historicas_perdida:
            ax1.hist(rachas_historicas_perdida, bins=20, alpha=0.7, color='red', label='Pérdidas', edgecolor='black')
        ax1.set_title('Distribución de rachas históricas')
        ax1.set_xlabel('Longitud de racha (días)')
        ax1.set_ylabel('Frecuencia')
        ax1.legend()
        ax1.grid(True, alpha=0.3)
        
        # 2. Comparación de promedios
        ax2 = axes[0, 1]
        categorias = ['Ganancias', 'Pérdidas']
        promedios = [resultados_rachas['promedio_ganancia'], resultados_rachas['promedio_perdida']]
        colores = ['green', 'red']
        ax2.bar(categorias, promedios, color=colores, alpha=0.7)
        ax2.set_title(f'Promedio de rachas de exactamente {n} días por simulación')
        ax2.set_ylabel('Número de rachas')
        ax2.grid(True, alpha=0.3)
        
        # Añadir valores en las barras
        for i, v in enumerate(promedios):
            ax2.text(i, v + 0.01, f'{v:.2f}', ha='center', va='bottom')
        
        # 3. Probabilidades
        ax3 = axes[1, 0]
        prob_categorias = ['Ganancia', 'Pérdida']
        probabilidades = [resultados_rachas['prob_ganancia'], resultados_rachas['prob_perdida']]
        ax3.bar(prob_categorias, probabilidades, color=['green', 'red'], alpha=0.7)
        ax3.set_title(f'Probabilidad de tener racha de {n}+ días')
        ax3.set_ylabel('Probabilidad (%)')
        ax3.set_ylim([0, 100])
        ax3.grid(True, alpha=0.3)
        
        # Añadir valores en las barras
        for i, v in enumerate(probabilidades):
            ax3.text(i, v + 1, f'{v:.1f}%', ha='center', va='bottom')
        
        # 4. Máximas rachas
        ax4 = axes[1, 1]
        max_categorias = ['Ganancias', 'Pérdidas']
        maximos = [resultados_rachas['max_ganancia'], resultados_rachas['max_perdida']]
        ax4.bar(max_categorias, maximos, color=['green', 'red'], alpha=0.7)
        ax4.set_title('Máximas rachas en simulaciones')
        ax4.set_ylabel('Días')
        ax4.grid(True, alpha=0.3)
        
        # Añadir valores en las barras
        for i, v in enumerate(maximos):
            ax4.text(i, v + 1, f'{v} días', ha='center', va='bottom')
        
        plt.tight_layout()
        
        # Guardar imagen si se solicita
        if guardar:
            nombre_archivo = f"mc_rachas_{self.ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            plt.savefig(nombre_archivo, dpi=300, bbox_inches='tight')
            print(f"📸 GRAFICO GUARDADO: {nombre_archivo}")
        
        # Mostrar la imagen y esperar el tiempo especificado
        print(f"   Mostrando gráfico de rachas durante {tiempo_visualizacion} segundos...")
        plt.draw()
        plt.pause(tiempo_visualizacion)
        
        # Cerrar la figura automáticamente
        plt.close(fig)
        print("   Gráfico cerrado automáticamente")
        
        # Desactivar modo interactivo
        plt.ioff()

def main():
    """Función principal del programa"""
    print("="*70)
    print("📈 SIMULADOR DE PRECIOS DE ACCIONES CON ANÁLISIS DE RACHAS")
    print("="*70)
    
    # Solicitar datos al usuario
    ticker = input("\n🔍 Introduce el ticker de la acción (ej: AAPL, GOOGL, MSFT): ").upper()
    
    try:
        años_historicos = int(input("📅 ¿Cuántos años de datos históricos quieres analizar? (recomendado: 5): "))
        años_prediccion = float(input("🔮 ¿Cuántos años quieres predecir? (ej: 1, 2, 5): "))
        num_simulaciones = int(input("🎲 ¿Cuántas simulaciones quieres realizar? (recomendado: 1000): "))
        n_rachas = int(input("📊 ¿De cuántos días quieres analizar las rachas? (ej: 5, 10, 15): "))
    except ValueError:
        print("❌ Por favor, introduce números válidos")
        return
    
    # Crear simulador
    simulador = SimuladorPreciosAcciones(ticker, años_historicos)
    
    # Descargar datos
    if not simulador.descargar_datos():
        return
    
    # Calcular probabilidades históricas
    simulador.calcular_probabilidades_historicas()
    
    # Realizar simulaciones
    simulaciones, dias_totales, precio_actual, fecha_actual = simulador.simular_precios_futuros(
        años_prediccion, num_simulaciones
    )
    
    if simulaciones is not None:
        # Analizar resultados generales
        resultados = simulador.analizar_resultados(simulaciones, dias_totales, precio_actual, fecha_actual)
        
        # Analizar rachas en simulaciones
        resultados_rachas = simulador.analizar_rachas_en_simulaciones(simulaciones, n_rachas)
        
        if resultados_rachas:
            # Visualizar
            print("\n📊 Generando visualizaciones...")
            
            # Obtener rachas históricas para visualización
            retornos = simulador.datos['Retorno'].dropna()
            rachas_historicas_ganancia = []
            rachas_historicas_perdida = []
            racha_actual = 0
            tipo_racha = None
            
            for retorno in retornos:
                if retorno > 0:
                    if tipo_racha == 'ganancia':
                        racha_actual += 1
                    else:
                        if tipo_racha == 'perdida' and racha_actual > 0:
                            rachas_historicas_perdida.append(racha_actual)
                        racha_actual = 1
                        tipo_racha = 'ganancia'
                elif retorno < 0:
                    if tipo_racha == 'perdida':
                        racha_actual += 1
                    else:
                        if tipo_racha == 'ganancia' and racha_actual > 0:
                            rachas_historicas_ganancia.append(racha_actual)
                        racha_actual = 1
                        tipo_racha = 'perdida'
            
            # Añadir última racha
            if tipo_racha == 'ganancia' and racha_actual > 0:
                rachas_historicas_ganancia.append(racha_actual)
            elif tipo_racha == 'perdida' and racha_actual > 0:
                rachas_historicas_perdida.append(racha_actual)
            
            simulador.visualizar_rachas(rachas_historicas_ganancia, rachas_historicas_perdida, resultados_rachas, n_rachas, guardar=True, tiempo_visualizacion=2)
            
            # Visualizar simulaciones generales
            simulador.visualizar_simulaciones(simulaciones, dias_totales, precio_actual, fecha_actual, guardar=True, tiempo_visualizacion=2)
        else:
            print("❌ No se pudieron analizar las rachas")
    else:
        print("❌ No se pudieron realizar las simulaciones")

if __name__ == "__main__":
    main()