# ╔══════════════════════════════════════════════════════════════════╗
#  ║              B U D G E T L Y  v3.0                              ║
#  ║    Gestor de Presupuesto Mensual — Consola                      ║
#  ║    Persistencia JSON | Usuarios | Reportes | Fechas             ║
#  ╚══════════════════════════════════════════════════════════════════╝
#  Módulos estándar: datetime, json, os

import json
import os
from datetime import datetime, date

# ══════════════════════════════════════════════════════════════
#  VARIABLES PRINCIPALES
# ══════════════════════════════════════════════════════════════

nombre_usuario   = ""      # Nombre del usuario activo
archivo_datos    = ""      # Ruta al JSON del usuario

presupuesto_total = 0.0

# Diccionario de categorías
# { "Nombre": {"asignado": float, "gastado": float} }
# disponible = asignado - gastado  (calculado siempre, nunca almacenado)
categorias = {}

# Lista de transacciones
# Cada elemento: {"fecha": "DD/MM/YYYY", "hora": "HH:MM", "categoria": str,
#                 "descripcion": str, "monto": float}
historial = []

# Lista de proyectos
# Cada elemento: {"nombre": str, "items": [
#     {"nombre": str, "costo_estimado": float, "estado": "pendiente"|"listo"}
# ]}
proyectos = []

CATEGORIAS_PREDEFINIDAS = [
    "Alimentación", "Transporte", "Vivienda",
    "Entretenimiento", "Salud", "Educación", "Ahorro", "Otro"
]

FORMATO_FECHA    = "%d/%m/%Y"
FORMATO_DATETIME = "%d/%m/%Y %H:%M"


# ══════════════════════════════════════════════════════════════
#  UTILIDADES DE INTERFAZ
# ══════════════════════════════════════════════════════════════

def linea(char="─", ancho=60):
    print(char * ancho)

def titulo(texto):
    linea("═")
    print(f"  {texto}")
    linea("═")

def subtitulo(texto):
    linea()
    print(f"  {texto}")
    linea()

def fmt(valor):
    return f"$ {valor:,.2f}"

def disponible_cat(cat):
    return categorias[cat]["asignado"] - categorias[cat]["gastado"]

def pedir_numero(mensaje, permitir_negativo=False):
    """Lee un float del usuario de forma segura. Retorna float o None."""
    entrada = input(mensaje).strip()
    es_negativo = entrada.startswith("-")
    limpia = entrada.replace("-", "", 1).replace(".", "", 1)
    if limpia.isdigit() and limpia != "":
        valor = float(entrada)
        if valor == 0:
            print("  ❌ El valor no puede ser cero.")
            return None
        if es_negativo and not permitir_negativo:
            print("  ❌ No se permiten valores negativos aquí.")
            return None
        return abs(valor) if not permitir_negativo else valor
    print("  ❌ Ingresa un número válido (ej: 150000 o 75.50).")
    return None

def pedir_entero(mensaje, minimo, maximo):
    """Lee un entero entre minimo y maximo. Retorna int o None."""
    entrada = input(mensaje).strip()
    if entrada.isdigit():
        n = int(entrada)
        if minimo <= n <= maximo:
            return n
    print(f"  ❌ Elige un número entre {minimo} y {maximo}.")
    return None

def pedir_fecha(mensaje_default):
    """
    Ofrece la fecha actual como predeterminada.
    Permite ingresar una fecha distinta para registros retroactivos.
    Retorna un objeto date.
    """
    hoy = date.today()
    print(f"  Fecha [{hoy.strftime(FORMATO_FECHA)}] — Enter para usar hoy, o escribe DD/MM/AAAA:")
    entrada = input(f"  {mensaje_default}: ").strip()

    if entrada == "":
        return hoy

    # Intentar parsear la fecha manual
    partes = entrada.split("/")
    if len(partes) == 3 and all(p.isdigit() for p in partes):
        dia, mes, anio = int(partes[0]), int(partes[1]), int(partes[2])
        # Validar rangos básicos
        if 1 <= dia <= 31 and 1 <= mes <= 12 and 2000 <= anio <= 2099:
            try:
                return date(anio, mes, dia)
            except ValueError:
                pass
    print(f"  ⚠️  Fecha inválida, se usará la fecha actual ({hoy.strftime(FORMATO_FECHA)}).")
    return hoy

