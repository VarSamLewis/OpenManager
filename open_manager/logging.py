"""Logging configuration for Open Manager."""

import logging
import os
from datetime import datetime

LOG_DIR = "./.logs"
LOG_FILE = os.path.join(LOG_DIR, "open_manager.log")

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# File handler only - no console output
file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
)

logger = logging.getLogger("open_manager")
logger.setLevel(logging.DEBUG)
logger.addHandler(file_handler)

logger.info("Logging initialized (file only)")

MAX_LOG_SIZE = 10 * 1024 * 1024

if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > MAX_LOG_SIZE:
    import shutil

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"{LOG_FILE}.{timestamp}"
    shutil.move(LOG_FILE, backup_file)
    logger.info(f"Rotated log file to {backup_file}")
