import logging
import sys
# Import the main data fetching function and paths from the module.
# FIX: Use relative import from the 'data' package to find the module.
from data.fetch_stock_data import fetch_stock_data, DB_PATH, TICKERS_CSV, LOG_FILE

# --- Configuration & Logging Setup ---

# Use the log file path defined in the fetching module for consistency
CRON_LOG_FILE = LOG_FILE 
LOGGER_NAME = "market_data_yf"

def setup_logging():
    """Configures logging for the entire application run, outputting to a file and the console."""
    
    # Configure the root logger
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - [%(name)s] - %(message)s',
        handlers=[
            # 1. File Handler for persistent history and debugging
            logging.FileHandler(CRON_LOG_FILE),
            # 2. Stream Handler for cron job status output (stdout/stderr)
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    # Ensure the specific logger used in fetch_stock_data.py is properly set up
    app_logger = logging.getLogger(LOGGER_NAME)
    app_logger.setLevel(logging.INFO)

    # Silence verbose loggers from external libraries like yfinance
    logging.getLogger('yfinance').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    
    app_logger.info("Logging configured.")
    # Log the updated path for verification
    app_logger.info(f"DB Path: {DB_PATH}")
    app_logger.info(f"Tickers CSV Path: {TICKERS_CSV}")


# --- Core Business Logic ---

def run_daily_task():
    """
    Coordinates the daily stock data fetching job by calling the imported function.
    
    Returns:
        bool: True if the entire job succeeded, False otherwise.
    """
    logger = logging.getLogger(LOGGER_NAME) 
    
    logger.info("Starting the daily stock data update job.")

    try:
        # EXECUTE THE CORE LOGIC by calling the imported function
        job_successful = fetch_stock_data()
        
        if job_successful:
            logger.info("Daily data fetch completed successfully.")
        else:
            logger.error("Daily data fetch failed. Check logs for specific errors.")
        
        return job_successful
    
    except Exception as e:
        # This catches critical errors outside of the fetching loop (e.g., failed imports)
        logger.critical(f"CRITICAL: Application failed to start daily task: {e}", exc_info=True)
        return False

# --- Entry Point ---

if __name__ == "__main__":
    setup_logging()
    
    logger = logging.getLogger(LOGGER_NAME)
    logger.info("--- Cron Job Started ---")
    
    # Run the main task
    job_successful = run_daily_task()
    
    logger.info("--- Cron Job Finished ---")
    
    # Exit with a status code: 0 for success, 1 for failure (essential for cron)
    if job_successful:
        sys.exit(0)
    else:
        sys.exit(1)