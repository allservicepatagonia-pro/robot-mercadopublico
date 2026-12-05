import os
import json
import requests

TICKET = os.environ.get("TICKET_MP", "").strip()
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
CORREO_DESTINO = os.environ.get("CORREO_DESTINO", "").strip()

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

def enviar_correo(lista_encontradas):
    items_html = ""
    for item in lista_encontradas:
        items_html += f"""
        <div style="border-left: 4px solid #00519E; padding: 10px; margin-bottom: 15px; background-color: #f9f9f9;">
            <p style="margin: 0 0 5px 0;"><strong>📌 {item['nombre']}</strong></p>
            <p style="margin: 0 0 5px 0; font-size: 13px; color: #555;">
                <strong>Código:</strong> {item['codigo']} | <strong>Cierre:</strong> {item['cierre']}
            </p>
            <a href="{item['enlace']}" style="display: inline-block; padding: 6px 12px; background-color: #00519E; color: white; text-decoration: none; border-radius: 4px; font-size: 13px;">
                Ver ficha en Mercado Público
            </a>
        </div>
        """

    html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color: #00519E;">Oportunidades Detectadas en Mercado Público</h2>
        <p>El robot encontró las siguientes licitaciones nuevas según tus palabras clave:</p>
        {items_html}
      </body>
    </html>
    """

    dominio_brevo = "api.brevo" + ".com"
    url_brevo = f"https://{dominio_brevo}/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": BREVO_API_KEY,
        "content-type": "application/json"
    }
    payload = {
        "sender": {"name": "Robot Mercado Público", "email": CORREO_DESTINO},
        "to": [{"email": CORREO_DESTINO}],
        "subject": f"🚨 {len(lista_encontradas)} Nueva(s) Licitación(es) en Mercado Público",
        "htmlContent": html
    }
    res = requests.post(url_brevo, json=payload, headers=headers, timeout=30)
    print("Estado envío correo:", res.status_code, res.text)
    if res.status_code not in (200, 201, 202):
        raise Exception("Fallo al enviar con Brevo")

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
    encontradas = []

    for lic in listado:
        codigo = lic.get("CodigoExterno", "")
        nombre = lic.get("Nombre", "")
        cierre = lic.get("FechaCierre", "")
        
        if codigo in historial:
            continue

        if any(p in nombre.lower() for p in PALABRAS_CLAVE):
            historial.add(codigo)
            web = "www.mercadopublico" + ".cl"
            encontradas.append({
                "codigo": codigo,
                "nombre": nombre,
                "cierre": cierre,
                "enlace": f"http://{web}/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs={codigo}"
            })

    if encontradas:
        enviar_correo(encontradas)
        guardar_historial(historial)
        print(f"Correo enviado con {len(encontradas)} licitaciones nuevas.")
    else:
        print("Sin novedades en esta revisión.")

if __name__ == "__main__":
    revisar_licitaciones()
