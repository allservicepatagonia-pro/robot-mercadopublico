import os
import json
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
        raise Exception(f"Error Telegram: {res.text}")

def revisar_licitaciones():
    dominio = "api.mercadopublico" + ".cl"
    ruta = "/servicios/v1/publico/licitaciones.json"
    url = f"https://{dominio}{ruta}?estado=activas&ticket={TICKET}"
    
    respuesta = requests.get(url, timeout=30)
    if respuesta.status_code != 200:
        print("Error al consultar Mercado Público:", respuesta.status_code)
        return

    datos = respuesta.json()
    listado = datos.get("Listado", [])
    historial = cargar_historial()
    nuevos = 0

    for lic in listado:
        codigo = lic.get("CodigoExterno", "")
        nombre = lic.get("Nombre", "")
        cierre = lic.get("FechaCierre", "")
        
        if codigo in historial:
            continue

        if any(p in nombre.lower() for p in PALABRAS_CLAVE):
            historial.add(codigo)
            nuevos += 1
            web = "www.mercadopublico" + ".cl"
            enlace = f"http://{web}/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs={codigo}"
            
            mensaje = (
                f"🚨 <b>Nueva Licitación en Mercado Público</b>\n\n"
                f"📌 <b>Nombre:</b> {nombre}\n"
                f"🆔 <b>Código:</b> <code>{codigo}</code>\n"
                f"⏳ <b>Cierre:</b> {cierre}\n\n"
                f"🔗 <a href='{enlace}'>Ver ficha en Mercado Público</a>"
            )
            enviar_telegram(mensaje)

    guardar_historial(historial)
    print(f"Revisión lista. {nuevos} alertas enviadas a Telegram.")

if __name__ == "__main__":
    revisar_licitaciones()
