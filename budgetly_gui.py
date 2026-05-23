
#budgetly_gui.py — Budgetly v3.0 · Interfaz web embebida con pywebview
#Requiere: pip install pywebview
#Uso: python budgetly_gui.py

#Coloca este archivo en la misma carpeta que budgetly_v3.py


import threading
import json
import os

import webview

# ── Importar lógica de Budgetly v3 ───────────────────────────────────────────
# Importamos directamente las variables y funciones del módulo original
import importlib, sys

# Cargar módulo dinámicamente para acceder a globales
import budgetly_v3 as bv3
import pathlib

# Directorio de datos: carpeta "budgetly_data" junto al script
_DATA_DIR = pathlib.Path(__file__).parent / "budgetly_data"
_DATA_DIR.mkdir(exist_ok=True)

# Parchear _ruta_archivo para que use ese directorio
_orig_ruta = bv3._ruta_archivo
def _ruta_parchada(nombre):
    return str(_DATA_DIR / _orig_ruta(nombre))
bv3._ruta_archivo = _ruta_parchada


# ── API expuesta a JavaScript ─────────────────────────────────────────────────

class BudgetlyAPI:
    #Todos los métodos son llamables desde JS via window.pywebview.api.*

    # ── Sesión ────────────────────────────────────────────────────────────────

    def iniciar_sesion(self, nombre):
        nombre = nombre.strip()
        if not nombre:
            return {"ok": False, "msg": "El nombre no puede estar vacío."}
        try:
            bv3.nombre_usuario = nombre
            bv3.archivo_datos  = _ruta_parchada(nombre)
            if os.path.exists(bv3.archivo_datos):
                bv3.cargar()
                return {"ok": True, "nuevo": False, "nombre": nombre}
            else:
                # Reset state for new user
                bv3.presupuesto_total = 0.0
                bv3.categorias = {}
                bv3.historial = []
                bv3.proyectos = []
                return {"ok": True, "nuevo": True, "nombre": nombre}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    def configurar_inicial(self, presupuesto, categorias_dict):
        """Recibe presupuesto total y dict {nombre: monto} de categorías."""
        try:
            bv3.presupuesto_total = float(presupuesto)
            bv3.categorias = {}
            bv3.historial = []
            bv3.proyectos = []
            for nombre, monto in categorias_dict.items():
                bv3.categorias[nombre] = {"asignado": float(monto), "gastado": 0.0}
            bv3.guardar()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    # ── Estado general ────────────────────────────────────────────────────────

    def get_estado(self):
        total_asig = sum(c["asignado"] for c in bv3.categorias.values())
        total_gast = sum(c["gastado"]  for c in bv3.categorias.values())
        cats = []
        for nombre, d in bv3.categorias.items():
            disp = d["asignado"] - d["gastado"]
            pct  = (d["gastado"] / d["asignado"] * 100) if d["asignado"] > 0 else 0
            cats.append({
                "nombre":   nombre,
                "asignado": d["asignado"],
                "gastado":  d["gastado"],
                "disponible": round(disp, 2),
                "porcentaje": round(pct, 1),
            })
        return {
            "usuario":          bv3.nombre_usuario,
            "presupuesto_total": bv3.presupuesto_total,
            "total_asignado":    round(total_asig, 2),
            "total_gastado":     round(total_gast, 2),
            "total_disponible":  round(total_asig - total_gast, 2),
            "categorias":        cats,
        }

    # ── Gastos ────────────────────────────────────────────────────────────────

    def registrar_gasto(self, categoria, descripcion, monto, fecha):
        from datetime import date
        monto = float(monto)
        if monto <= 0:
            return {"ok": False, "msg": "El monto debe ser mayor a cero."}
        if categoria not in bv3.categorias:
            return {"ok": False, "msg": f"Categoría '{categoria}' no existe."}
        # Parsear fecha DD/MM/YYYY
        try:
            partes = fecha.split("/")
            fecha_obj = date(int(partes[2]), int(partes[1]), int(partes[0]))
        except Exception:
            fecha_obj = date.today()
        bv3._aplicar_gasto(categoria, descripcion or "(Sin descripción)", monto, fecha_obj)
        bv3.guardar()
        return {"ok": True, "msg": f"Gasto registrado en '{categoria}'."}

    # ── Mover dinero ──────────────────────────────────────────────────────────

    def mover_dinero(self, origen, destino, monto):
        monto = float(monto)
        if origen not in bv3.categorias or destino not in bv3.categorias:
            return {"ok": False, "msg": "Categoría no encontrada."}
        if origen == destino:
            return {"ok": False, "msg": "Origen y destino deben ser distintos."}
        if round(monto, 2) > round(bv3.categorias[origen]["asignado"], 2):
            return {"ok": False, "msg": f"'{origen}' no tiene suficiente asignado."}
        bv3.categorias[origen]["asignado"]  = round(bv3.categorias[origen]["asignado"]  - monto, 2)
        bv3.categorias[destino]["asignado"] = round(bv3.categorias[destino]["asignado"] + monto, 2)
        bv3.guardar()
        return {"ok": True, "msg": f"${monto:,.2f} movidos: '{origen}' → '{destino}'."}

    # ── Historial ─────────────────────────────────────────────────────────────

    def get_historial(self):
        return list(reversed(bv3.historial))

    # ── Proyectos ─────────────────────────────────────────────────────────────

    def get_proyectos(self):
        result = []
        for p in bv3.proyectos:
            total_c = sum(it["costo_estimado"] for it in p["items"])
            invertido = sum(it["costo_estimado"] for it in p["items"] if it["estado"] == "listo")
            pct = (invertido / total_c * 100) if total_c > 0 else 0
            result.append({
                "nombre":    p["nombre"],
                "items":     p["items"],
                "total":     round(total_c, 2),
                "invertido": round(invertido, 2),
                "pct":       round(pct, 1),
            })
        return result

    def crear_proyecto(self, nombre):
        nombre = nombre.strip()
        if not nombre:
            return {"ok": False, "msg": "Nombre vacío."}
        for p in bv3.proyectos:
            if p["nombre"] == nombre:
                return {"ok": False, "msg": f"El proyecto '{nombre}' ya existe."}
        bv3.proyectos.append({"nombre": nombre, "items": []})
        bv3.guardar()
        return {"ok": True}

    def agregar_item_proyecto(self, proyecto_nombre, item_nombre, costo):
        for p in bv3.proyectos:
            if p["nombre"] == proyecto_nombre:
                p["items"].append({"nombre": item_nombre.strip(), "costo_estimado": float(costo), "estado": "pendiente"})
                bv3.guardar()
                return {"ok": True}
        return {"ok": False, "msg": "Proyecto no encontrado."}

    def comprar_item_proyecto(self, proyecto_nombre, item_nombre, categoria, fecha):
        from datetime import date
        for p in bv3.proyectos:
            if p["nombre"] == proyecto_nombre:
                for it in p["items"]:
                    if it["nombre"] == item_nombre and it["estado"] == "pendiente":
                        try:
                            partes = fecha.split("/")
                            fecha_obj = date(int(partes[2]), int(partes[1]), int(partes[0]))
                        except Exception:
                            fecha_obj = date.today()
                        desc = f"Proyecto '{proyecto_nombre}' — {item_nombre}"
                        bv3._aplicar_gasto(categoria, desc, it["costo_estimado"], fecha_obj)
                        it["estado"] = "listo"
                        bv3.guardar()
                        return {"ok": True}
        return {"ok": False, "msg": "Ítem no encontrado."}

    # ── Ingreso extra ─────────────────────────────────────────────────────────

    def registrar_ingreso_extra(self, monto, descripcion, distribucion):
        """distribucion: dict {categoria: monto}"""
        monto = float(monto)
        bv3.presupuesto_total = round(bv3.presupuesto_total + monto, 2)
        for cat, val in distribucion.items():
            if cat in bv3.categorias:
                bv3.categorias[cat]["asignado"] = round(bv3.categorias[cat]["asignado"] + float(val), 2)
        bv3.guardar()
        return {"ok": True, "msg": f"Ingreso de ${monto:,.2f} registrado y distribuido."}

    # ── Reportes ──────────────────────────────────────────────────────────────

    def get_reporte(self, fecha_ini, fecha_fin):
        from datetime import date as ddate
        def parse(s):
            try:
                p = s.split("/")
                return ddate(int(p[2]), int(p[1]), int(p[0]))
            except Exception:
                return None
        fi = parse(fecha_ini)
        ff = parse(fecha_fin)
        if not fi or not ff or fi > ff:
            return {"ok": False, "msg": "Rango de fechas inválido."}
        txs = bv3._filtrar_historial(fi, ff)
        por_cat = {}
        for tx in txs:
            c = tx["categoria"]
            if c not in por_cat:
                por_cat[c] = {"count": 0, "total": 0.0, "items": []}
            por_cat[c]["count"] += 1
            por_cat[c]["total"] = round(por_cat[c]["total"] + tx["monto"], 2)
            por_cat[c]["items"].append(tx)
        total = round(sum(tx["monto"] for tx in txs), 2)
        return {
            "ok": True,
            "total": total,
            "count": len(txs),
            "por_cat": por_cat,
            "etiqueta": f"{fecha_ini} — {fecha_fin}",
        }

    # ── Agregar categoría ─────────────────────────────────────────────────────

    def agregar_categoria(self, nombre, monto):
        nombre = nombre.strip()
        if not nombre:
            return {"ok": False, "msg": "Nombre vacío."}
        if nombre in bv3.categorias:
            return {"ok": False, "msg": f"'{nombre}' ya existe."}
        bv3.categorias[nombre] = {"asignado": float(monto), "gastado": 0.0}
        bv3.guardar()
        return {"ok": True}

    def get_categorias_predefinidas(self):
        return bv3.CATEGORIAS_PREDEFINIDAS

    def get_nombre_usuario(self):
        return bv3.nombre_usuario