def _seleccionar_categoria(mensaje):
    """Muestra lista numerada de categorías y retorna el nombre elegido o None."""
    if not categorias:
        print("  ❌ No hay categorías registradas.")
        return None
    nombres = list(categorias.keys())
    for i, nombre in enumerate(nombres, 1):
        disp = disponible_cat(nombre)
        marca = " 🚨" if disp < 0 else ""
        print(f"  {i}. {nombre:<22} Disp: {fmt(disp)}{marca}")
    idx = pedir_entero(mensaje, 1, len(nombres))
    return None if idx is None else nombres[idx - 1]


# ══════════════════════════════════════════════════════════════
#  PERSISTENCIA JSON
# ══════════════════════════════════════════════════════════════

def _ruta_archivo(nombre):
    nombre_limpio = nombre.strip().lower().replace(" ", "_")
    return f"usuario_{nombre_limpio}.json"

def guardar():
    """Serializa todo el estado en el JSON del usuario."""
    datos = {
        "presupuesto_total": presupuesto_total,
        "categorias": categorias,
        "historial": historial,
        "proyectos": proyectos
    }
    with open(archivo_datos, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)

def cargar():
    """Carga el JSON del usuario en las variables globales."""
    global presupuesto_total, categorias, historial, proyectos
    with open(archivo_datos, "r", encoding="utf-8") as f:
        datos = json.load(f)
    presupuesto_total = datos.get("presupuesto_total", 0.0)
    categorias        = datos.get("categorias", {})
    historial         = datos.get("historial", [])
    proyectos         = datos.get("proyectos", [])


# ══════════════════════════════════════════════════════════════
#  INICIO DE SESIÓN
# ══════════════════════════════════════════════════════════════

def inicio_sesion():
    """Pide el nombre del usuario y carga o crea su archivo de datos."""
    global nombre_usuario, archivo_datos

    titulo("💰  BUDGETLY v3.0 — Inicio de Sesión")
    while True:
        nombre = input("  Ingresa tu nombre de usuario: ").strip()
        if nombre:
            nombre_usuario = nombre
            archivo_datos  = _ruta_archivo(nombre)
            break
        print("  ❌ El nombre no puede estar vacío.")

    if os.path.exists(archivo_datos):
        cargar()
        print(f"\n  ✅ ¡Bienvenido de vuelta, {nombre_usuario}!")
        print(f"  📂 Datos cargados desde '{archivo_datos}'.")
    else:
        print(f"\n  👋 ¡Hola, {nombre_usuario}! Parece que eres nuevo.")
        print(f"  📂 Se creará el archivo '{archivo_datos}'.")
        configurar_presupuesto_inicial()
        guardar()


# ══════════════════════════════════════════════════════════════
#  CONFIGURACIÓN INICIAL
# ══════════════════════════════════════════════════════════════

def configurar_presupuesto_inicial():
    global presupuesto_total
    subtitulo("Configuración inicial del presupuesto")

    while True:
        monto = pedir_numero("  Presupuesto mensual total: $ ")
        if monto:
            presupuesto_total = monto
            print(f"  ✅ Presupuesto: {fmt(presupuesto_total)}\n")
            break

    _flujo_crear_categorias(presupuesto_total)

