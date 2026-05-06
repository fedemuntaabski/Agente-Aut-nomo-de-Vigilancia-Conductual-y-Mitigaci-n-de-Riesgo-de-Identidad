from fastapi import APIRouter, Request, status

router = APIRouter(prefix="/ingestion", tags=["ingestion"])

@router.post("/logs", status_code=status.HTTP_202_ACCEPTED)
async def ingest_logs(request: Request):
    # Ingest logs from agent
    # Designed to handle streaming or bulk payloads depending on the agent design
    data = await request.json()
    # TODO: Process the event logs and pipe to Kafka/Redis or DB
    return {"status": "success", "message": "Logs ingested successfully"}