# ── HTML de la interfaz ───────────────────────────────────────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Budgetly v3</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700;900&family=Inter:wght@300;400;500;600&display=swap" rel="stylesheet"/>
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap" rel="stylesheet"/>
<style>
  :root {
    --accent: #22c55e;
    --accent-dim: rgba(34,197,94,.18);
    --accent-border: rgba(34,197,94,.28);
    --accent-glow: rgba(34,197,94,.35);
    --accent-soft: #86efac;
    --surface: #080f0a;
    --panel: rgba(0,0,0,.08);
    --text: #e2f0e6;
    --muted: rgba(200,230,210,.3);
    --danger: #f87171;
    --warn: #facc15;
  }
  * { box-sizing: border-box; }
  body {
    background: #000;
    color: var(--text);
    font-family: 'Inter', sans-serif;
    overflow-x: hidden;
  }
  /* ── Panels ── */
  .glass {
    background: rgba(0,0,0,.10);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border: 1px solid var(--accent-border);
  }
  .glass-solid {
    background: rgba(2,10,5,.78);
    backdrop-filter: blur(30px);
    -webkit-backdrop-filter: blur(30px);
    border: 1px solid var(--accent-border);
  }
  .card-hover {
    transition: all .25s ease;
  }
  .card-hover:hover {
    border-color: rgba(34,197,94,.5);
    box-shadow: 0 0 28px rgba(34,197,94,.2);
    transform: translateY(-2px);
  }
  .card-hover:active { transform: scale(.97); }

  /* ── Ambient ── */
  .aura-main {
    position: fixed; bottom: 20%; right: 15%;
    width: 420px; height: 420px;
    background: radial-gradient(circle, rgba(34,197,94,.28) 0%, transparent 70%);
    filter: blur(50px);
    pointer-events: none; z-index: 0;
    animation: pulse 5s ease-in-out infinite;
  }
  .aura-sec {
    position: fixed; top: 10%; left: 5%;
    width: 280px; height: 280px;
    background: radial-gradient(circle, rgba(34,197,94,.12) 0%, transparent 70%);
    filter: blur(60px);
    pointer-events: none; z-index: 0;
    animation: pulse 7s ease-in-out infinite reverse;
  }
  @keyframes pulse {
    0%,100% { opacity:.6; transform:scale(1); }
    50%      { opacity:1;  transform:scale(1.1); }
  }

  /* ── Nav ── */
  .nav-item {
    transition: all .2s;
    border-left: 3px solid transparent;
    cursor: pointer;
  }
  .nav-item:hover { background: rgba(255,255,255,.04); transform: translateX(3px); }
  .nav-item.active {
    background: rgba(34,197,94,.15);
    color: var(--accent-soft);
    border-left-color: var(--accent);
  }

  /* ── Inputs ── */
  .void-input {
    background: rgba(2,12,5,.8);
    border: 1px solid var(--accent-border);
    color: var(--text);
    border-radius: .3rem;
    padding: .5rem .75rem;
    width: 100%;
    outline: none;
    font-family: 'Inter', sans-serif;
    font-size: .85rem;
    transition: border-color .2s, box-shadow .2s;
    backdrop-filter: blur(10px);
  }
  .void-input:focus { border-color: var(--accent); box-shadow: 0 0 0 2px rgba(34,197,94,.18); }
  .void-input::placeholder { color: var(--muted); }
  select.void-input option { background: #040d06; color: var(--text); }
  select.void-input {
    -webkit-appearance: none; appearance: none;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='%2322c55e' stroke-width='1.5' fill='none' stroke-linecap='round'/%3E%3C/svg%3E");
    background-repeat: no-repeat;
    background-position: right .75rem center;
    padding-right: 2.25rem;
    cursor: pointer;
  }

  /* ── Buttons ── */
  .btn-primary {
    background: rgba(34,197,94,.18);
    border: 1px solid var(--accent-border);
    color: var(--accent-soft);
    font-family: 'Space Grotesk', sans-serif;
    font-size: .7rem;
    letter-spacing: .1em;
    text-transform: uppercase;
    padding: .55rem 1.2rem;
    border-radius: .3rem;
    cursor: pointer;
    transition: all .2s;
    display: inline-flex; align-items: center; gap: 6px;
  }
  .btn-primary:hover { background: rgba(34,197,94,.32); color: #fff; box-shadow: 0 0 16px rgba(34,197,94,.25); }
  .btn-primary:disabled { opacity: .4; cursor: not-allowed; }
  .btn-danger {
    background: rgba(248,113,113,.12);
    border: 1px solid rgba(248,113,113,.25);
    color: #fca5a5;
    font-family: 'Space Grotesk', sans-serif;
    font-size: .7rem; letter-spacing: .1em; text-transform: uppercase;
    padding: .55rem 1.2rem; border-radius: .3rem; cursor: pointer;
    transition: all .2s; display: inline-flex; align-items: center; gap: 6px;
  }
  .btn-danger:hover { background: rgba(248,113,113,.25); }
  .btn-warn {
    background: rgba(250,204,21,.1);
    border: 1px solid rgba(250,204,21,.25);
    color: #fde68a;
    font-family: 'Space Grotesk', sans-serif;
    font-size: .7rem; letter-spacing: .1em; text-transform: uppercase;
    padding: .55rem 1.2rem; border-radius: .3rem; cursor: pointer;
    transition: all .2s; display: inline-flex; align-items: center; gap: 6px;
  }
  .btn-warn:hover { background: rgba(250,204,21,.22); }

  /* ── Progress ── */
  .prog-bar { height: 3px; background: rgba(255,255,255,.05); border-radius: 99px; overflow: hidden; }
  .prog-fill { height: 100%; background: var(--accent); border-radius: 99px; transition: width .7s ease; }
  .prog-fill.warn { background: var(--warn); }
  .prog-fill.danger { background: var(--danger); }

  /* ── Scrollbar ── */
  ::-webkit-scrollbar { width: 4px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: rgba(34,197,94,.35); border-radius: 99px; }

  /* ── Toast ── */
  #toast {
    position: fixed; bottom: 2rem; left: 50%;
    transform: translateX(-50%) translateY(100px);
    background: rgba(5,15,8,.96);
    border: 1px solid var(--accent-border);
    color: var(--text); padding: .65rem 1.4rem; border-radius: .5rem;
    font-family: 'Space Grotesk', sans-serif; font-size: 12px; letter-spacing: .05em;
    box-shadow: 0 0 24px var(--accent-glow);
    transition: transform .35s cubic-bezier(.22,1,.36,1), opacity .35s;
    opacity: 0; z-index: 9999;
  }
  #toast.show { transform: translateX(-50%) translateY(0); opacity: 1; }
  #toast.error { border-color: rgba(248,113,113,.4); box-shadow: 0 0 24px rgba(248,113,113,.2); }

  /* ── Spinner ── */
  .spinner {
    width: 16px; height: 16px;
    border: 2px solid rgba(34,197,94,.2);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin .7s linear infinite;
    display: inline-block; vertical-align: middle;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* ── Views ── */
  .view-section { display: none; }
  .view-section.active { display: block; }

  .material-symbols-outlined {
    font-variation-settings: 'FILL' 0,'wght' 400,'GRAD' 0,'opsz' 24;
  }

  /* ── Tag ── */
  .tag {
    display: inline-flex; align-items: center; gap: 4px;
    background: var(--accent-dim); border: 1px solid var(--accent-border);
    color: var(--accent-soft); border-radius: 99px;
    padding: 1px 10px; font-size: 10px;
    font-family: 'Space Grotesk', sans-serif; letter-spacing: .06em;
  }
  .tag.danger { background: rgba(248,113,113,.1); border-color: rgba(248,113,113,.25); color: #fca5a5; }
  .tag.warn   { background: rgba(250,204,21,.1);  border-color: rgba(250,204,21,.25);  color: #fde68a; }

  /* ── Modal ── */
  .modal-backdrop {
    position: fixed; inset: 0; background: rgba(0,0,0,.75);
    backdrop-filter: blur(4px); z-index: 500;
    display: none; align-items: center; justify-content: center;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    background: rgba(2,12,5,.95);
    border: 1px solid var(--accent-border);
    border-radius: .75rem; padding: 2rem; min-width: 360px; max-width: 520px;
    box-shadow: 0 0 60px rgba(34,197,94,.15);
  }

  /* ── Login Screen ── */
  #login-screen {
    position: fixed; inset: 0; background: #000;
    display: flex; align-items: center; justify-content: center;
    z-index: 1000;
  }
  #login-screen.hidden { display: none; }

  /* ── Setup Screen ── */
  #setup-screen {
    position: fixed; inset: 0; background: #000;
    display: flex; align-items: center; justify-content: center;
    z-index: 999; overflow-y: auto;
  }
  #setup-screen.hidden { display: none; }
</style>
</head>
<body>

<!-- Ambient Auras -->
<div class="aura-main"></div>
<div class="aura-sec"></div>

<!-- Toast -->
<div id="toast"></div>

<!-- ═══════════════════════════════════════════════════════ LOGIN ══ -->
<div id="login-screen">
  <div class="glass-solid rounded-2xl p-10 w-full max-w-md" style="box-shadow:0 0 80px rgba(34,197,94,.12)">
    <div class="mb-8 text-center">
      <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] tracking-[.4em] uppercase mb-3">Gestor de Presupuesto</p>
      <h1 class="font-['Space_Grotesk'] text-5xl font-black tracking-tighter text-white uppercase"
          style="text-shadow:0 0 40px rgba(34,197,94,0.5)">BUDGETLY</h1>
      <p class="text-white/20 text-xs mt-1 tracking-wider">v3.0</p>
    </div>
    <div class="space-y-4">
      <div>
        <label class="text-[10px] font-['Space_Grotesk'] uppercase tracking-widest text-green-400/60 mb-1 block">Usuario</label>
        <input id="login-nombre" class="void-input" type="text" placeholder="Ingresa tu nombre" autocomplete="off"
               onkeydown="if(event.key==='Enter') ejecutarLogin()"/>
      </div>
      <button onclick="ejecutarLogin()" class="btn-primary w-full justify-center mt-2" style="padding:.75rem">
        <span class="material-symbols-outlined text-sm">login</span>
        Entrar
      </button>
    </div>
  </div>
</div>

<!-- ═══════════════════════════════════════════════════════ SETUP ══ -->
<div id="setup-screen" class="hidden">
  <div class="glass-solid rounded-2xl p-10 w-full max-w-lg my-8" style="box-shadow:0 0 80px rgba(34,197,94,.12)">
    <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] tracking-[.4em] uppercase mb-2">Configuración inicial</p>
    <h2 class="font-['Space_Grotesk'] text-3xl font-black tracking-tighter text-white uppercase mb-1">Nuevo usuario</h2>
    <p class="text-white/30 text-xs mb-7">Hola <span id="setup-nombre-label" class="text-green-400"></span>, configura tu presupuesto mensual.</p>

    <div class="space-y-5">
      <div>
        <label class="text-[10px] font-['Space_Grotesk'] uppercase tracking-widest text-green-400/60 mb-1 block">Presupuesto mensual total ($)</label>
        <input id="setup-presupuesto" class="void-input" type="number" placeholder="ej: 2000000" min="1"/>
      </div>

      <div>
        <div class="flex items-center justify-between mb-2">
          <label class="text-[10px] font-['Space_Grotesk'] uppercase tracking-widest text-green-400/60">Categorías</label>
          <span id="setup-restante-badge" class="tag text-xs"></span>
        </div>
        <div id="setup-cats-list" class="space-y-2 mb-3 max-h-52 overflow-y-auto pr-1"></div>
        <div class="flex gap-2 mt-2">
          <select id="setup-cat-nombre" class="void-input flex-1">
            <option value="">Elegir categoría…</option>
          </select>
          <input id="setup-cat-monto" class="void-input w-36" type="number" placeholder="Monto $" min="1"/>
          <button onclick="setupAgregarCat()" class="btn-primary flex-shrink-0">
            <span class="material-symbols-outlined text-sm">add</span>
          </button>
        </div>
        <input id="setup-cat-custom" class="void-input mt-2 hidden" type="text" placeholder="Nombre personalizado…"/>
      </div>

      <button onclick="ejecutarSetup()" class="btn-primary w-full justify-center mt-2" style="padding:.75rem">
        <span class="material-symbols-outlined text-sm">check_circle</span>
        Comenzar
      </button>
    </div>
  </div>