def _flujo_crear_categorias(monto_a_asignar):
    """
    Crea categorías distribuyendo un monto dado.
    Reutilizado en configuración inicial y en ingresos extra.
    """
    restante = round(monto_a_asignar, 2)
    print(f"\n  Distribuye {fmt(monto_a_asignar)} en categorías (suma = 100%).\n")

    while True:
        print(f"\n  📊 Por asignar: {fmt(restante)}")
        print("\n  Categorías disponibles:")
        for i, c in enumerate(CATEGORIAS_PREDEFINIDAS, 1):
            print(f"    {i}. {c}")
        print(f"    {len(CATEGORIAS_PREDEFINIDAS) + 1}. Nombre personalizado")

        entrada = input("\n  Elige número (o 'listo'): ").strip()

        if entrada.lower() == "listo":
            if not categorias:
                print("  ❌ Crea al menos una categoría.")
                continue
            if round(restante, 2) != 0.0:
                print(f"  ❌ Aún quedan {fmt(restante)} sin asignar.")
                continue
            print("  ✅ Categorías listas.")
            break

        if not entrada.isdigit():
            print("  ❌ Ingresa un número o 'listo'.")
            continue

        n = int(entrada)
        if 1 <= n <= len(CATEGORIAS_PREDEFINIDAS):
            nombre = CATEGORIAS_PREDEFINIDAS[n - 1]
        elif n == len(CATEGORIAS_PREDEFINIDAS) + 1:
            nombre = input("  Nombre personalizado: ").strip()
            if not nombre:
                print("  ❌ El nombre no puede estar vacío.")
                continue
        else:
            print("  ❌ Opción fuera de rango.")
            continue

        if nombre in categorias:
            print(f"  ❌ '{nombre}' ya existe.")
            continue

        monto = pedir_numero(f"  Monto para '{nombre}' (máx {fmt(restante)}): $ ")
        if monto is None:
            continue
        if round(monto, 2) > round(restante, 2):
            print(f"  ❌ Solo quedan {fmt(restante)}.")
            continue

        categorias[nombre] = {"asignado": monto, "gastado": 0.0}
        restante = round(restante - monto, 2)
        print(f"  ✅ '{nombre}': {fmt(monto)}. Restante: {fmt(restante)}")


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 1 — RESUMEN DEL PRESUPUESTO
# ══════════════════════════════════════════════════════════════

def ver_resumen():
    titulo(f"📋  RESUMEN — {nombre_usuario}")

    total_asig  = sum(c["asignado"] for c in categorias.values())
    total_gast  = sum(c["gastado"]  for c in categorias.values())
    total_disp  = total_asig - total_gast

    print(f"  Presupuesto total  : {fmt(presupuesto_total)}")
    print(f"  Total asignado     : {fmt(total_asig)}")
    print(f"  Total gastado      : {fmt(total_gast)}")
    print(f"  Total disponible   : {fmt(total_disp)}")
    linea()
    print(f"  {'Categoría':<22} {'Asignado':>12} {'Gastado':>12} {'Disponible':>12}")
    linea()

    alertas = []
    for nombre, d in categorias.items():
        disp  = d["asignado"] - d["gastado"]
        marca = ""
        if disp < 0:
            marca = " 🚨"
            alertas.append(nombre)
        elif d["asignado"] > 0 and (disp / d["asignado"]) < 0.15:
            marca = " ⚠️"
        print(f"  {nombre:<22} {fmt(d['asignado']):>12} {fmt(d['gastado']):>12} {fmt(disp):>12}{marca}")

    linea()
    if alertas:
        print(f"\n  🚨 SOBREGIRO en: {', '.join(alertas)}")
    else:
        print("  ✅ Sin sobregirios.")


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 2 — REGISTRAR GASTO
# ══════════════════════════════════════════════════════════════

def registrar_gasto():
    titulo("💸  REGISTRAR GASTO")

    cat = _seleccionar_categoria("  ¿En qué categoría? Nº: ")
    if cat is None:
        return

    descripcion = input("  Descripción del gasto: ").strip()
    if not descripcion:
        descripcion = "(Sin descripción)"

    monto = pedir_numero("  Monto: $ ")
    if monto is None:
        return

    fecha_tx = pedir_fecha("Fecha del gasto")
    _aplicar_gasto(cat, descripcion, monto, fecha_tx)
    guardar()

def _aplicar_gasto(cat, descripcion, monto, fecha_obj=None):
    """Registra el gasto en la categoría y lo guarda en el historial."""
    if fecha_obj is None:
        fecha_obj = date.today()

    categorias[cat]["gastado"] = round(categorias[cat]["gastado"] + monto, 2)
    disp = disponible_cat(cat)

    ahora = datetime.now().strftime("%H:%M")
    historial.append({
        "fecha":       fecha_obj.strftime(FORMATO_FECHA),
        "hora":        ahora,
        "categoria":   cat,
        "descripcion": descripcion,
        "monto":       monto
    })

    print(f"\n  ✅ Gasto registrado en '{cat}'.")
    print(f"     Asignado: {fmt(categorias[cat]['asignado'])}  |  "
          f"Gastado: {fmt(categorias[cat]['gastado'])}  |  "
          f"Disponible: {fmt(disp)}")
    if disp < 0:
        print(f"  🚨 SOBREGIRO de {fmt(abs(disp))} en '{cat}'.")


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 3 — MOVER DINERO ENTRE CATEGORÍAS
# ══════════════════════════════════════════════════════════════

