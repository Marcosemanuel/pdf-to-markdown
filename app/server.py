"""
Flask server for API and dashboard.
"""
import os
import sys
from pathlib import Path
from flask import Flask, jsonify, request, send_file, Response
from typing import Optional

# Add parent dir to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.state import StateManager
from app.worker import ConversionWorker
from app.utils import load_config, setup_logging, get_log_tail, ensure_directories


# Global instances
app = Flask(__name__)
config: dict = {}
state_manager: Optional[StateManager] = None
worker: Optional[ConversionWorker] = None
logger = None


def initialize():
    """Initialize the application."""
    global config, state_manager, worker, logger
    
    # Load configuration
    project_root = Path(__file__).parent.parent
    config_path = project_root / "config.json"
    
    config = load_config(str(config_path))
    
    # Ensure directories exist
    ensure_directories(config)
    
    # Setup logging
    log_config = config.get("logging", {})
    logger = setup_logging(
        config["app_dir"],
        max_size_mb=log_config.get("max_log_size_mb", 10)
    )
    
    logger.info("=" * 50)
    logger.info("PDF to Markdown Converter - Starting")
    logger.info("=" * 50)
    logger.info(f"Input directory:  {config['input_dir']}")
    logger.info(f"Output directory: {config['output_dir']}")
    logger.info(f"App directory:    {config['app_dir']}")
    
    # Initialize state manager
    state_manager = StateManager(config["app_dir"])
    
    # Initialize worker
    worker = ConversionWorker(config, state_manager)
    
    # Check if we should auto-resume
    current_status = state_manager.get_status()
    if current_status == "running":
        logger.info("Previous session was running, setting to paused...")
        state_manager.set_status("paused")
    
    logger.info("Server initialized successfully")


# Initialize on import
initialize()


# =============================================================================
# Routes
# =============================================================================

@app.route('/')
def index():
    """Serve the dashboard HTML."""
    dashboard_path = Path(__file__).parent.parent / "web" / "dashboard.html"
    
    if dashboard_path.exists():
        return send_file(dashboard_path)
    else:
        return "Dashboard not found", 404


@app.route('/api/status', methods=['GET'])
def get_status():
    """Get current conversion status."""
    if worker is None:
        return jsonify({"error": "Worker not initialized"}), 500
    
    status = worker.get_status()
    
    # Add log tail
    log_config = config.get("logging", {})
    tail_lines = log_config.get("tail_lines", 50)
    status["log_tail"] = get_log_tail(config["app_dir"], tail_lines)
    
    return jsonify(status)


@app.route('/api/start', methods=['POST'])
def start_conversion():
    """Start the conversion process."""
    if worker is None:
        return jsonify({"error": "Worker not initialized"}), 500
    
    success = worker.start()
    
    if success:
        logger.info("Conversion started via API")
        return jsonify({"success": True, "message": "Conversion started"})
    else:
        return jsonify({"success": False, "message": "Could not start conversion"}), 400


@app.route('/api/pause', methods=['POST'])
def pause_conversion():
    """Pause the conversion process."""
    if worker is None:
        return jsonify({"error": "Worker not initialized"}), 500
    
    success = worker.pause()
    
    if success:
        logger.info("Conversion paused via API")
        return jsonify({"success": True, "message": "Conversion paused"})
    else:
        return jsonify({"success": False, "message": "Could not pause conversion"}), 400


@app.route('/api/resume', methods=['POST'])
def resume_conversion():
    """Resume the conversion process."""
    if worker is None:
        return jsonify({"error": "Worker not initialized"}), 500
    
    success = worker.resume()
    
    if success:
        logger.info("Conversion resumed via API")
        return jsonify({"success": True, "message": "Conversion resumed"})
    else:
        return jsonify({"success": False, "message": "Could not resume conversion"}), 400


@app.route('/api/stop', methods=['POST'])
def stop_conversion():
    """Stop the conversion process."""
    if worker is None:
        return jsonify({"error": "Worker not initialized"}), 500
    
    success = worker.stop()
    
    if success:
        logger.info("Conversion stopped via API")
        return jsonify({"success": True, "message": "Conversion stopped"})
    else:
        return jsonify({"success": False, "message": "Could not stop conversion"}), 400


@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current configuration (sanitized)."""
    return jsonify({
        "input_dir": config.get("input_dir"),
        "output_dir": config.get("output_dir"),
        "max_workers": config.get("conversion", {}).get("max_workers", 4),
        "overwrite": config.get("conversion", {}).get("overwrite", False)
    })


# =============================================================================
# Main
# =============================================================================

def main():
    """Run the Flask server."""
    server_config = config.get("server", {})
    host = server_config.get("host", "127.0.0.1")
    port = server_config.get("port", 8787)
    
    logger.info(f"Starting server on http://{host}:{port}")
    
    # Run Flask
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
