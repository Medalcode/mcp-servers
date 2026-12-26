#!/bin/bash
echo "==========================================="
echo "Iniciando Pathwise Dashboard..."
echo "==========================================="

# Dirigirse al directorio del script
cd "$(dirname "$0")"

# Ejecutar Uvicorn en el puerto 8000 (evita choque con databasemcp en 8010)
echo "El servidor estará disponible en: http://127.0.0.1:8000"
uvicorn api_server:app --host 127.0.0.1 --port 8000