def mover_dinero():
    titulo("🔀  MOVER DINERO ENTRE CATEGORÍAS")
    print("  Solo se mueve el monto Asignado (no afecta lo ya Gastado).\n")

    print("  ORIGEN (de donde se quitará):")
    origen = _seleccionar_categoria("  Origen Nº: ")
    if origen is None:
        return

    print(f"\n  DESTINO (a donde irá):")
    destino = _seleccionar_categoria("  Destino Nº: ")
    if destino is None:
        return

    if origen == destino:
        print("  ❌ Origen y destino deben ser distintos.")
        return

    asig_origen = categorias[origen]["asignado"]
    print(f"\n  Asignado en '{origen}': {fmt(asig_origen)}")
    monto = pedir_numero(f"  ¿Cuánto mover hacia '{destino}'? $ ")
    if monto is None:
        return

    if round(monto, 2) > round(asig_origen, 2):
        print(f"  ❌ '{origen}' solo tiene {fmt(asig_origen)} asignados.")
        return

    categorias[origen]["asignado"]  = round(categorias[origen]["asignado"]  - monto, 2)
    categorias[destino]["asignado"] = round(categorias[destino]["asignado"] + monto, 2)

    print(f"\n  ✅ {fmt(monto)} movidos: '{origen}' → '{destino}'.")
    print(f"     '{origen}' asignado: {fmt(categorias[origen]['asignado'])}")
    print(f"     '{destino}' asignado: {fmt(categorias[destino]['asignado'])}")
    guardar()


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 4 — HISTORIAL DE GASTOS
# ══════════════════════════════════════════════════════════════

def ver_historial():
    titulo("📜  HISTORIAL DE TRANSACCIONES")

    if not historial:
        print("  Sin transacciones aún.")
        return

    print(f"  {'#':<4} {'Fecha':<12} {'Hora':<7} {'Categoría':<18} {'Descripción':<22} {'Monto':>10}")
    linea()
    for i, tx in enumerate(historial, 1):
        desc = tx["descripcion"][:20] + ".." if len(tx["descripcion"]) > 22 else tx["descripcion"]
        print(f"  {i:<4} {tx['fecha']:<12} {tx['hora']:<7} {tx['categoria']:<18} {desc:<22} {fmt(tx['monto']):>10}")
    linea()
    total = sum(tx["monto"] for tx in historial)
    print(f"  {'Total acumulado':>65}  {fmt(total):>10}")


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 5 — PROYECTOS / METAS DE AHORRO
# ══════════════════════════════════════════════════════════════

def menu_proyectos():
    while True:
        titulo("🎯  MIS PROYECTOS / METAS DE AHORRO")

        if proyectos:
            for i, p in enumerate(proyectos, 1):
                total_c = sum(it["costo_estimado"] for it in p["items"])
                inv     = sum(it["costo_estimado"] for it in p["items"] if it["estado"] == "listo")
                pct     = (inv / total_c * 100) if total_c > 0 else 0
                barra   = int(pct / 10)
                print(f"  {i}. {p['nombre']:<25} {fmt(inv):>10}/{fmt(total_c):>10} "
                      f"[{'█'*barra}{'░'*(10-barra)}] {pct:.0f}%")
        else:
            print("  Sin proyectos aún.")

        linea()
        print("  1. Crear proyecto   2. Gestionar proyecto   3. Volver")
        linea()

        op = pedir_entero("  Opción: ", 1, 3)
        if op == 1:
            _crear_proyecto()
        elif op == 2:
            _gestionar_proyecto()
        elif op == 3:
            break

def _crear_proyecto():
    subtitulo("Nuevo Proyecto")
    nombre = input("  Nombre del proyecto: ").strip()
    if not nombre:
        print("  ❌ Nombre vacío.")
        return
    proyectos.append({"nombre": nombre, "items": []})
    guardar()
    print(f"  ✅ Proyecto '{nombre}' creado.")

