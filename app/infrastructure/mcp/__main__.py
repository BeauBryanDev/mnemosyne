
from app.bootstrap import build_core
from app.core.config import get_settings
from app.infrastructure.mcp.server import create_server


def main() -> None:
    core = build_core(get_settings())
    create_server(core.memories, core.notes).run("stdio")


if __name__ == "__main__":
    main()