</div>

<!-- ═══════════════════════════════════════════════════════ APP ══ -->
<div id="app" class="hidden">

  <!-- Header -->
  <header class="fixed top-0 left-0 w-full z-[100] flex justify-between items-center px-8 h-[58px]
                 bg-black/60 backdrop-blur-[30px] border-b border-white/[.06]
                 shadow-[0_4px_20px_rgba(34,197,94,.06)]">
    <span class="text-lg font-black text-green-500 font-['Space_Grotesk'] tracking-tighter uppercase select-none"
          style="text-shadow:0 0 14px rgba(34,197,94,.7)">BUDGETLY</span>
    <div class="flex items-center gap-3">
      <span id="hdr-usuario" class="text-[10px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30"></span>
      <div id="hdr-estado" class="tag text-[9px]"></div>
    </div>
  </header>

  <!-- Sidebar -->
  <aside class="fixed left-0 top-0 h-screen flex flex-col pt-[70px] pb-6 w-60
                bg-black/75 backdrop-blur-[40px] border-r border-white/[.04] z-[90]">
    <div class="px-5 mb-8 mt-2">
      <div class="flex items-center gap-3">
        <div class="w-9 h-9 rounded-lg bg-green-600/15 flex items-center justify-center">
          <span class="material-symbols-outlined text-green-500 text-lg">account_balance_wallet</span>
        </div>
        <div>
          <p id="sidebar-usuario" class="text-white font-extrabold tracking-[.15em] uppercase text-[11px]"></p>
          <p class="text-white/25 text-[9px] tracking-widest uppercase">Presupuesto activo</p>
        </div>
      </div>
    </div>

    <nav class="flex-1 px-3 space-y-1">
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3 active" onclick="showView('dashboard')">
        <span class="material-symbols-outlined text-base text-green-400">dashboard</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Dashboard</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('gasto')">
        <span class="material-symbols-outlined text-base text-green-400/70">payments</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Registrar Gasto</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('mover')">
        <span class="material-symbols-outlined text-base text-green-400/70">swap_horiz</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Mover Dinero</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('historial')">
        <span class="material-symbols-outlined text-base text-green-400/70">history</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Historial</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('proyectos')">
        <span class="material-symbols-outlined text-base text-green-400/70">flag</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Proyectos</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('ingresos')">
        <span class="material-symbols-outlined text-base text-green-400/70">add_circle</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Ingreso Extra</span>
      </div>
      <div class="nav-item rounded px-3 py-2.5 flex items-center gap-3" onclick="showView('reportes')">
        <span class="material-symbols-outlined text-base text-green-400/70">bar_chart</span>
        <span class="text-sm font-['Space_Grotesk'] font-medium tracking-wide">Reportes</span>
      </div>
    </nav>

    <!-- Bottom mini summary -->
    <div class="px-4 mt-auto">
      <div class="glass rounded-xl p-3 space-y-1">
        <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/25 mb-2">Este mes</p>
        <div class="flex justify-between text-[11px]">
          <span class="text-white/40">Presupuesto</span>
          <span id="sb-presupuesto" class="font-['Space_Grotesk'] text-white/70 font-medium"></span>
        </div>
        <div class="flex justify-between text-[11px]">
          <span class="text-white/40">Gastado</span>
          <span id="sb-gastado" class="font-['Space_Grotesk'] text-red-400/80 font-medium"></span>
        </div>
        <div class="flex justify-between text-[11px]">
          <span class="text-white/40">Disponible</span>
          <span id="sb-disponible" class="font-['Space_Grotesk'] text-green-400 font-medium"></span>
        </div>
        <div class="prog-bar mt-2">
          <div id="sb-prog" class="prog-fill" style="width:0%"></div>
        </div>
      </div>
    </div>
  </aside>

  <!-- Main Content -->
  <main class="ml-60 pt-[58px] min-h-screen relative z-10">
    <div class="p-8">

      <!-- ── DASHBOARD ── -->
      <section id="view-dashboard" class="view-section active">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Budgetly · Panel Principal</p>
          <h1 id="dash-titulo" class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Dashboard</h1>
        </div>

        <!-- KPI Row -->
        <div class="grid grid-cols-3 gap-5 mb-8">
          <div class="glass rounded-xl p-5">
            <div class="flex items-center gap-2 mb-3">
              <span class="material-symbols-outlined text-green-400/60 text-base">account_balance</span>
              <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Presupuesto total</p>
            </div>
            <p id="kpi-total" class="font-['Space_Grotesk'] text-2xl font-bold text-white">-</p>
          </div>
          <div class="glass rounded-xl p-5">
            <div class="flex items-center gap-2 mb-3">
              <span class="material-symbols-outlined text-red-400/60 text-base">trending_down</span>
              <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Gastado</p>
            </div>
            <p id="kpi-gastado" class="font-['Space_Grotesk'] text-2xl font-bold text-red-400">-</p>
          </div>
          <div class="glass rounded-xl p-5">
            <div class="flex items-center gap-2 mb-3">
              <span class="material-symbols-outlined text-green-400/60 text-base">savings</span>
              <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Disponible</p>
            </div>
            <p id="kpi-disponible" class="font-['Space_Grotesk'] text-2xl font-bold text-green-400">-</p>
          </div>
        </div>

        <!-- Categories Grid -->
        <div class="flex items-center justify-between mb-4">
          <p class="text-[10px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Categorías</p>
          <button onclick="openModal('modal-nueva-cat')" class="btn-primary text-[9px] px-3 py-1.5">
            <span class="material-symbols-outlined text-xs">add</span> Nueva
          </button>
        </div>
        <div id="cats-grid" class="grid grid-cols-2 gap-4"></div>
      </section>

      <!-- ── REGISTRAR GASTO ── -->
      <section id="view-gasto" class="view-section">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Finanzas</p>
          <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Registrar<br/><span class="text-green-400">Gasto</span></h1>
        </div>
        <div class="glass-solid rounded-2xl p-7 max-w-lg">
          <div class="space-y-5">
            <div>
              <label class="label-field">Categoría</label>
              <select id="gasto-cat" class="void-input"></select>
            </div>
            <div>
              <label class="label-field">Descripción</label>
              <input id="gasto-desc" class="void-input" type="text" placeholder="ej: Supermercado Éxito"/>
            </div>
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="label-field">Monto ($)</label>
                <input id="gasto-monto" class="void-input" type="number" placeholder="0" min="1"/>
              </div>
              <div>
                <label class="label-field">Fecha (DD/MM/AAAA)</label>
                <input id="gasto-fecha" class="void-input" type="text" placeholder="hoy"/>
              </div>
            </div>
            <button onclick="ejecutarGasto()" class="btn-primary w-full justify-center" style="padding:.7rem">
              <span class="material-symbols-outlined text-sm">add_card</span>
              Registrar gasto
            </button>
          </div>
        </div>
      </section>

      <!-- ── MOVER DINERO ── -->
      <section id="view-mover" class="view-section">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Finanzas</p>
          <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Mover<br/><span class="text-green-400">Dinero</span></h1>
        </div>
        <div class="glass-solid rounded-2xl p-7 max-w-lg">
          <p class="text-white/30 text-xs mb-5">Solo mueve el monto <em>asignado</em>, no afecta lo ya gastado.</p>
          <div class="space-y-5">
            <div>
              <label class="label-field">Origen (de donde sale)</label>
              <select id="mover-origen" class="void-input"></select>
            </div>
            <div>
              <label class="label-field">Destino (a donde va)</label>
              <select id="mover-destino" class="void-input"></select>
            </div>
            <div>
              <label class="label-field">Monto a mover ($)</label>
              <input id="mover-monto" class="void-input" type="number" placeholder="0" min="1"/>
            </div>
            <button onclick="ejecutarMover()" class="btn-primary w-full justify-center" style="padding:.7rem">
              <span class="material-symbols-outlined text-sm">swap_horiz</span>
              Mover
            </button>
          </div>
        </div>
      </section>

      <!-- ── HISTORIAL ── -->
      <section id="view-historial" class="view-section">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Transacciones</p>
          <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Historial</h1>
        </div>
        <div class="glass rounded-2xl overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="border-b border-white/[.06]">
                  <th class="px-5 py-3 text-left text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">#</th>
                  <th class="px-5 py-3 text-left text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Fecha</th>
                  <th class="px-5 py-3 text-left text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Categoría</th>
                  <th class="px-5 py-3 text-left text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Descripción</th>
                  <th class="px-5 py-3 text-right text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30">Monto</th>
                </tr>
              </thead>
              <tbody id="historial-tbody"></tbody>
            </table>
          </div>
          <div id="historial-empty" class="hidden text-center py-12 text-white/20 text-sm font-['Space_Grotesk']">Sin transacciones aún</div>
        </div>
      </section>

      <!-- ── PROYECTOS ── -->
      <section id="view-proyectos" class="view-section">
        <div class="mb-8 flex items-end justify-between">
          <div>
            <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Metas</p>
            <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
                style="text-shadow:0 0 40px rgba(34,197,94,.4)">Proyectos</h1>
          </div>
          <button onclick="openModal('modal-nuevo-proyecto')" class="btn-primary">
            <span class="material-symbols-outlined text-sm">add</span> Nuevo proyecto
          </button>
        </div>
        <div id="proyectos-grid" class="space-y-4"></div>
        <div id="proyectos-empty" class="hidden text-center py-12 text-white/20 text-sm font-['Space_Grotesk']">Sin proyectos aún</div>
      </section>

      <!-- ── INGRESO EXTRA ── -->
      <section id="view-ingresos" class="view-section">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Finanzas</p>
          <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Ingreso<br/><span class="text-green-400">Extra</span></h1>
        </div>
        <div class="glass-solid rounded-2xl p-7 max-w-xl">
          <div class="space-y-5">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="label-field">Monto del ingreso ($)</label>
                <input id="ingreso-monto" class="void-input" type="number" placeholder="0" min="1"
                       oninput="actualizarIngresoRestante()"/>
              </div>
              <div>
                <label class="label-field">Descripción</label>
                <input id="ingreso-desc" class="void-input" type="text" placeholder="ej: bono, freelance"/>
              </div>
            </div>
            <div>
              <div class="flex justify-between items-center mb-2">
                <label class="label-field mb-0">Distribuir en categorías</label>
                <span id="ingreso-restante" class="tag text-[10px]">Restante: $0</span>
              </div>
              <div id="ingreso-cats-list" class="space-y-2 max-h-64 overflow-y-auto pr-1"></div>
            </div>
            <button onclick="ejecutarIngreso()" class="btn-primary w-full justify-center" style="padding:.7rem">
              <span class="material-symbols-outlined text-sm">add_circle</span>
              Registrar ingreso
            </button>
          </div>
        </div>
      </section>

      <!-- ── REPORTES ── -->
      <section id="view-reportes" class="view-section">
        <div class="mb-8">
          <p class="text-green-500/50 text-[9px] font-['Space_Grotesk'] uppercase tracking-[.3em] mb-2">Análisis</p>
          <h1 class="font-['Space_Grotesk'] text-4xl font-black tracking-tighter text-white uppercase"
              style="text-shadow:0 0 40px rgba(34,197,94,.4)">Reportes</h1>
        </div>

        <div class="glass-solid rounded-2xl p-7 max-w-xl mb-7">
          <div class="grid grid-cols-3 gap-4 mb-5">
            <div>
              <label class="label-field">Desde (DD/MM/AAAA)</label>
              <input id="rep-ini" class="void-input" type="text" placeholder="01/04/2025"/>
            </div>
            <div>
              <label class="label-field">Hasta (DD/MM/AAAA)</label>
              <input id="rep-fin" class="void-input" type="text" placeholder="30/04/2025"/>
            </div>
            <div class="flex items-end">
              <button onclick="ejecutarReporte()" class="btn-primary w-full justify-center">
                <span class="material-symbols-outlined text-sm">search</span> Generar
              </button>
            </div>
          </div>
          <!-- Shortcuts -->
          <div class="flex gap-2 flex-wrap">
            <button onclick="setRangoMes()" class="btn-warn text-[9px] px-3 py-1">Mes actual</button>
            <button onclick="setRangoQuincena()" class="btn-warn text-[9px] px-3 py-1">Quincena</button>
          </div>
        </div>

        <div id="rep-result" class="hidden space-y-4">
          <div class="glass rounded-xl p-5 flex gap-8">
            <div>
              <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30 mb-1">Total período</p>
              <p id="rep-total" class="font-['Space_Grotesk'] text-2xl font-bold text-white"></p>
            </div>
            <div>
              <p class="text-[9px] font-['Space_Grotesk'] uppercase tracking-widest text-white/30 mb-1">Transacciones</p>
              <p id="rep-count" class="font-['Space_Grotesk'] text-2xl font-bold text-green-400"></p>
            </div>
          </div>
          <div id="rep-cats" class="space-y-3"></div>
        </div>
        <div id="rep-empty" class="hidden text-center py-10 text-white/20 text-sm font-['Space_Grotesk']">
          Sin transacciones en este período
        </div>
      </section>

    </div><!-- /p-8 -->
  </main>

