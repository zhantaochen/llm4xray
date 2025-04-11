"""
Centralized logging configuration for the application.
This module sets up logging and provides a function to get loggers.
"""

import logging
import datetime
from pathlib import Path

# Global log directory
LOG_DIR = Path(__file__).parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

# Default log level
DEFAULT_LOG_LEVEL = logging.INFO

# Create timestamp for log files
timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
default_log_file = LOG_DIR / f"application_{timestamp}.log"

# Flag to track if logging has been configured
_logging_configured = False

def setup_logging(log_file=None, log_level=None):
    """
    Configure the logging system for the entire application.
    
    Args:
        log_file (str or Path, optional): Path to the log file. 
                                         Defaults to logs/application_TIMESTAMP.log
        log_level (int, optional): Logging level. Defaults to logging.INFO.
    """
    global _logging_configured
    
    if _logging_configured:
        return
    
    if log_file is None:
        log_file = default_log_file
    
    if log_level is None:
        log_level = DEFAULT_LOG_LEVEL
    
    # Configure the root logger
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    
    # Mark as configured
    _logging_configured = True
    
    # Log that logging has been set up
    root_logger = logging.getLogger()
    root_logger.info(f"Logging configured. Log file: {log_file}")

def get_logger(name):
    """
    Get a logger with the specified name.
    If logging hasn't been configured yet, it will be configured with defaults.
    
    Args:
        name (str): Name for the logger, typically __name__ from the calling module
        
    Returns:
        logging.Logger: Configured logger instance
    """
    if not _logging_configured:
        setup_logging()
    
    return logging.getLogger(name)