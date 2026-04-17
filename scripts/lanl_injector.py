"""
LANL Dataset Injector
Lee archivos .gz del dataset LANL y envía eventos al API de ingesta
DRY pattern: funciones centralizadas para parseo y envío HTTP
"""
import gzip
import logging
import os
import time
import sys
import asyncio
from datetime import datetime
from typing import Dict, Any, List, Optional
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
from dotenv import load_dotenv

load_dotenv()

# ========== Configuration ==========
API_URL = os.getenv("API_URL", "http://localhost:8000")
API_INGEST_ENDPOINT = f"{API_URL}/ingest/event"
INJECTOR_RATE = int(os.getenv("INJECTOR_RATE", 10))  # eventos/segundo
LANL_DATA_PATH = os.getenv("LANL_DATA_PATH", "data/lanl/dataset.gz")
LOG_FILE = os.getenv("LOG_FILE", "logs/injector.log")

# Configurar logging
os.makedirs(os.path.dirname(LOG_FILE) or ".", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


# ========== Sesión HTTP reutilizable con retry logic (DRY) ==========
def create_session_with_retries() -> requests.Session:
    """Crea sesión HTTP con retry automático (exponential backoff)"""
    session = requests.Session()
    
    # Configurar retry strategy
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,  # 1s, 2s, 4s
        status_forcelist=[429, 500, 502, 503, 504],  # Reintentar en estos códigos
        allowed_methods=["POST", "GET"],
    )
    
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    return session


# ========== Parseo de LANL (DRY) ==========
def parse_lanl_line(line: str) -> Optional[Dict[str, Any]]:
    """
    Parsea una línea del dataset LANL y mapea a EventSchema
    
    Formato LANL: user,domain,start_time,end_time,source,dest,protocol,port,direction,...
    """
    try:
        fields = line.strip().split(",")
        if len(fields) < 6:
            return None
        
        user, domain, start_time, end_time, source, dest = fields[:6]
        
        # Validación básica
        if not user or user == "?":
            return None
        
        # Mapear a EventSchema
        event = {
            "user_id": user,  # En producción: lookup por username
            "ip_address": source,
            "hostname": dest,
            "process_name": domain if domain != "?" else "unknown",
            "event_type": "NETWORK",  # LANL es tráfico de red
            "timestamp": int(time.time()),  # Usar timestamp actual
            "source_system": "LANL",
        }
        
        return event
    
    except Exception as e:
        logger.warning(f"Failed to parse line: {line[:50]}... Error: {e}")
        return None


# ========== Envío HTTP reutilizable (DRY) ==========
def send_event_to_api(
    event: Dict[str, Any],
    session: requests.Session,
    attempt: int = 1,
) -> bool:
    """
    Envía evento al endpoint /ingest/event
    Retorna True si exitoso, False si falla
    """
    try:
        response = session.post(
            API_INGEST_ENDPOINT,
            json=event,
            timeout=10,
        )
        
        if response.status_code == 200:
            return True
        else:
            logger.warning(
                f"API returned {response.status_code}: {response.text[:100]}"
            )
            return False
    
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to send event (attempt {attempt}): {e}")
        return False


# ========== Main LANL Injector ==========
def inject_lanl_dataset(file_path: str, rate_limit: int = 10) -> None:
    """
    Lee dataset LANL línea por línea y envía eventos al API
    
    Args:
        file_path: Ruta al archivo .gz del dataset
        rate_limit: Eventos por segundo (para simular carga real)
    """
    
    if not os.path.exists(file_path):
        logger.error(f"Dataset not found: {file_path}")
        sys.exit(1)
    
    session = create_session_with_retries()
    logger.info(f"🚀 Starting LANL injector from {file_path}")
    logger.info(f"📡 Target API: {API_INGEST_ENDPOINT}")
    logger.info(f"⏱️  Rate limit: {rate_limit} eventos/segundo")
    
    events_sent = 0
    events_failed = 0
    events_skipped = 0
    
    try:
        with gzip.open(file_path, "rt") as f:
            start_time = time.time()
            
            for line_num, line in enumerate(f, 1):
                # Parsear línea
                event = parse_lanl_line(line)
                if not event:
                    events_skipped += 1
                    continue
                
                # Enviar evento
                if send_event_to_api(event, session):
                    events_sent += 1
                    logger.debug(f"✅ Event {events_sent}: {event['user_id']}")
                else:
                    events_failed += 1
                
                # Rate limiting: dormir si es necesario
                elapsed = time.time() - start_time
                expected_elapsed = (events_sent + events_failed) / rate_limit
                
                if elapsed < expected_elapsed:
                    delay = expected_elapsed - elapsed
                    time.sleep(delay)
                
                # Log cada 100 eventos
                if (events_sent + events_failed) % 100 == 0:
                    elapsed_min = (time.time() - start_time) / 60
                    rate_actual = (events_sent + events_failed) / (time.time() - start_time)
                    logger.info(
                        f"📊 Progress: {events_sent} sent, {events_failed} failed, "
                        f"{events_skipped} skipped. Rate: {rate_actual:.1f} evt/s"
                    )
    
    except KeyboardInterrupt:
        logger.warning("⏸️  Injector interrupted by user")
    
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}", exc_info=True)
    
    finally:
        session.close()
        
        # Estadísticas finales
        total_time = time.time() - start_time
        logger.info("=" * 60)
        logger.info("🏁 LANL Injection Complete")
        logger.info(f"   Total sent:   {events_sent}")
        logger.info(f"   Total failed: {events_failed}")
        logger.info(f"   Total skipped: {events_skipped}")
        logger.info(f"   Duration:     {total_time:.2f}s")
        logger.info(f"   Throughput:   {(events_sent + events_failed) / total_time:.2f} evt/s")
        logger.info("=" * 60)


# ========== CLI Entry Point ==========
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="LANL Dataset Injector"
    )
    parser.add_argument(
        "--file",
        default=LANL_DATA_PATH,
        help=f"Path to LANL dataset (.gz) [default: {LANL_DATA_PATH}]",
    )
    parser.add_argument(
        "--rate",
        type=int,
        default=INJECTOR_RATE,
        help=f"Events per second [default: {INJECTOR_RATE}]",
    )
    parser.add_argument(
        "--api-url",
        default=API_URL,
        help=f"API base URL [default: {API_URL}]",
    )
    
    args = parser.parse_args()
    
    # Actualizar configuración desde CLI
    API_URL = args.api_url
    API_INGEST_ENDPOINT = f"{API_URL}/ingest/event"
    
    # Ejecutar
    inject_lanl_dataset(args.file, args.rate)