</div><!-- /app -->

<!-- ══════════════════════════ MODALS ══════════════════════════ -->

<!-- Nueva categoría -->
<div id="modal-nueva-cat" class="modal-backdrop">
  <div class="modal-box">
    <h3 class="font-['Space_Grotesk'] font-bold uppercase tracking-wider text-white mb-5">Nueva Categoría</h3>
    <div class="space-y-4">
      <div>
        <label class="label-field">Nombre</label>
        <input id="ncat-nombre" class="void-input" type="text" placeholder="ej: Mascotas"/>
      </div>
      <div>
        <label class="label-field">Monto asignado ($)</label>
        <input id="ncat-monto" class="void-input" type="number" placeholder="0" min="0"/>
      </div>
      <div class="flex gap-3 justify-end mt-4">
        <button onclick="closeModal('modal-nueva-cat')" class="btn-danger">Cancelar</button>
        <button onclick="ejecutarNuevaCat()" class="btn-primary">Crear</button>
      </div>
    </div>
  </div>
</div>

<!-- Nuevo proyecto -->
<div id="modal-nuevo-proyecto" class="modal-backdrop">
  <div class="modal-box">
    <h3 class="font-['Space_Grotesk'] font-bold uppercase tracking-wider text-white mb-5">Nuevo Proyecto</h3>
    <div class="space-y-4">
      <div>
        <label class="label-field">Nombre del proyecto</label>
        <input id="nproy-nombre" class="void-input" type="text" placeholder="ej: Viaje a Cartagena"/>
      </div>
      <div class="flex gap-3 justify-end mt-4">
        <button onclick="closeModal('modal-nuevo-proyecto')" class="btn-danger">Cancelar</button>
        <button onclick="ejecutarNuevoProyecto()" class="btn-primary">Crear</button>
      </div>
    </div>
  </div>