def _gestionar_proyecto():
    if not proyectos:
        print("  ❌ Sin proyectos.")
        return
    subtitulo("Selecciona proyecto")
    for i, p in enumerate(proyectos, 1):
        print(f"  {i}. {p['nombre']}")
    idx = pedir_entero("  Nº proyecto: ", 1, len(proyectos))
    if idx is None:
        return
    proyecto = proyectos[idx - 1]

    while True:
        _mostrar_detalle_proyecto(proyecto)
        print("  1. Agregar ítem   2. Comprar ítem   3. Volver")
        linea()
        op = pedir_entero("  Opción: ", 1, 3)
        if op == 1:
            _agregar_item(proyecto)
        elif op == 2:
            _comprar_item(proyecto)
        elif op == 3:
            break

def _mostrar_detalle_proyecto(proyecto):
    titulo(f"🎯  {proyecto['nombre']}")
    if not proyecto["items"]:
        print("  Sin ítems.\n")
        return
    total_c = sum(it["costo_estimado"] for it in proyecto["items"])
    inv     = sum(it["costo_estimado"] for it in proyecto["items"] if it["estado"] == "listo")
    pct     = (inv / total_c * 100) if total_c > 0 else 0
    barra   = int(pct / 5)

    print(f"  {'#':<4} {'Ítem':<26} {'Costo':>12}  Estado")
    linea()
    for i, it in enumerate(proyecto["items"], 1):
        icono = "✅" if it["estado"] == "listo" else "⏳"
        print(f"  {i:<4} {it['nombre']:<26} {fmt(it['costo_estimado']):>12}  {icono} {it['estado'].capitalize()}")
    linea()
    print(f"  Costo total    : {fmt(total_c)}")
    print(f"  Invertido      : {fmt(inv)}")
    print(f"  Progreso       : [{'█'*barra}{'░'*(20-barra)}] {pct:.1f}%\n")

def _agregar_item(proyecto):
    subtitulo(f"Ítem → '{proyecto['nombre']}'")
    nombre = input("  Nombre del ítem: ").strip()
    if not nombre:
        print("  ❌ Nombre vacío.")
        return
    costo = pedir_numero("  Costo estimado: $ ")
    if costo is None:
        return
    proyecto["items"].append({"nombre": nombre, "costo_estimado": costo, "estado": "pendiente"})
    guardar()
    print(f"  ✅ Ítem '{nombre}' agregado.")

def _comprar_item(proyecto):
    pendientes = [it for it in proyecto["items"] if it["estado"] == "pendiente"]
    if not pendientes:
        print("  ✅ Todos los ítems están listos.")
        return
    subtitulo("Comprar ítem")
    for i, it in enumerate(pendientes, 1):
        print(f"  {i}. {it['nombre']:<26} {fmt(it['costo_estimado'])}")
    idx = pedir_entero("  ¿Qué ítem? Nº: ", 1, len(pendientes))
    if idx is None:
        return
    item = pendientes[idx - 1]
    print(f"\n  '{item['nombre']}' cuesta {fmt(item['costo_estimado'])}.")
    print("  ¿De qué categoría saldrá el dinero?\n")
    cat = _seleccionar_categoria("  Categoría Nº: ")
    if cat is None:
        return
    fecha_tx = pedir_fecha("Fecha de compra")
    desc = f"Proyecto '{proyecto['nombre']}' — {item['nombre']}"
    _aplicar_gasto(cat, desc, item["costo_estimado"], fecha_tx)
    item["estado"] = "listo"
    guardar()
    print(f"  🎉 '{item['nombre']}' marcado como LISTO.")


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 6 — INGRESO EXTRA
# ══════════════════════════════════════════════════════════════

def registrar_ingreso_extra():
    global presupuesto_total
    titulo("➕  REGISTRAR INGRESO EXTRA")

    monto = pedir_numero("  Monto del ingreso extra: $ ")
    if monto is None:
        return

    descripcion = input("  Descripción (ej: bono, freelance): ").strip()
    presupuesto_total = round(presupuesto_total + monto, 2)

    print(f"\n  ✅ Ingreso de {fmt(monto)} registrado. ({descripcion})")
    print(f"  Nuevo presupuesto total: {fmt(presupuesto_total)}")
    print(f"\n  Ahora asigna {fmt(monto)} a las categorías existentes:\n")

    restante = round(monto, 2)
    while round(restante, 2) > 0:
        print(f"\n  💵 Por asignar: {fmt(restante)}")
        cat = _seleccionar_categoria("  Categoría destino Nº: ")
        if cat is None:
            continue
        asignar = pedir_numero(f"  ¿Cuánto a '{cat}'? (máx {fmt(restante)}): $ ")
        if asignar is None:
            continue
        if round(asignar, 2) > round(restante, 2):
            print(f"  ❌ Máximo disponible: {fmt(restante)}.")
            continue
        categorias[cat]["asignado"] = round(categorias[cat]["asignado"] + asignar, 2)
        restante = round(restante - asignar, 2)
        print(f"  ✅ '{cat}' ahora tiene {fmt(categorias[cat]['asignado'])} asignados.")

    print("  ✅ Ingreso distribuido completamente.")
    guardar()


