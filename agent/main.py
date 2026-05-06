import ijson
import httpx
import asyncio
import os
import logging
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_URL = os.getenv("API_URL", "http://localhost:8000/ingestion/logs")

class LogEvent(BaseModel):
    # Minimal schema for CLUE-LDS
    time: int
    src_user: str
    dst_user: Optional[str] = None
    src_comp: str
    dst_comp: Optional[str] = None
    log_type: str
    additional_data: Dict[str, Any] = Field(default_factory=dict)

async def stream_and_send(file_path: str, batch_size: int = 1000):
    """
    Reads a large JSON file continuously using stream processing (ijson)
    and sends batches to the API asynchronously via httpx.
    """
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        return

    batch = []
    
    async with httpx.AsyncClient() as client:
        with open(file_path, "rb") as f:
            # ijson parses JSON incrementally avoiding loading the 14GB file into memory
            # Assuming the JSON file is an array of objects
            objects = ijson.items(f, 'item')
            for obj in objects:
                try:
                    # Validate object
                    event = LogEvent(**obj)
                    batch.append(event.model_dump())
                    
                    if len(batch) >= batch_size:
                        await send_batch(client, batch)
                        batch = []
                except Exception as e:
                    logger.warning(f"Failed to parse event: {e}")

            # Send remaining
            if batch:
                await send_batch(client, batch)

async def send_batch(client: httpx.AsyncClient, batch: list):
    try:
        response = await client.post(API_URL, json=batch, timeout=10.0)
        response.raise_for_status()
        logger.info(f"Sent {len(batch)} events successfully.")
    except Exception as e:
        logger.error(f"Error sending batch: {e}")

if __name__ == "__main__":
    DATA_PATH = os.getenv("DATA_PATH", "../data/raw/auth.json")
    asyncio.run(stream_and_send(DATA_PATH))
