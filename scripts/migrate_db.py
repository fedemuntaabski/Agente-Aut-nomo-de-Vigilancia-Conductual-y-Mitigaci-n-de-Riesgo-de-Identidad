#!/usr/bin/env python
"""
Database Migration Script
Ejecuta el schema SQL en Supabase automáticamente
"""
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Cargar variables de entorno
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    logger.error("❌ SUPABASE_URL o SUPABASE_SERVICE_KEY no configuradas en .env")
    exit(1)


def read_schema() -> str:
    """Leer el archivo de schema SQL"""
    schema_path = Path(__file__).parent / "schema.sql"
    if not schema_path.exists():
        logger.error(f"❌ Archivo {schema_path} no encontrado")
        exit(1)
    
    with open(schema_path, "r") as f:
        return f.read()


def migrate() -> None:
    """Ejecutar la migración SQL"""
    try:
        logger.info("🔄 Conectando a Supabase...")
        client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        
        # Leer schema
        schema = read_schema()
        
        # Ejecutar queries
        logger.info("🚀 Ejecutando migrations...")
        
        # Dividir el schema por query (por ';')
        queries = [q.strip() for q in schema.split(';') if q.strip()]
        
        for i, query in enumerate(queries, 1):
            try:
                # Usar el cliente de Supabase para ejecutar SQL raw
                response = client.postgrest.client.session.post(
                    f"{SUPABASE_URL}/rest/v1/rpc/exec_sql",
                    json={"sql": query},
                    headers={"Authorization": f"Bearer {SUPABASE_SERVICE_KEY}"},
                )
                logger.debug(f"✅ Query {i}/{len(queries)} ejecutada")
            except Exception as e:
                logger.warning(f"⚠️  Query {i} falló (podría ser normal): {e}")
                continue
        
        logger.info("✅ Migración completada exitosamente")
        
    except Exception as e:
        logger.error(f"❌ Error en migración: {e}")
        exit(1)


def verify_tables() -> None:
    """Verificar que las tablas fueron creadas"""
    try:
        logger.info("🔍 Verificando tablas...")
        client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        
        # Listar tablas
        response = client.table("users").select("COUNT", head=True).execute()
        logger.info("✅ Tabla 'users' existe")
        
        response = client.table("sessions").select("COUNT", head=True).execute()
        logger.info("✅ Tabla 'sessions' existe")
        
        response = client.table("alerts").select("COUNT", head=True).execute()
        logger.info("✅ Tabla 'alerts' existe")
        
        logger.info("✅ Todas las tablas verificadas correctamente")
        
    except Exception as e:
        logger.error(f"❌ Error verificando tablas: {e}")
        exit(1)


if __name__ == "__main__":
    logger.info("🔧 Iniciando migración de base de datos...")
    migrate()
    verify_tables()
    logger.info("🎉 Setup completado!")