</div>

<!-- Agregar ítem a proyecto -->
<div id="modal-add-item" class="modal-backdrop">
  <div class="modal-box">
    <h3 class="font-['Space_Grotesk'] font-bold uppercase tracking-wider text-white mb-1">Agregar Ítem</h3>
    <p id="modal-item-proyecto-label" class="text-white/30 text-xs mb-5"></p>
    <div class="space-y-4">
      <div>
        <label class="label-field">Nombre del ítem</label>
        <input id="item-nombre" class="void-input" type="text" placeholder="ej: Pasajes aéreos"/>
      </div>
      <div>
        <label class="label-field">Costo estimado ($)</label>
        <input id="item-costo" class="void-input" type="number" placeholder="0" min="1"/>
      </div>
      <div class="flex gap-3 justify-end mt-4">
        <button onclick="closeModal('modal-add-item')" class="btn-danger">Cancelar</button>
        <button onclick="ejecutarAddItem()" class="btn-primary">Agregar</button>
      </div>
    </div>
  </div>
</div>

<!-- Comprar ítem -->
<div id="modal-comprar-item" class="modal-backdrop">
  <div class="modal-box">
    <h3 class="font-['Space_Grotesk'] font-bold uppercase tracking-wider text-white mb-1">Comprar Ítem</h3>
    <p id="modal-comprar-label" class="text-white/30 text-xs mb-5"></p>
    <div class="space-y-4">
      <div>
        <label class="label-field">Categoría de dónde sale el dinero</label>
        <select id="comprar-cat" class="void-input"></select>
      </div>
      <div>
        <label class="label-field">Fecha (DD/MM/AAAA)</label>
        <input id="comprar-fecha" class="void-input" type="text" placeholder="hoy"/>
      </div>
      <div class="flex gap-3 justify-end mt-4">
        <button onclick="closeModal('modal-comprar-item')" class="btn-danger">Cancelar</button>
        <button onclick="ejecutarComprarItem()" class="btn-primary">
          <span class="material-symbols-outlined text-sm">shopping_cart</span> Comprar
        </button>
      </div>
    </div>
  </div>
</div>

<style>
  .label-field {
    display: block;
    font-size: 9px;
    font-family: 'Space Grotesk', sans-serif;
    text-transform: uppercase;
    letter-spacing: .12em;
    color: rgba(134,239,172,.5);
    margin-bottom: .3rem;
  }
</style>

<script>
// ── Utilidades ────────────────────────────────────────────────────────────────

const api = () => window.pywebview.api;
const fmt = v => '$ ' + Number(v).toLocaleString('es-CO', {minimumFractionDigits:2, maximumFractionDigits:2});

