from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.routes import router
from .bootstrap.resources import Resources, build_resources
from .bootstrap.settings import Settings, load_settings


def create_app(
    settings: Settings | None = None, resources: Resources | None = None
) -> FastAPI:
    """可注入配置和连接，便于离线检查；只在 lifespan 建立连接。"""
    settings = settings if settings is not None else load_settings()
    resources = resources if resources is not None else build_resources(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await resources.start()
        try:
            yield
        finally:
            await resources.close()

    app = FastAPI(title="imAgent", version="0.1.0", lifespan=lifespan)
    app.state.resources = resources
    app.include_router(router)
    return app
