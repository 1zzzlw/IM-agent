class DependencyUnavailable(RuntimeError):
    """对外只报告依赖名和错误类别，避免把连接串、密码带到 HTTP 响应。"""

    def __init__(self, dependency: str, code: str = "connection_failed"):
        self.dependency = dependency
        self.code = code
        super().__init__(f"{dependency}: {code}")
