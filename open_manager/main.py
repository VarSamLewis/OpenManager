"""Entry point for Open Manager."""

import logging
from open_manager.app import OpenManagerApp
from open_manager.logging import logger


def main() -> None:
    logger.info("✨ Starting Open Manager application")
    try:
        app = OpenManagerApp()
        logger.info("🚀 Launching TUI application")
        app.run()
    except Exception as e:
        logger.error(f"❌ Failed to start application: {e}")
        raise


if __name__ == "__main__":
    logger.info("🔧 Open Manager entry point called")
    main()
