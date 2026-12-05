import os
import json
import time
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

# Zonas habilitadas en Los Lagos (Provincia de Palena)
COMUNAS_PALENA = ["chaiten", "chaitén", "palena", "futaleufu", "futaleufú"]

# Palabras territoriales para validar licitaciones tradicionales
TERRITORIO_LICITACIONES = [
    "aysen", "aysén", "coyhaique", "coihaique", "cisnes", "la junta",
    "puyuhuapi", "cochrane", "chile chico", "guaitecas", "ibañez", "ibáñez",
    "ohiggins", "o'higgins", "tortel", "lago verde",
    "chaiten", "chaitén", "palena", "futaleufu", "futaleufú"
]

ARCHIVO_HISTORIAL = "enviados.json"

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
    
    # Región 11 = Aysén, Región 10 = Los Lagos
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
                comuna_inst = ""

            texto_zona = f"{nombre_inst} {comuna_inst} {nombre} {descripcion}".lower()
            
            # Validar zona: Toda la Región 11 (Aysén) o comunas de Palena si es Región 10
            es_aysen = (region_id == "11") or ("aysen" in texto_zona) or ("aysén" in texto_zona)
            es_palena = any(c in texto_zona for c in COMUNAS_PALENA)
            
            if not (es_aysen or es_palena):
                continue

            texto_rubro = f"{nombre} {descripcion}".lower()
            if any(p in texto_rubro for p in PALABRAS_CLAVE):
                historial.add(codigo)
                nuevas_ca += 1
                web = "www.mercadopublico" + ".cl"
                enlace = f"https://{web}/CompraAgil/Modules/Cotizaciones/DetalleCotizacion.aspx?id={codigo}"
                
                mensaje = (
                    f"⚡ <b>Nueva Compra Ágil (Zona Sur)</b>\n\n"
                    f"📌 <b>Nombre:</b> {nombre}\n"
                    f"🏢 <b>Organismo:</b> {nombre_inst}\n"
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

        # Primero filtra por rubro para no gastar consultas innecesarias
        if not any(p in nombre.lower() for p in PALABRAS_CLAVE):
            continue

        # Consulta el detalle de esa licitación para confirmar la región/comuna
        time.sleep(2.5)
        url_det = f"https://{dominio}{ruta}?codigo={codigo}&ticket={TICKET}"
        res_det = requests.get(url_det, timeout=30)
        if res_det.status_code != 200:
            continue
            
        det_list = res_det.json().get("Listado", [])
        if not det_list:
            continue
            
        comprador = det_list[0].get("Comprador", {})
        region_comp = str(comprador.get("RegionUnidad", ""))
        comuna_comp = str(comprador.get("ComunaUnidad", ""))
        org_comp = str(comprador.get("NombreOrganismo", ""))
        
        texto_geo = f"{region_comp} {comuna_comp} {org_comp} {nombre}".lower()
        if any(z in texto_geo for z in TERRITORIO_LICITACIONES):
            historial.add(codigo)
            nuevas_lic += 1
            web = "www.mercadopublico" + ".cl"
            enlace = f"http://{web}/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs={codigo}"
            
            mensaje = (
                f"🚨 <b>Nueva Licitación (Zona Sur)</b>\n\n"
                f"📌 <b>Nombre:</b> {nombre}\n"
                f"🏢 <b>Organismo:</b> {org_comp} ({comuna_comp})\n"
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
    print(f"Revisión completada: {ca} Compras Ágiles y {lic} Licitaciones nuevas en zona.")