let _toastTimer = null;
function toast(msg, isError=false) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'show' + (isError ? ' error' : '');
  if (_toastTimer) clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { el.className = ''; }, 3500);
}

function openModal(id)  { document.getElementById(id).classList.add('open'); }
function closeModal(id) { document.getElementById(id).classList.remove('open'); }

// Fecha de hoy en DD/MM/YYYY
function hoyStr() {
  const d = new Date();
  return `${String(d.getDate()).padStart(2,'0')}/${String(d.getMonth()+1).padStart(2,'0')}/${d.getFullYear()}`;
}

// ── Navegación ────────────────────────────────────────────────────────────────

function showView(id) {
  document.querySelectorAll('.view-section').forEach(s => s.classList.remove('active'));
  document.getElementById('view-' + id).classList.add('active');
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const map = {
    dashboard: 0, gasto: 1, mover: 2, historial: 3,
    proyectos: 4, ingresos: 5, reportes: 6
  };
  document.querySelectorAll('.nav-item')[map[id] ?? 0].classList.add('active');

  // Refresh data on open
  if (id === 'dashboard')  renderDashboard();
  if (id === 'gasto')      renderGasto();
  if (id === 'mover')      renderMover();
  if (id === 'historial')  renderHistorial();
  if (id === 'proyectos')  renderProyectos();
  if (id === 'ingresos')   renderIngresos();
}

// ── LOGIN ─────────────────────────────────────────────────────────────────────

async function ejecutarLogin() {
  const nombre = document.getElementById('login-nombre').value.trim();
  if (!nombre) { toast('Ingresa tu nombre.', true); return; }
  const r = await api().iniciar_sesion(nombre);
  if (!r.ok) { toast(r.msg, true); return; }
  if (r.nuevo) {
    // Pantalla de configuración inicial
    document.getElementById('login-screen').classList.add('hidden');
    document.getElementById('setup-screen').classList.remove('hidden');
    document.getElementById('setup-nombre-label').textContent = nombre;
    await inicializarSetup();
  } else {
    lanzarApp(nombre);
  }
}

// ── SETUP ─────────────────────────────────────────────────────────────────────

let setupCats = {};

async function inicializarSetup() {
  setupCats = {};
  const preds = await api().get_categorias_predefinidas();
  const sel = document.getElementById('setup-cat-nombre');
  sel.innerHTML = '<option value="">Elegir categoría…</option>';
  preds.forEach(c => sel.innerHTML += `<option value="${c}">${c}</option>`);
  sel.innerHTML += '<option value="__custom__">+ Nombre personalizado…</option>';
  sel.onchange = () => {
    const custom = document.getElementById('setup-cat-custom');
    custom.classList.toggle('hidden', sel.value !== '__custom__');
  };
  actualizarSetupUI();
}

function actualizarSetupUI() {
  const presupuesto = parseFloat(document.getElementById('setup-presupuesto').value) || 0;
  const asignado = Object.values(setupCats).reduce((a,b) => a+b, 0);
  const restante = presupuesto - asignado;
  const badge = document.getElementById('setup-restante-badge');
  badge.textContent = `Por asignar: ${fmt(restante < 0 ? 0 : restante)}`;
  badge.className = restante < 0 ? 'tag danger text-xs' : 'tag text-xs';

  const lista = document.getElementById('setup-cats-list');
  lista.innerHTML = Object.entries(setupCats).map(([n,m]) => `
    <div class="flex items-center justify-between glass rounded px-3 py-2">
      <span class="text-sm text-white/70">${n}</span>
      <div class="flex items-center gap-2">
        <span class="font-['Space_Grotesk'] text-green-400 text-sm font-medium">${fmt(m)}</span>
        <button onclick="eliminarCatSetup('${n}')" class="text-red-400/50 hover:text-red-400 transition-colors">
          <span class="material-symbols-outlined text-sm">close</span>
        </button>
      </div>
    </div>
  `).join('');
}

function setupAgregarCat() {
  const sel    = document.getElementById('setup-cat-nombre');
  const custom = document.getElementById('setup-cat-custom');
  let nombre   = sel.value === '__custom__' ? custom.value.trim() : sel.value;
  const monto  = parseFloat(document.getElementById('setup-cat-monto').value);

  if (!nombre) { toast('Elige o escribe un nombre.', true); return; }
  if (!monto || monto <= 0) { toast('Ingresa un monto válido.', true); return; }
  if (setupCats[nombre] !== undefined) { toast(`'${nombre}' ya existe.`, true); return; }

  const presupuesto = parseFloat(document.getElementById('setup-presupuesto').value) || 0;
  if (!presupuesto || presupuesto <= 0) { toast('Primero ingresa el presupuesto total.', true); return; }
  const asignado = Object.values(setupCats).reduce((a, b) => parseFloat(a) + parseFloat(b), 0);
  if (asignado + monto > presupuesto + 0.01) {
    toast(`Solo quedan ${fmt(presupuesto - asignado)} por asignar.`, true); return;
  }

  setupCats[nombre] = monto;
  document.getElementById('setup-cat-monto').value = '';
  sel.value = '';
  custom.value = ''; custom.classList.add('hidden');
  actualizarSetupUI();
}

function eliminarCatSetup(nombre) {
  delete setupCats[nombre];
  actualizarSetupUI();
}

document.getElementById('setup-presupuesto')?.addEventListener('input', actualizarSetupUI);

async function ejecutarSetup() {
  const presupuesto = parseFloat(document.getElementById('setup-presupuesto').value);
  if (!presupuesto || presupuesto <= 0) { toast('Ingresa un presupuesto válido.', true); return; }
  if (Object.keys(setupCats).length === 0) { toast('Crea al menos una categoría.', true); return; }
  const asignado = Object.values(setupCats).reduce((a, b) => parseFloat(a) + parseFloat(b), 0);
  const restante = presupuesto - asignado;
  if (restante > 0.5) {
    toast(`Aún quedan ${fmt(restante)} sin asignar.`, true); return;
  }
  try {
    const r = await api().configurar_inicial(presupuesto, setupCats);
    if (!r.ok) { toast(r.msg || 'Error al guardar.', true); return; }
    const nombre = await api().get_nombre_usuario();
    document.getElementById('setup-screen').classList.add('hidden');
    lanzarApp(nombre);
  } catch(e) {
    toast('Error al conectar con el backend: ' + e, true);
  }
}

// ── APP ───────────────────────────────────────────────────────────────────────

function lanzarApp(nombre) {
  document.getElementById('login-screen').classList.add('hidden');
  document.getElementById('setup-screen').classList.add('hidden');
  document.getElementById('app').classList.remove('hidden');
  document.getElementById('hdr-usuario').textContent = nombre;
  document.getElementById('sidebar-usuario').textContent = nombre;
  renderDashboard();
}

// ── DASHBOARD ─────────────────────────────────────────────────────────────────

async function renderDashboard() {
  const s = await api().get_estado();
  // KPIs
  document.getElementById('kpi-total').textContent = fmt(s.presupuesto_total);
  document.getElementById('kpi-gastado').textContent = fmt(s.total_gastado);
  document.getElementById('kpi-disponible').textContent = fmt(s.total_disponible);
  document.getElementById('kpi-disponible').className = 'font-[\'Space_Grotesk\'] text-2xl font-bold ' +
    (s.total_disponible < 0 ? 'text-red-400' : 'text-green-400');
  // Sidebar summary
  document.getElementById('sb-presupuesto').textContent = fmt(s.presupuesto_total);
  document.getElementById('sb-gastado').textContent = fmt(s.total_gastado);
  document.getElementById('sb-disponible').textContent = fmt(s.total_disponible);
  const pct = s.presupuesto_total > 0 ? Math.min(100, s.total_gastado / s.presupuesto_total * 100) : 0;
  const prog = document.getElementById('sb-prog');
  prog.style.width = pct + '%';
  prog.className = 'prog-fill' + (pct > 90 ? ' danger' : pct > 70 ? ' warn' : '');
  // Header badge
  document.getElementById('hdr-estado').textContent = s.total_disponible >= 0 ? '✓ Dentro del presupuesto' : '⚠ Sobregiro';
  document.getElementById('hdr-estado').className = 'tag text-[9px] ' + (s.total_disponible < 0 ? 'danger' : '');
  // Dash title
  document.getElementById('dash-titulo').innerHTML =
    `Hola, <span class="text-green-400">${s.usuario}</span>`;
  // Categories grid
  renderCatsGrid(s.categorias);
}

