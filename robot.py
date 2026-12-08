import os
import json
import time
import unicodedata
import requests

TICKET = os.environ.get("TICKET_MP", "").strip()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("CHAT_ID", "").strip()

# --- CONFIGURACIÓN 1: ALL SERVICE PATAGONIA (Aysén + Palena) ---
PALABRAS_ALL_SERVICE = [
    "obra menor", "obras menores", "construccion", "construcción",
    "mantencion", "mantención", "gasfiteria", "gasfitería", "electricidad",
    "transporte", "traslado", "flete", "arriendo vehiculo", "arriendo vehículo"
]
COMUNAS_PALENA_EXACTAS = {"chaiten", "palena", "futaleufu"}

# --- CONFIGURACIÓN 2: SUBLIME ESTAMPA SPA (Todo Chile - Filtro Copulativo) ---
RUBRO_IMPRESION = [
    "impresora", "impresoras", "multifuncional", "multifuncionales",
    "fotocopiadora", "fotocopiadoras", "impresion", "impresión",
    "copiado", "reprografia", "reprografía"
]
ACCION_ARRIENDO = [
    "arriendo", "arrendamiento", "leasing", "outsourcing", "servicio integral"
]

ARCHIVO_HISTORIAL = "enviados.json"

def normalizar(texto):
    if not texto:
        return ""
    texto = str(texto).lower().strip()
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )

def es_territorio_all_service(region, comuna):
    reg = normalizar(region)
    com = normalizar(comuna)
    
    # 1. Toda la Región de Aysén (código 11 o nombre)
    if reg == "11" or "aysen" in reg:
        return True
        
    # 2. En Región de Los Lagos (código 10 o nombre), SOLO las 3 comunas de Palena
    if reg == "10" or "lagos" in reg:
        return any(c in com for c in COMUNAS_PALENA_EXACTAS)
        
    return False

def coincide_all_service(texto):
    txt = normalizar(texto)
    return any(normalizar(p) in txt for p in PALABRAS_ALL_SERVICE)

def coincide_sublime_estampa(texto):
    txt = normalizar(texto)
    # Exige de forma copulativa (Y): rubro de impresión + modalidad de arriendo
    tiene_rubro = any(normalizar(r) in txt for r in RUBRO_IMPRESION)
    tiene_arriendo = any(normalizar(a) in txt for a in ACCION_ARRIENDO)
    return tiene_rubro and tiene_arriendo

def cargar_historial():
    if os.path.exists(ARCHIVO_HISTORIAL):
        with open(ARCHIVO_HISTORIAL, "r") as f:
            return set(json.load(f))
    return set()

def guardar_historial(historial):
    with open(ARCHIVO_HISTORIAL, "w") as f:
        json.dump(list(historial), f)

def enviar_telegram(mensaje):
    dominio_tg = "api.telegram" + ".org"
    url = f"https://{dominio_tg}/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": mensaje,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    res = requests.post(url, data=payload, timeout=30)
    if res.status_code != 200:
        print("Error enviando a Telegram:", res.text)

def revisar_compra_agil(historial):
    dominio_v2 = "api2.mercadopublico" + ".cl"
    url = f"https://{dominio_v2}/v2/compra-agil"
    headers = {"ticket": TICKET}
    
    # Consulta nacional para Sublime Estampa y regional para All Service
    params = [
        ("estado", "publicada"),
        ("ordenar_por", "FechaPublicacion")
    ]
    
    nuevas_ca = 0
    try:
        res = requests.get(url, headers=headers, params=params, timeout=30)
        if res.status_code != 200:
            print("Aviso API Compra Ágil:", res.status_code)
            return 0
            
        datos = res.json()
        lista = datos.get("resultados") or datos.get("Listado") or datos.get("data") or []
        
        for item in lista:
            codigo = str(item.get("codigo") or item.get("CodigoExterno") or "")
            if not codigo or codigo in historial:
                continue
                
            nombre = str(item.get("nombre") or item.get("Nombre") or "")
            descripcion = str(item.get("descripcion") or "")
            cierre = str(item.get("fecha_cierre") or item.get("FechaCierre") or "")
            
            inst = item.get("institucion") or {}
            if isinstance(inst, dict):
                region_id = str(inst.get("region") or "")
                nombre_inst = str(inst.get("nombre") or "")
                comuna_inst = str(inst.get("comuna") or "")
            else:
                region_id = str(item.get("region") or "")
                nombre_inst = str(inst)
                comuna_inst = str(item.get("comuna") or "")

            texto_rubro = f"{nombre} {descripcion}"
            web = "www.mercadopublico" + ".cl"
            enlace = f"https://{web}/CompraAgil/Modules/Cotizaciones/DetalleCotizacion.aspx?id={codigo}"

            # 1. Evaluar para SUBLIME ESTAMPA SPA (Todo Chile, estrictamente copulativo)
            if coincide_sublime_estampa(texto_rubro):
                historial.add(codigo)
                nuevas_ca += 1
                mensaje = (
                    f"🖨️ <b>[SUBLIME ESTAMPA] Nueva Compra Ágil</b>\n\n"
                    f"📌 <b>Nombre:</b> {nombre}\n"
                    f"🏢 <b>Organismo:</b> {nombre_inst} ({comuna_inst})\n"
                    f"🆔 <b>Código:</b> <code>{codigo}</code>\n"
                    f"⏳ <b>Cierre:</b> {cierre}\n\n"
                    f"🔗 <a href='{enlace}'>Ver Compra Ágil en Mercado Público</a>"
                )
                enviar_telegram(mensaje)
                time.sleep(0.5)
                continue

            # 2. Evaluar para ALL SERVICE PATAGONIA (Solo Aysén + Palena)
            territorio_ok = es_territorio_all_service(region_id, comuna_inst)
            if not territorio_ok and (region_id == "10" or "lagos" in normalizar(region_id)):
                if any(c in normalizar(nombre_inst) for c in COMUNAS_PALENA_EXACTAS):
                    territorio_ok = True

            if territorio_ok and coincide_all_service(texto_rubro):
                historial.add(codigo)
                nuevas_ca += 1
                mensaje = (
                    f"🔧 <b>[ALL SERVICE] Nueva Compra Ágil</b>\n\n"
                    f"📌 <b>Nombre:</b> {nombre}\n"
                    f"🏢 <b>Organismo:</b> {nombre_inst} ({comuna_inst})\n"
                    f"🆔 <b>Código:</b> <code>{codigo}</code>\n"
                    f"⏳ <b>Cierre:</b> {cierre}\n\n"
                    f"🔗 <a href='{enlace}'>Ver Compra Ágil en Mercado Público</a>"
                )
                enviar_telegram(mensaje)
                time.sleep(0.5)
                
    except Exception as e:
        print("Error consultando Compra Ágil:", e)
        
    return nuevas_ca

