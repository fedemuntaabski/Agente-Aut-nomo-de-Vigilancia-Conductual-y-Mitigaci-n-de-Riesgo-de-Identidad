.PHONY: help setup docker-build docker-up docker-down docker-logs migrate clean requirements logs test lint format

# Variables
VENV_DIR := venv
PYTHON := $(VENV_DIR)/Scripts/python
PIP := $(VENV_DIR)/Scripts/pip

# KISS: Mensajes claros de ayuda
help:
	@echo "========== Proyecto UEBA - Comandos Disponibles =========="
	@echo ""
	@echo "Setup Inicial:"
	@echo "  make setup           - Crear venv, instalar dependencias, copiar .env.example"
	@echo "  make requirements    - Actualizar requirements.txt desde venv"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-build    - Construir imagen Docker"
	@echo "  make docker-up       - Levantar servicios (docker-compose up)"
	@echo "  make docker-down     - Detener servicios"
	@echo "  make docker-logs     - Ver logs en tiempo real"
	@echo ""
	@echo "Base de Datos:"
	@echo "  make migrate         - Crear tablas en Supabase (si no existen)"
	@echo ""
	@echo "Testing y Calidad:"
	@echo "  make test            - Ejecutar tests (pytest)"
	@echo "  make lint            - Verificar código (ruff check)"
	@echo "  make format          - Formatear código (ruff format)"
	@echo ""
	@echo "Utilidades:"
	@echo "  make logs            - Ver logs en tiempo real de la API"
	@echo "  make clean           - Limpiar archivos __pycache__ y .pytest_cache"
	@echo ""
	@echo "=========================================="

# Crear entorno virtual (Windows)
$(VENV_DIR):
	@echo "[SETUP] Creando entorno virtual..."
	python -m venv $(VENV_DIR)
	@echo "[OK] Entorno virtual creado en '$(VENV_DIR)'/'"

# Setup: Crear venv, instalar deps, copiar .env.example
setup: $(VENV_DIR)
	@echo "[SETUP] Actualizando pip..."
	$(PIP) install --upgrade pip setuptools wheel
	@echo "[SETUP] Instalando dependencias..."
	$(PIP) install -r requirements.txt
	@echo "[SETUP] Copiando .env.example → .env (si no existe)..."
	@if [ ! -f .env ]; then cp .env.example .env && echo "[OK] .env creado. Por favor, rellena las credenciales de Supabase."; else echo "[OK] .env ya existe."; fi
	@echo "[SETUP] ✓ Setup completado. Próximo paso: rellenar .env y ejecutar 'make docker-up'"

# Actualizar requirements.txt (DRY: keep single source of truth)
requirements: $(VENV_DIR)
	@echo "[DEPS] Generando requirements.txt..."
	$(PIP) freeze > requirements.txt
	@echo "[OK] requirements.txt actualizado"

# Docker: Construir imagen
docker-build:
	@echo "[DOCKER] Construyendo imagen..."
	docker-compose build
	@echo "[OK] Imagen construida"

# Docker: Levantar servicios
docker-up:
	@echo "[DOCKER] Levantando servicios (API + Redis)..."
	docker-compose up -d
	@echo "[OK] Servicios levantados. Espera 5 segundos..."
	@sleep 5
	@docker ps
	@echo ""
	@echo "[INFO] API disponible en: http://localhost:8000"
	@echo "[INFO] Docs disponible en: http://localhost:8000/docs"

# Docker: Detener servicios
docker-down:
	@echo "[DOCKER] Deteniendo servicios..."
	docker-compose down
	@echo "[OK] Servicios detenidos"

# Docker: Ver logs
docker-logs:
	@echo "[DOCKER] Mostrando logs (Ctrl+C para salir)..."
	docker-compose logs -f

# Base de datos: Crear tablas en Supabase
migrate:
	@echo "[MIGRATE] Ejecutando migraciones en Supabase..."
	$(PYTHON) scripts/migrate_db.py
	@echo "[OK] Migraciones completadas"

# Testing: Ejecutar tests
test: $(VENV_DIR)
	@echo "[TEST] Ejecutando tests..."
	$(PYTHON) -m pytest tests/ -v --cov=app --cov=ueba
	@echo "[OK] Tests completados"

# Linting: Verificar código
lint: $(VENV_DIR)
	@echo "[LINT] Verificando código..."
	$(PYTHON) -m ruff check app/ ueba/ scripts/
	@echo "[OK] Sin errores de linting"

# Formatting: Formatear código
format: $(VENV_DIR)
	@echo "[FORMAT] Formateando código..."
	$(PYTHON) -m ruff format app/ ueba/ scripts/
	@echo "[OK] Código formateado"

# Logs: Ver en tiempo real
logs:
	@echo "[LOGS] Monitoreando logs (Ctrl+C para salir)..."
	@tail -f logs/api.log 2>/dev/null || echo "logs/api.log no existe aún"

# Limpiar: Remove __pycache__, .pytest_cache, etc.
clean:
	@echo "[CLEAN] Limpiando archivos temporales..."
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete
	find . -name "*.pyo" -delete
	@echo "[OK] Limpieza completada"

# DRY: Evitar repetición de comandos importando .env si existe
ifneq (,$(wildcard .env))
    include .env
endif
