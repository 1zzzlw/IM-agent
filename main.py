"""服务宿主启动入口。SDK 单独导入不需要执行此文件。"""

import logging

import uvicorn

from app.bootstrap.settings import load_settings
from app.server import create_app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = load_settings()
    uvicorn.run(create_app(settings), host=settings.app.host, port=settings.app.port)


if __name__ == "__main__":
    main()
