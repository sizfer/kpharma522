import random
import matplotlib.pyplot as plt
from collections import Counter
import matplotlib.animation as animation
import numpy as np

def simular_lanzamiento():
    """Simula lanzamiento: Cara 49%, Cruz 49%, Ridge 2%"""
    r = random.random()
    if r < 0.49:
        return "Cara"
    elif r < 0.98:
        return "Cruz"
    else:
        return "Ridge"


def encontrar_rachas(resultados, valor):
    """Encuentra todas las rachas de un valor dado"""
    rachas = []
    actual = 0
    for res in resultados:
        if res == valor:
            actual += 1
        else:
            if actual > 0:
                rachas.append(actual)
            actual = 0
    if actual > 0:
        rachas.append(actual)
    return rachas


def experimento_moneda_velas(n, m, intervalo_ms=60):
    """
    Simulación animada con gráfico tipo velas:
    - Arriba: diferencia neta Cara - Cruz (vela verde ↑ / roja ↓)
    - Abajo: secuencia completa de lanzamientos
    """
    print(f"\n=== SIMULACIÓN ANIMADA — {n} lanzamientos ===")
    print("  Cara 49% | Cruz 49% | Ridge 2%")
    print(f"  Detectando rachas > {m}\n")

    fig = plt.figure(figsize=(14, 9))
    gs = fig.add_gridspec(2, 1, height_ratios=[2, 3])

    ax_velas = fig.add_subplot(gs[0])
    ax_sec = fig.add_subplot(gs[1], sharex=ax_velas)

    # ─── Gráfico superior: vela acumulativa Cara vs Cruz ───────────────
    ax_velas.set_title("Diferencia neta: Cara (↑ verde) – Cruz (↓ rojo)   (Ridge no afecta esta vista)", fontsize=13)
    ax_velas.set_ylabel("Cara − Cruz")
    ax_velas.axhline(0, color='gray', lw=0.8, ls='--', alpha=0.5)
    ax_velas.grid(True, axis='y', alpha=0.3, ls=':')

    # Una sola barra (se mueve y cambia altura/color)
    barra_vela, = ax_velas.bar(0, 0, width=0.9, color='gray', edgecolor='black', lw=0.8, alpha=0.9)

    texto_info = ax_velas.text(0.015, 0.96, "Lanzamiento: 0", transform=ax_velas.transAxes,
                               fontsize=11, va='top', family='monospace')

    # ─── Gráfico inferior: secuencia de resultados ──────────────────────
    ax_sec.set_title("Secuencia completa (Cara=verde • Cruz=rojo • Ridge=azul)", fontsize=13)
    ax_sec.set_yticks([])
    ax_sec.set_ylim(-0.6, 1.6)
    ax_sec.grid(True, axis='x', alpha=0.15)

    scat = ax_sec.scatter([], [], s=55, marker='s', edgecolor='none', alpha=0.9)

    texto_rachas = ax_sec.text(0.015, 0.88, "", transform=ax_sec.transAxes,
                               fontsize=10.5, va='top', family='monospace')

    colores = {'Cara': '#27ae60', 'Cruz': '#c0392b', 'Ridge': '#2980b9'}

    resultados = []
    contador = Counter()
    diff = 0  # Cara - Cruz

    def init():
        scat.set_offsets(np.empty((0, 2)))
        barra_vela.set_x(0)
        barra_vela.set_height(0)
        barra_vela.set_color('gray')
        texto_info.set_text("Lanzamiento: 0")
        texto_rachas.set_text("")
        return scat, barra_vela, texto_info, texto_rachas

    def update(frame):
        nonlocal diff

        # Lanzamiento nuevo
        res = simular_lanzamiento()
        resultados.append(res)
        contador[res] += 1

        # Actualizar diferencia neta (solo Cara y Cruz)
        if res == "Cara":
            diff += 1
        elif res == "Cruz":
            diff -= 1

        # ─── Actualizar vela superior ────────────────────────────────
        x_pos = len(resultados) - 0.45
        h = abs(diff)
        color = '#27ae60' if diff >= 0 else '#c0392b'

        barra_vela.set_x(x_pos)
        barra_vela.set_height(h)
        barra_vela.set_color(color)

        texto_info.set_text(f"Lanzamiento: {len(resultados):4d}   |   Cara − Cruz = {diff:+5d}")

        # ─── Secuencia inferior ───────────────────────────────────────
        x = np.arange(len(resultados))
        y = np.ones_like(x)
        c = [colores[r] for r in resultados]
        scat.set_offsets(np.column_stack((x, y)))
        scat.set_color(c)

        # Mostrar rachas detectadas
        mensaje = []
        for t in ["Cara", "Cruz", "Ridge"]:
            rachas = encontrar_rachas(resultados, t)
            largas = [r for r in rachas if r > m]
            if largas:
                mensaje.append(f"{t:6} : {len(largas):2d} rachas   máx {max(largas):2d}")

        texto_rachas.set_text(
            f"Rachas > {m} encontradas:\n" + "\n".join(mensaje)
            if mensaje else f"Sin rachas > {m} todavía"
        )

        # Vista dinámica
        if len(resultados) > 140:
            xmin = len(resultados) - 140
            ax_velas.set_xlim(xmin - 8, len(resultados) + 8)
            ax_sec.set_xlim(xmin - 8, len(resultados) + 8)

        ylim = max(60, abs(diff) * 1.12 + 15)
        ax_velas.set_ylim(-ylim, ylim)

        return scat, barra_vela, texto_info, texto_rachas


    ani = animation.FuncAnimation(
        fig=fig,
        func=update,
        frames=n,
        interval=intervalo_ms,
        blit=False,
        repeat=False,
        init_func=init
    )

    plt.tight_layout()
    plt.show()

    # ─── Resumen final en consola ───────────────────────────────────────
    print("\n" + "═" * 70)
    print("           RESUMEN FINAL")
    print("═" * 70)
    total = len(resultados)
    for t in ["Cara", "Cruz", "Ridge"]:
        c = contador[t]
        print(f"  {t:6} : {c:6,d}   ({c/total*100:5.2f}%)")

    print("\n  Rachas > {}:".format(m))
    for t in ["Cara", "Cruz", "Ridge"]:
        rachas = encontrar_rachas(resultados, t)
        largas = [r for r in rachas if r > m]
        if largas:
            print(f"    {t:6} → {len(largas):2d} rachas  •  máximo = {max(largas):2d}  •  {largas}")
        else:
            mx = max(rachas) if rachas else 0
            print(f"    {t:6} → ninguna > {m:<2} (máximo = {mx})")

    print("═" * 70)
    return resultados


if __name__ == "__main__":
    print("SIMULADOR DE MONEDA CON RIDGE  —  Versión Velas Animadas")
    print("═══════════════════════════════════════════════════════════\n")

    try:
        n = int(input("Número de lanzamientos (recomendado 500–3000) → "))
        m = int(input("Longitud mínima de racha a detectar (ej: 6–10) → "))

        if n < 50 or n > 15000:
            print("→ Sugerencia: entre 50 y 15000 lanzamientos")
        elif m < 3 or m > 50:
            print("→ Sugerencia: entre 3 y 50 para rachas")
        else:
            experimento_moneda_velas(n, m, intervalo_ms=55)

    except ValueError:
        print("Por favor introduce números enteros.")

    print("\nSimulación finalizada.\n")