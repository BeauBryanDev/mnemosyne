
from app.bootstrap import build_use_cases
from app.core.config import get_settings
from app.infrastructure.mcp.server import create_server


def main() -> None:
    create_server(build_use_cases(get_settings())).run("stdio")


if __name__ == "__main__":
    main()