function renderCatsGrid(cats) {
  const grid = document.getElementById('cats-grid');
  if (!cats.length) { grid.innerHTML = '<p class="text-white/20 text-sm col-span-2">Sin categorías.</p>'; return; }
  grid.innerHTML = cats.map(c => {
    const pct = Math.min(100, c.porcentaje);
    const fillClass = pct > 100 ? 'danger' : pct > 80 ? 'warn' : '';
    const badge = c.disponible < 0
      ? `<span class="tag danger text-[9px]">Sobregiro</span>`
      : c.porcentaje > 80
        ? `<span class="tag warn text-[9px]">⚠ Bajo</span>` : '';
    return `
      <div class="glass rounded-xl p-5 card-hover cursor-default">
        <div class="flex items-start justify-between mb-3">
          <p class="font-['Space_Grotesk'] font-semibold text-white/80 text-sm">${c.nombre}</p>
          ${badge}
        </div>
        <p class="font-['Space_Grotesk'] font-bold text-xl text-white mb-1">${fmt(c.disponible)}</p>
        <p class="text-[10px] text-white/30 mb-3">disponible de ${fmt(c.asignado)}</p>
        <div class="prog-bar">
          <div class="prog-fill ${fillClass}" style="width:${pct}%"></div>
        </div>
        <div class="flex justify-between mt-1.5">
          <span class="text-[9px] text-white/25">Gastado: ${fmt(c.gastado)}</span>
          <span class="text-[9px] text-white/25">${pct.toFixed(0)}%</span>
        </div>
      </div>
    `;
  }).join('');
}

// ── GASTO ─────────────────────────────────────────────────────────────────────

async function renderGasto() {
  const s = await api().get_estado();
  const sel = document.getElementById('gasto-cat');
  sel.innerHTML = s.categorias.map(c => `<option>${c.nombre}</option>`).join('');
  document.getElementById('gasto-fecha').value = hoyStr();
}

async function ejecutarGasto() {
  const cat   = document.getElementById('gasto-cat').value;
  const desc  = document.getElementById('gasto-desc').value;
  const monto = document.getElementById('gasto-monto').value;
  const fecha = document.getElementById('gasto-fecha').value || hoyStr();
  if (!monto || parseFloat(monto) <= 0) { toast('Ingresa un monto válido.', true); return; }
  const r = await api().registrar_gasto(cat, desc, monto, fecha);
  toast(r.msg, !r.ok);
  if (r.ok) {
    document.getElementById('gasto-desc').value = '';
    document.getElementById('gasto-monto').value = '';
    document.getElementById('gasto-fecha').value = hoyStr();
  }
}

// ── MOVER ─────────────────────────────────────────────────────────────────────

async function renderMover() {
  const s = await api().get_estado();
  ['mover-origen','mover-destino'].forEach(id => {
    document.getElementById(id).innerHTML = s.categorias.map(c =>
      `<option value="${c.nombre}">${c.nombre} — ${fmt(c.asignado)} asig.</option>`
    ).join('');
  });
}

async function ejecutarMover() {
  const origen  = document.getElementById('mover-origen').value;
  const destino = document.getElementById('mover-destino').value;
  const monto   = document.getElementById('mover-monto').value;
  if (!monto || parseFloat(monto) <= 0) { toast('Ingresa un monto válido.', true); return; }
  const r = await api().mover_dinero(origen, destino, monto);
  toast(r.msg, !r.ok);
  if (r.ok) document.getElementById('mover-monto').value = '';
}

// ── HISTORIAL ─────────────────────────────────────────────────────────────────

async function renderHistorial() {
  const txs = await api().get_historial();
  const tbody = document.getElementById('historial-tbody');
  const empty = document.getElementById('historial-empty');
  if (!txs.length) {
    tbody.innerHTML = '';
    empty.classList.remove('hidden');
    return;
  }
  empty.classList.add('hidden');
  tbody.innerHTML = txs.map((tx, i) => `
    <tr class="border-b border-white/[.04] hover:bg-white/[.02] transition-colors">
      <td class="px-5 py-3 text-white/25 font-['Space_Grotesk'] text-[10px]">${txs.length - i}</td>
      <td class="px-5 py-3 text-white/50 text-[11px]">${tx.fecha} ${tx.hora}</td>
      <td class="px-5 py-3"><span class="tag text-[9px]">${tx.categoria}</span></td>
      <td class="px-5 py-3 text-white/60 text-[11px]">${tx.descripcion}</td>
      <td class="px-5 py-3 text-right font-['Space_Grotesk'] text-green-400 text-sm font-medium">${fmt(tx.monto)}</td>
    </tr>
  `).join('');
}

// ── PROYECTOS ─────────────────────────────────────────────────────────────────

async function renderProyectos() {
  const proyectos = await api().get_proyectos();
  const grid  = document.getElementById('proyectos-grid');
  const empty = document.getElementById('proyectos-empty');
  if (!proyectos.length) { grid.innerHTML=''; empty.classList.remove('hidden'); return; }
  empty.classList.add('hidden');
  grid.innerHTML = proyectos.map(p => {
    const pct = Math.min(100, p.pct);
    const items = p.items.map(it => {
      const done = it.estado === 'listo';
      return `
        <div class="flex items-center justify-between py-2 border-b border-white/[.04] last:border-0">
          <div class="flex items-center gap-2">
            <span class="material-symbols-outlined text-sm ${done ? 'text-green-400' : 'text-white/20'}">${done ? 'check_circle' : 'radio_button_unchecked'}</span>
            <span class="text-sm ${done ? 'text-white/40 line-through' : 'text-white/70'}">${it.nombre}</span>
          </div>
          <div class="flex items-center gap-2">
            <span class="font-['Space_Grotesk'] text-sm ${done ? 'text-white/30' : 'text-white/60'}">${fmt(it.costo_estimado)}</span>
            ${!done ? `<button onclick="abrirComprarItem('${p.nombre}','${it.nombre}',${it.costo_estimado})" class="btn-primary text-[8px] px-2 py-1">
              <span class="material-symbols-outlined text-xs">shopping_cart</span>
            </button>` : ''}
          </div>
        </div>
      `;
    }).join('');
    return `
      <div class="glass rounded-2xl p-6">
        <div class="flex items-start justify-between mb-4">
          <div>
            <h3 class="font-['Space_Grotesk'] font-bold text-white uppercase tracking-wide">${p.nombre}</h3>
            <p class="text-[10px] text-white/30 mt-0.5">${fmt(p.invertido)} de ${fmt(p.total)}</p>
          </div>
          <div class="flex items-center gap-2">
            <span class="font-['Space_Grotesk'] text-xl font-black text-green-400">${pct.toFixed(0)}%</span>
            <button onclick="abrirAddItem('${p.nombre}')" class="btn-primary text-[8px] px-2 py-1">
              <span class="material-symbols-outlined text-xs">add</span>
            </button>
          </div>
        </div>
        <div class="prog-bar mb-4"><div class="prog-fill" style="width:${pct}%"></div></div>
        <div>${items || '<p class="text-white/20 text-xs py-2">Sin ítems aún.</p>'}</div>
      </div>
    `;
  }).join('');
}

let _itemProyecto = '';
function abrirAddItem(proyecto) {
  _itemProyecto = proyecto;
  document.getElementById('modal-item-proyecto-label').textContent = `Proyecto: ${proyecto}`;
  document.getElementById('item-nombre').value = '';
  document.getElementById('item-costo').value = '';
  openModal('modal-add-item');
}
async function ejecutarAddItem() {
  const nombre = document.getElementById('item-nombre').value.trim();
  const costo  = document.getElementById('item-costo').value;
  if (!nombre || !costo) { toast('Completa todos los campos.', true); return; }
  const r = await api().agregar_item_proyecto(_itemProyecto, nombre, costo);
  toast(r.ok ? `Ítem '${nombre}' agregado.` : r.msg, !r.ok);
  if (r.ok) { closeModal('modal-add-item'); renderProyectos(); }
}