# ══════════════════════════════════════════════════════════════
#  OPCIÓN 7 — REPORTES Y ESTADÍSTICAS
# ══════════════════════════════════════════════════════════════

def _parsear_fecha(fecha_str):
    """Convierte 'DD/MM/YYYY' a objeto date. Retorna None si falla."""
    partes = fecha_str.split("/")
    if len(partes) == 3 and all(p.isdigit() for p in partes):
        try:
            return date(int(partes[2]), int(partes[1]), int(partes[0]))
        except ValueError:
            pass
    return None

def _filtrar_historial(fecha_inicio, fecha_fin):
    """Filtra las transacciones entre dos objetos date (inclusive)."""
    resultado = []
    for tx in historial:
        fecha_tx = _parsear_fecha(tx["fecha"])
        if fecha_tx and fecha_inicio <= fecha_tx <= fecha_fin:
            resultado.append(tx)
    return resultado

def _obtener_rango():
    """
    Submenú para elegir el tipo de filtro temporal.
    Retorna (fecha_inicio, fecha_fin, etiqueta) o None si cancela.
    """
    hoy = date.today()

    subtitulo("Selecciona el período")
    print("  1. Mes actual")
    print("  2. Quincena actual")
    print("  3. Rango personalizado")
    print("  4. Volver")
    linea()

    op = pedir_entero("  Opción: ", 1, 4)
    if op is None or op == 4:
        return None

    if op == 1:
        # Del 1 al último día del mes actual
        if hoy.month == 12:
            ultimo_dia = date(hoy.year + 1, 1, 1).replace(day=1)
            # último día de diciembre
            import calendar
            ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
        else:
            import calendar
            ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
        f_ini = date(hoy.year, hoy.month, 1)
        f_fin = date(hoy.year, hoy.month, ultimo)
        etiqueta = f"Mes actual ({f_ini.strftime(FORMATO_FECHA)} — {f_fin.strftime(FORMATO_FECHA)})"
        return f_ini, f_fin, etiqueta

    elif op == 2:
        # Quincena: 1-15 o 16-fin de mes
        import calendar
        ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
        if hoy.day <= 15:
            f_ini = date(hoy.year, hoy.month, 1)
            f_fin = date(hoy.year, hoy.month, 15)
            etiqueta = f"Primera quincena ({f_ini.strftime(FORMATO_FECHA)} — {f_fin.strftime(FORMATO_FECHA)})"
        else:
            f_ini = date(hoy.year, hoy.month, 16)
            f_fin = date(hoy.year, hoy.month, ultimo)
            etiqueta = f"Segunda quincena ({f_ini.strftime(FORMATO_FECHA)} — {f_fin.strftime(FORMATO_FECHA)})"
        return f_ini, f_fin, etiqueta

    elif op == 3:
        # Rango libre
        print("\n  Fecha INICIO (DD/MM/AAAA):")
        ini_str = input("  → ").strip()
        f_ini = _parsear_fecha(ini_str)
        if f_ini is None:
            print("  ❌ Fecha de inicio inválida.")
            return None

        print("  Fecha FIN (DD/MM/AAAA):")
        fin_str = input("  → ").strip()
        f_fin = _parsear_fecha(fin_str)
        if f_fin is None:
            print("  ❌ Fecha de fin inválida.")
            return None

        if f_ini > f_fin:
            print("  ❌ La fecha de inicio no puede ser posterior a la de fin.")
            return None

        etiqueta = f"Rango {f_ini.strftime(FORMATO_FECHA)} — {f_fin.strftime(FORMATO_FECHA)}"
        return f_ini, f_fin, etiqueta

    return None

