name: Revisar Mercado Publico

on:
  schedule:
    # Corre a las 12:00 y 19:00 hrs de Chile (15:00 y 22:00 UTC), de lunes a viernes
    - cron: '0 15,22 * * 1-5'
  workflow_dispatch:

# Evita que dos ejecuciones corran al mismo tiempo y choquen al guardar el historial
concurrency:
  group: bot-mercadopublico
  cancel-in-progress: false

permissions:
  contents: write

jobs:
  run-bot:
    runs-on: ubuntu-latest
    steps:
      - name: Descargar código
        uses: actions/checkout@v4

      - name: Configurar Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Instalar librerías
        run: pip install requests

      - name: Ejecutar robot
        env:
          TICKET_MP: ${{ secrets.TICKET_MP }}
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: python robot.py

      - name: Guardar historial
        run: |
          git config --local user.email "bot@github.com"
          git config --local user.name "Bot MP"
          git add enviados.json
          git commit -m "Actualizar historial" || exit 0
          git push
