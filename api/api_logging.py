
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "incidentiq.jsonl"


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line."""

    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include additional structured fields supplied through extra={}
        standard_fields = set(
            logging.LogRecord(
                name="", level=0, pathname="", lineno=0,
                msg="", args=(), exc_info=None
            ).__dict__.keys()
        )

        for key, value in record.__dict__.items():
            if key not in standard_fields and not key.startswith("_"):
                log_entry[key] = value

        if record.exc_info:
            log_entry["exception"] = self.formatException(
                record.exc_info
            )

        return json.dumps(log_entry, default=str)


def configure_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # Avoid duplicate handlers during Uvicorn reloads.
    root_logger.handlers.clear()

    formatter = JsonFormatter()

    # Console output
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # Rotating JSON log file: 5 MB per file, retain 5 backups.
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    return logging.getLogger("incidentiq")
