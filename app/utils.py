"""
Utility functions for the PDF converter.
"""
import os
import json
import logging
import shutil
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime
from collections import deque


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load configuration from JSON file."""
    if config_path is None:
        # Default: look for config.json in project root
        project_root = Path(__file__).parent.parent
        config_path = project_root / "config.json"
    else:
        config_path = Path(config_path)
    
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def setup_logging(app_dir: str, max_size_mb: int = 10) -> logging.Logger:
    """Setup logging with file rotation."""
    log_dir = Path(app_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"
    
    # Simple size-based rotation
    if log_file.exists():
        size_mb = log_file.stat().st_size / (1024 * 1024)
        if size_mb > max_size_mb:
            # Rotate: rename old log
            backup = log_dir / f"app.log.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            log_file.rename(backup)
    
    logger = logging.getLogger("pdf_converter")
    logger.setLevel(logging.DEBUG)
    
    # File handler
    fh = logging.FileHandler(log_file, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    
    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    
    formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    fh.setFormatter(formatter)
    ch.setFormatter(formatter)
    
    if not logger.handlers:
        logger.addHandler(fh)
        logger.addHandler(ch)
    
    return logger


def get_log_tail(app_dir: str, num_lines: int = 50) -> List[str]:
    """Get last N lines from log file."""
    log_file = Path(app_dir) / "app.log"
    
    if not log_file.exists():
        return []
    
    try:
        with open(log_file, 'r', encoding='utf-8', errors='replace') as f:
            # Use deque for efficient tail
            return list(deque(f, maxlen=num_lines))
    except Exception:
        return []


def scan_pdf_files(input_dir: str, recursive: bool = True) -> List[Path]:
    """Scan directory for PDF files."""
    input_path = Path(input_dir)
    
    if not input_path.exists():
        return []
    
    if recursive:
        return sorted(input_path.rglob("*.pdf"))
    else:
        return sorted(input_path.glob("*.pdf"))


def ensure_directories(config: Dict[str, Any]) -> None:
    """Ensure all required directories exist."""
    for key in ["output_dir", "app_dir"]:
        path = Path(config[key])
        path.mkdir(parents=True, exist_ok=True)
    
    # Create tmp directory for OCR
    tmp_dir = Path(config["app_dir"]) / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)


def cleanup_text(text: str) -> str:
    """Clean up extracted text."""
    if not text:
        return ""
    
    # Remove null bytes
    text = text.replace('\x00', '')
    
    # Normalize whitespace
    lines = text.split('\n')
    cleaned_lines = []
    
    empty_count = 0
    for line in lines:
        # Strip trailing whitespace
        line = line.rstrip()
        
        if not line:
            empty_count += 1
            # Allow max 2 consecutive empty lines
            if empty_count <= 2:
                cleaned_lines.append(line)
        else:
            empty_count = 0
            cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)


def check_ocrmypdf_available() -> bool:
    """Check if ocrmypdf is available in the system."""
    return shutil.which("ocrmypdf") is not None


def check_tesseract_available() -> bool:
    """Check if tesseract is available in the system."""
    return shutil.which("tesseract") is not None


def generate_report(output_dir: str, stats: Dict, failed_jobs: List[Dict]) -> str:
    """Generate conversion report."""
    report_path = Path(output_dir) / "_conversion_report.txt"
    
    lines = [
        "=" * 60,
        "PDF to Markdown Conversion Report",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 60,
        "",
        "SUMMARY",
        "-" * 40,
        f"Total files:     {stats.get('total', 0)}",
        f"Converted:       {stats.get('done', 0)}",
        f"Skipped:         {stats.get('skipped', 0)}",
        f"Failed:          {stats.get('failed', 0)}",
        f"OCR processed:   {stats.get('ocr_processed', 0)}",
        "",
    ]
    
    if failed_jobs:
        lines.extend([
            "FAILURES",
            "-" * 40,
        ])
        for job in failed_jobs:
            lines.append(f"  - {Path(job['input']).name}")
            if job.get('error'):
                lines.append(f"    Error: {job['error'][:100]}")
        lines.append("")
    
    lines.extend([
        "=" * 60,
        "END OF REPORT",
        "=" * 60,
    ])
    
    content = '\n'.join(lines)
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    return str(report_path)


def format_file_size(size_bytes: int) -> str:
    """Format file size in human readable format."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"
