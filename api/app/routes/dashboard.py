from fastapi import APIRouter, Depends

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

@router.get("/metrics")
async def get_dashboard_metrics():
    # Fetch data for the frontend dashboard
    # TODO: Read from materialized views or fast cache (Redis)
    return {
        "active_alerts": 12,
        "anomalies_detected": 5,
        "processed_events": 1500000
    }
