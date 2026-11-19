from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from imagent.contracts import SystemClock

router = APIRouter()


@router.get("/health/live")
async def live():
    return {"status": "alive", "time": SystemClock().now().isoformat()}


@router.get("/health/ready")
async def ready(request: Request):
    dependencies = await request.app.state.resources.health()
    healthy = all(status != "unavailable" for status in dependencies.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "ready" if healthy else "not_ready",
            "dependencies": dependencies,
        },
    )


@router.get("/api/systems")
async def systems():
    return {
        "stage": "domain_only",
        "systems": [
            "memory",
            "character_state",
            "emotion",
            "dialogue",
            "cognition",
            "relationship",
            "identity",
            "goal_action",
        ],
    }