let _comprarProyecto='', _comprarItem='';
async function abrirComprarItem(proyecto, item, costo) {
  _comprarProyecto = proyecto; _comprarItem = item;
  document.getElementById('modal-comprar-label').textContent = `${item} — ${fmt(costo)}`;
  const s = await api().get_estado();
  document.getElementById('comprar-cat').innerHTML = s.categorias.map(c =>
    `<option value="${c.nombre}">${c.nombre} (disp: ${fmt(c.disponible)})</option>`
  ).join('');
  document.getElementById('comprar-fecha').value = hoyStr();
  openModal('modal-comprar-item');
}
async function ejecutarComprarItem() {
  const cat   = document.getElementById('comprar-cat').value;
  const fecha = document.getElementById('comprar-fecha').value || hoyStr();
  const r = await api().comprar_item_proyecto(_comprarProyecto, _comprarItem, cat, fecha);
  toast(r.ok ? `'${_comprarItem}' marcado como listo.` : r.msg, !r.ok);
  if (r.ok) { closeModal('modal-comprar-item'); renderProyectos(); }
}

async function ejecutarNuevoProyecto() {
  const nombre = document.getElementById('nproy-nombre').value.trim();
  if (!nombre) { toast('Nombre vacío.', true); return; }
  const r = await api().crear_proyecto(nombre);
  toast(r.ok ? `Proyecto '${nombre}' creado.` : r.msg, !r.ok);
  if (r.ok) { closeModal('modal-nuevo-proyecto'); document.getElementById('nproy-nombre').value = ''; renderProyectos(); }
}

// ── INGRESOS ──────────────────────────────────────────────────────────────────

async function renderIngresos() {
  const s = await api().get_estado();
  const lista = document.getElementById('ingreso-cats-list');
  lista.innerHTML = s.categorias.map(c => `
    <div class="flex items-center gap-3">
      <span class="text-sm text-white/60 w-36 flex-shrink-0">${c.nombre}</span>
      <input type="number" min="0" placeholder="0"
             class="void-input ingreso-cat-input" data-cat="${c.nombre}"
             oninput="actualizarIngresoRestante()"/>
    </div>
  `).join('');
  actualizarIngresoRestante();
}

function actualizarIngresoRestante() {
  const total = parseFloat(document.getElementById('ingreso-monto').value) || 0;
  const asignado = Array.from(document.querySelectorAll('.ingreso-cat-input'))
    .reduce((s, el) => s + (parseFloat(el.value) || 0), 0);
  const restante = total - asignado;
  const badge = document.getElementById('ingreso-restante');
  badge.textContent = `Restante: ${fmt(restante < 0 ? 0 : restante)}`;
  badge.className = 'tag text-[10px] ' + (restante < 0 ? 'danger' : '');
}

async function ejecutarIngreso() {
  const monto = parseFloat(document.getElementById('ingreso-monto').value);
  const desc  = document.getElementById('ingreso-desc').value;
  if (!monto || monto <= 0) { toast('Ingresa un monto válido.', true); return; }
  const dist = {};
  document.querySelectorAll('.ingreso-cat-input').forEach(el => {
    const v = parseFloat(el.value) || 0;
    if (v > 0) dist[el.dataset.cat] = v;
  });
  const asignado = Object.values(dist).reduce((a,b) => a+b, 0);
  if (Math.abs(asignado - monto) > 1) {
    toast(`Asigna exactamente ${fmt(monto)} a las categorías.`, true); return;
  }
  const r = await api().registrar_ingreso_extra(monto, desc, dist);
  toast(r.msg, !r.ok);
  if (r.ok) {
    document.getElementById('ingreso-monto').value = '';
    document.getElementById('ingreso-desc').value = '';
    renderIngresos();
    renderDashboard();
  }
}

// ── REPORTES ──────────────────────────────────────────────────────────────────

function setRangoMes() {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth();
  const ultimo = new Date(y, m+1, 0).getDate();
  document.getElementById('rep-ini').value = `01/${String(m+1).padStart(2,'0')}/${y}`;
  document.getElementById('rep-fin').value = `${ultimo}/${String(m+1).padStart(2,'0')}/${y}`;
}
function setRangoQuincena() {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
  if (d <= 15) {
    document.getElementById('rep-ini').value = `01/${String(m+1).padStart(2,'0')}/${y}`;
    document.getElementById('rep-fin').value = `15/${String(m+1).padStart(2,'0')}/${y}`;
  } else {
    const ultimo = new Date(y, m+1, 0).getDate();
    document.getElementById('rep-ini').value = `16/${String(m+1).padStart(2,'0')}/${y}`;
    document.getElementById('rep-fin').value = `${ultimo}/${String(m+1).padStart(2,'0')}/${y}`;
  }
}

async function ejecutarReporte() {
  const ini = document.getElementById('rep-ini').value;
  const fin = document.getElementById('rep-fin').value;
  const r = await api().get_reporte(ini, fin);
  const result  = document.getElementById('rep-result');
  const empty   = document.getElementById('rep-empty');
  if (!r.ok) { toast(r.msg, true); return; }
  if (r.count === 0) {
    result.classList.add('hidden'); empty.classList.remove('hidden'); return;
  }
  empty.classList.add('hidden');
  result.classList.remove('hidden');
  document.getElementById('rep-total').textContent = fmt(r.total);
  document.getElementById('rep-count').textContent = r.count;
  const catsDiv = document.getElementById('rep-cats');
  catsDiv.innerHTML = Object.entries(r.por_cat).sort((a,b) => b[1].total - a[1].total).map(([cat, data]) => {
    const pct = r.total > 0 ? (data.total / r.total * 100).toFixed(1) : 0;
    return `
      <div class="glass rounded-xl p-5">
        <div class="flex items-center justify-between mb-2">
          <div class="flex items-center gap-2">
            <span class="tag text-[9px]">${cat}</span>
            <span class="text-white/30 text-[10px]">${data.count} transacciones</span>
          </div>
          <div class="text-right">
            <span class="font-['Space_Grotesk'] text-white font-bold">${fmt(data.total)}</span>
            <span class="text-white/30 text-[10px] ml-2">${pct}%</span>
          </div>
        </div>
        <div class="prog-bar"><div class="prog-fill" style="width:${pct}%"></div></div>
      </div>
    `;
  }).join('');
}

// ── NUEVA CATEGORÍA ───────────────────────────────────────────────────────────

async function ejecutarNuevaCat() {
  const nombre = document.getElementById('ncat-nombre').value.trim();
  const monto  = document.getElementById('ncat-monto').value || '0';
  if (!nombre) { toast('Nombre vacío.', true); return; }
  const r = await api().agregar_categoria(nombre, monto);
  toast(r.ok ? `Categoría '${nombre}' creada.` : r.msg, !r.ok);
  if (r.ok) {
    closeModal('modal-nueva-cat');
    document.getElementById('ncat-nombre').value = '';
    document.getElementById('ncat-monto').value = '';
    renderDashboard();
  }
}

// ── Init ──────────────────────────────────────────────────────────────────────

window.addEventListener('pywebviewready', () => {
  // Pre-fill date
  document.getElementById('gasto-fecha') && (document.getElementById('gasto-fecha').value = hoyStr());
  setRangoMes();
});
</script>
</body>
</html>
"""


# ── Lanzador ──────────────────────────────────────────────────────────────────

def main():
    api = BudgetlyAPI()
    window = webview.create_window(
        title="Budgetly v3.0",
        html=HTML,
        js_api=api,
        width=1280,
        height=820,
        min_size=(960, 640),
        background_color="#000000",
    )
    webview.start(debug=False)


if __name__ == "__main__":
    main()