def _mostrar_reporte(txs, etiqueta):
    """Muestra resumen por categoría y ofrece drill-down."""
    titulo(f"📊  REPORTE: {etiqueta}")

    if not txs:
        print("  Sin transacciones en este período.")
        return

    # Agrupar por categoría
    por_cat = {}
    for tx in txs:
        cat = tx["categoria"]
        if cat not in por_cat:
            por_cat[cat] = []
        por_cat[cat].append(tx)

    total_periodo = sum(tx["monto"] for tx in txs)

    print(f"  {'Categoría':<22} {'Transacciones':>15} {'Total Gastado':>14}")
    linea()
    cats_lista = list(por_cat.keys())
    for i, cat in enumerate(cats_lista, 1):
        grupo = por_cat[cat]
        subtotal = sum(tx["monto"] for tx in grupo)
        print(f"  {i}. {cat:<20} {len(grupo):>15} {fmt(subtotal):>14}")
    linea()
    print(f"  {'TOTAL DEL PERÍODO':<22} {len(txs):>15} {fmt(total_periodo):>14}")

    # ── Drill-down ──────────────────────────────────────────
    print(f"\n  ¿Ver detalle de alguna categoría?")
    print(f"  Escribe el número (1–{len(cats_lista)}) o Enter para salir:")
    entrada = input("  → ").strip()

    if not entrada.isdigit():
        return
    n = int(entrada)
    if not (1 <= n <= len(cats_lista)):
        print("  ❌ Número fuera de rango.")
        return

    cat_sel = cats_lista[n - 1]
    detalle = sorted(por_cat[cat_sel], key=lambda t: (_parsear_fecha(t["fecha"]) or date.min, t["hora"]))

    subtitulo(f"Detalle de '{cat_sel}' — {etiqueta}")
    print(f"  {'Fecha':<12} {'Hora':<7} {'Descripción':<30} {'Monto':>12}")
    linea()
    for tx in detalle:
        desc = tx["descripcion"][:28] + ".." if len(tx["descripcion"]) > 30 else tx["descripcion"]
        print(f"  {tx['fecha']:<12} {tx['hora']:<7} {desc:<30} {fmt(tx['monto']):>12}")
    linea()
    subtotal = sum(tx["monto"] for tx in detalle)
    print(f"  {'Subtotal':>52} {fmt(subtotal):>12}")

def menu_reportes():
    while True:
        titulo("📊  REPORTES Y ESTADÍSTICAS")
        rango = _obtener_rango()
        if rango is None:
            break
        f_ini, f_fin, etiqueta = rango
        txs = _filtrar_historial(f_ini, f_fin)
        _mostrar_reporte(txs, etiqueta)
        input("\n  [Enter para continuar]")


# ══════════════════════════════════════════════════════════════
#  MENÚ PRINCIPAL
# ══════════════════════════════════════════════════════════════

def menu_principal():
    while True:
        titulo(f"🏠  BUDGETLY v3.0  —  {nombre_usuario}")
        gast  = sum(c["gastado"]  for c in categorias.values())
        asig  = sum(c["asignado"] for c in categorias.values())
        disp  = asig - gast
        print(f"  Presupuesto: {fmt(presupuesto_total)}  |  Gastado: {fmt(gast)}  |  Disponible: {fmt(disp)}")
        linea()
        print("  1. 📋  Ver resumen del presupuesto")
        print("  2. 💸  Registrar un gasto")
        print("  3. 🔀  Mover dinero entre categorías")
        print("  4. 📜  Ver historial de gastos")
        print("  5. 🎯  Mis Proyectos / Metas de Ahorro")
        print("  6. ➕  Registrar ingreso extra")
        print("  7. 📊  Reportes y Estadísticas")
        print("  8. 🚪  Salir")
        linea()

        op = pedir_entero("  Opción: ", 1, 8)
        if op is None:
            continue

        print()
        if   op == 1: ver_resumen()
        elif op == 2: registrar_gasto()
        elif op == 3: mover_dinero()
        elif op == 4: ver_historial()
        elif op == 5: menu_proyectos()
        elif op == 6: registrar_ingreso_extra()
        elif op == 7: menu_reportes()
        elif op == 8:
            guardar()
            print(f"  💾 Datos guardados en '{archivo_datos}'.")
            print(f"  👋 ¡Hasta luego, {nombre_usuario}!\n")
            break

        if op != 8:
            input("\n  [Enter para continuar]")


# ══════════════════════════════════════════════════════════════
#  PUNTO DE ENTRADA
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    inicio_sesion()
    menu_principal()
