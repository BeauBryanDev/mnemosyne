
import sys
from pathlib import Path

from loguru import logger

LOG_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{line} | {message}"


def setup_logging(level: str = "INFO", log_dir: Path | None = None) -> None:
    logger.remove()
    options = {
        "level": level,
        "format": LOG_FORMAT,
        "diagnose": False,
        "backtrace": False,
    }
    logger.add(sys.stderr, **options)
    if log_dir is not None:
        logger.add(
            log_dir / "mnemosyne.log",
            rotation="5 MB",
            retention="7 days",
            **options,
        )
        