def revisar_licitaciones(historial):
    dominio = "api.mercadopublico" + ".cl"
    ruta = "/servicios/v1/publico/licitaciones.json"
    url = f"https://{dominio}{ruta}?estado=activas&ticket={TICKET}"
    
    nuevas_lic = 0
    respuesta = requests.get(url, timeout=30)
    if respuesta.status_code != 200:
        print("Error al consultar Licitaciones:", respuesta.status_code)
        return 0

    datos = respuesta.json()
    listado = datos.get("Listado", [])

    for lic in listado:
        codigo = lic.get("CodigoExterno", "")
        nombre = lic.get("Nombre", "")
        cierre = lic.get("FechaCierre", "")
        
        if not codigo or codigo in historial:
            continue

        es_sublime = coincide_sublime_estampa(nombre)
        es_all_service = coincide_all_service(nombre)

        if not es_sublime and not es_all_service:
            continue

        time.sleep(2.5)
        url_det = f"https://{dominio}{ruta}?codigo={codigo}&ticket={TICKET}"
        res_det = requests.get(url_det, timeout=30)
        if res_det.status_code != 200:
            continue
            
        det_list = res_det.json().get("Listado", [])
        if not det_list:
            continue
            
        comprador = det_list[0].get("Comprador", {})
        region_comp = comprador.get("RegionUnidad", "")
        comuna_comp = comprador.get("ComunaUnidad", "")
        org_comp = comprador.get("NombreOrganismo", "")
        web = "www.mercadopublico" + ".cl"
        enlace = f"http://{web}/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs={codigo}"

        # 1. Alerta SUBLIME ESTAMPA (Todo Chile, estrictamente copulativo)
        if es_sublime:
            historial.add(codigo)
            nuevas_lic += 1
            mensaje = (
                f"🖨️ <b>[SUBLIME ESTAMPA] Nueva Licitación</b>\n\n"
                f"📌 <b>Nombre:</b> {nombre}\n"
                f"🏢 <b>Organismo:</b> {org_comp} ({comuna_comp} - {region_comp})\n"
                f"🆔 <b>Código:</b> <code>{codigo}</code>\n"
                f"⏳ <b>Cierre:</b> {cierre}\n\n"
                f"🔗 <a href='{enlace}'>Ver ficha en Mercado Público</a>"
            )
            enviar_telegram(mensaje)
            continue

        # 2. Alerta ALL SERVICE (Solo Aysén + Palena)
        if es_all_service and es_territorio_all_service(region_comp, comuna_comp):
            historial.add(codigo)
            nuevas_lic += 1
            mensaje = (
                f"🔧 <b>[ALL SERVICE] Nueva Licitación</b>\n\n"
                f"📌 <b>Nombre:</b> {nombre}\n"
                f"🏢 <b>Organismo:</b> {org_comp} ({comuna_comp} - {region_comp})\n"
                f"🆔 <b>Código:</b> <code>{codigo}</code>\n"
                f"⏳ <b>Cierre:</b> {cierre}\n\n"
                f"🔗 <a href='{enlace}'>Ver ficha en Mercado Público</a>"
            )
            enviar_telegram(mensaje)

    return nuevas_lic

if __name__ == "__main__":
    historial = cargar_historial()
    ca = revisar_compra_agil(historial)
    lic = revisar_licitaciones(historial)
    guardar_historial(historial)
    print(f"Revisión completada: {ca} Compras Ágiles y {lic} Licitaciones nuevas.")
