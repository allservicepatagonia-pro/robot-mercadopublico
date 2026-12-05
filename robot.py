import os
import json
import time
import unicodedata
import requests

TICKET = os.environ.get("TICKET_MP", "").strip()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("CHAT_ID", "").strip()

PALABRAS_CLAVE = [
    "obra menor", "obras menores", "construccion", "construcción",
    "mantencion", "mantención", "gasfiteria", "gasfitería", "electricidad",
    "transporte", "traslado", "flete", "arriendo vehiculo", "arriendo vehículo",
    "impresora", "multifuncional", "fotocopiadora", "toner", "tóner"
]

COMUNAS_PALENA_EXACTAS = {"chaiten", "palena", "futaleufu"}

ARCHIVO_HISTORIAL = "enviados.json"

def normalizar(texto):
    if not texto:
        return ""
    texto = str(texto).lower().strip()
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )

def es_territorio_valido(region, comuna):
    reg = normalizar(region)
    com = normalizar(comuna)
    
    # 1. Toda la Región de Aysén (código 11 o nombre oficial de región)
    if reg == "11" or "aysen" in reg:
        return True
        
    # 2. En Región de Los Lagos (código 10 o nombre oficial), SOLO las 3 comunas de Palena
    if reg == "10" or "lagos" in reg:
        return any(c in com for c in COMUNAS_PALENA_EXACTAS)
        
    return False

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
    
    params = [
        ("estado", "publicada"),
        ("region", "11"),
        ("region", "10"),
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

            # Validación estricta solo por Región y Comuna oficial
            if not es_territorio_valido(region_id, comuna_inst):
                # Respaldo por si Compra Ágil omite el campo comuna pero lo indica en el organismo
                if region_id == "10" or "lagos" in normalizar(region_id):
                    if not any(c in normalizar(nombre_inst) for c in COMUNAS_PALENA_EXACTAS):
                        continue
                else:
                    continue

            texto_rubro = normalizar(f"{nombre} {descripcion}")
            if any(normalizar(p) in texto_rubro for p in PALABRAS_CLAVE):
                historial.add(codigo)
                nuevas_ca += 1
                web = "www.mercadopublico" + ".cl"
                enlace = f"https://{web}/CompraAgil/Modules/Cotizaciones/DetalleCotizacion.aspx?id={codigo}"
                
                mensaje = (
                    f"⚡ <b>Nueva Compra Ágil</b>\n\n"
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

        if not any(normalizar(p) in normalizar(nombre) for p in PALABRAS_CLAVE):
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
        
        # Validación estricta únicamente sobre RegionUnidad y ComunaUnidad oficiales
        if es_territorio_valido(region_comp, comuna_comp):
            historial.add(codigo)
            nuevas_lic += 1
            web = "www.mercadopublico" + ".cl"
            enlace = f"http://{web}/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs={codigo}"
            
            mensaje = (
                f"🚨 <b>Nueva Licitación</b>\n\n"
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
