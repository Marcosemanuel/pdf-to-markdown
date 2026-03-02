"""
Worker module for queue management and parallel processing.
"""
import time
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, Future
from threading import Thread, Event
from typing import Dict, Any, Optional, List

from .state import StateManager
from .converters import convert_pdf_to_markdown
from .utils import scan_pdf_files, generate_report


logger = logging.getLogger("pdf_converter")


class ConversionWorker:
    """
    Manages PDF conversion queue with pause/resume support.
    """
    
    def __init__(self, config: Dict[str, Any], state_manager: StateManager):
        self.config = config
        self.state = state_manager
        
        self.input_dir = Path(config["input_dir"])
        self.output_dir = Path(config["output_dir"])
        self.app_dir = Path(config["app_dir"])
        self.tmp_dir = self.app_dir / "tmp"
        
        # Conversion settings
        conv_config = config.get("conversion", {})
        self.max_workers = conv_config.get("max_workers", 4)
        self.overwrite = conv_config.get("overwrite", False)
        self.min_chars_per_page = conv_config.get("min_chars_per_page", 50)
        self.sample_pages = conv_config.get("sample_pages", 3)
        self.ocr_timeout = conv_config.get("ocr_timeout", 600)
        
        # Control events
        self._pause_event = Event()
        self._stop_event = Event()
        self._worker_thread: Optional[Thread] = None
        self._executor: Optional[ThreadPoolExecutor] = None
        
        # Initially not paused
        self._pause_event.set()
    
    def start(self) -> bool:
        """Start the conversion process."""
        current_status = self.state.get_status()
        
        if current_status == "running":
            logger.warning("Worker is already running")
            return False
        
        # If resuming, don't re-scan
        if current_status == "paused":
            logger.info("Resuming from paused state")
            self._stop_event.clear()
            self._pause_event.set()
            self.state.set_status("running")
            
            if self._worker_thread is None or not self._worker_thread.is_alive():
                self._start_worker_thread()
            
            return True
        
        # Fresh start - scan for PDFs
        logger.info(f"Scanning for PDFs in: {self.input_dir}")
        pdf_files = scan_pdf_files(str(self.input_dir))
        
        if not pdf_files:
            logger.warning("No PDF files found")
            return False
        
        logger.info(f"Found {len(pdf_files)} PDF files")
        
        # Initialize job queue
        pending = self.state.initialize_jobs(pdf_files, self.output_dir, self.overwrite)
        
        if pending == 0:
            logger.info("All files already converted (skipped)")
            self.state.set_status("stopped")
            self._generate_final_report()
            return True
        
        logger.info(f"{pending} files to process")
        
        # Reset control events
        self._stop_event.clear()
        self._pause_event.set()
        
        # Start worker thread
        self.state.set_status("running")
        self._start_worker_thread()
        
        return True
    
    def _start_worker_thread(self) -> None:
        """Start the background worker thread."""
        self._worker_thread = Thread(target=self._process_queue, daemon=True)
        self._worker_thread.start()
    
    def pause(self) -> bool:
        """Pause the conversion process."""
        if self.state.get_status() != "running":
            return False
        
        logger.info("Pausing conversion...")
        self._pause_event.clear()
        self.state.set_status("paused")
        return True
    
    def resume(self) -> bool:
        """Resume the conversion process."""
        if self.state.get_status() != "paused":
            return False
        
        logger.info("Resuming conversion...")
        self._pause_event.set()
        self.state.set_status("running")
        
        # Restart worker thread if needed
        if self._worker_thread is None or not self._worker_thread.is_alive():
            self._start_worker_thread()
        
        return True
    
    def stop(self) -> bool:
        """Stop the conversion process."""
        current_status = self.state.get_status()
        
        if current_status == "stopped":
            return False
        
        logger.info("Stopping conversion...")
        self._stop_event.set()
        self._pause_event.set()  # Unpause to let threads exit
        
        self.state.set_status("stopped")
        
        # Generate report
        self._generate_final_report()
        
        return True
    
    def _process_queue(self) -> None:
        """Main processing loop."""
        logger.info("Worker thread started")
        
        try:
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                self._executor = executor
                futures: Dict[Future, Dict] = {}
                
                while not self._stop_event.is_set():
                    # Check for pause
                    if not self._pause_event.is_set():
                        time.sleep(0.5)
                        continue
                    
                    # Get next job
                    job = self.state.get_next_pending_job()
                    
                    if job is None:
                        # No more pending jobs
                        if not futures:
                            # No running jobs either
                            break
                        
                        # Wait for running jobs
                        time.sleep(0.5)
                        self._check_futures(futures)
                        continue
                    
                    # Submit job
                    future = executor.submit(
                        self._process_single,
                        job
                    )
                    futures[future] = job
                    
                    # Check completed futures
                    self._check_futures(futures)
                
                # Wait for remaining futures
                for future in list(futures.keys()):
                    try:
                        future.result(timeout=60)
                    except Exception as e:
                        job = futures[future]
                        logger.error(f"Job {Path(job['input']).name} failed: {e}")
                        self.state.update_job(job["id"], "failed", str(e))
                    finally:
                        del futures[future]
        
        except Exception as e:
            logger.error(f"Worker thread error: {e}")
        
        finally:
            self._executor = None
            
            # Check if stopped or completed
            if not self._stop_event.is_set():
                logger.info("All conversions completed")
                self.state.set_status("stopped")
                self._generate_final_report()
            
            logger.info("Worker thread stopped")
    
    def _check_futures(self, futures: Dict[Future, Dict]) -> None:
        """Check and process completed futures."""
        completed = []
        
        for future, job in futures.items():
            if future.done():
                completed.append(future)
                try:
                    future.result()
                except Exception as e:
                    logger.error(f"Job {Path(job['input']).name} failed: {e}")
                    self.state.update_job(job["id"], "failed", str(e))
        
        for future in completed:
            del futures[future]
    
    def _process_single(self, job: Dict) -> None:
        """Process a single PDF file."""
        pdf_path = job["input"]
        output_path = job["output"]
        
        try:
            success, used_ocr, error = convert_pdf_to_markdown(
                pdf_path,
                output_path,
                str(self.tmp_dir),
                self.min_chars_per_page,
                self.sample_pages,
                self.ocr_timeout
            )
            
            if success:
                self.state.update_job(job["id"], "done", None, used_ocr)
            else:
                self.state.update_job(job["id"], "failed", error or "Unknown error")
        
        except Exception as e:
            self.state.update_job(job["id"], "failed", str(e))
    
    def _generate_final_report(self) -> None:
        """Generate final conversion report."""
        try:
            progress = self.state.get_progress()
            failed_jobs = self.state.get_jobs_by_status("failed")
            
            report_path = generate_report(
                str(self.output_dir),
                progress,
                failed_jobs
            )
            
            logger.info(f"Report generated: {report_path}")
        except Exception as e:
            logger.error(f"Failed to generate report: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """Get current worker status."""
        state = self.state.get_state()
        progress = self.state.get_progress()
        
        return {
            "status": state.get("status", "stopped"),
            "current_file": state.get("current_file"),
            "started_at": state.get("started_at"),
            "paused_at": state.get("paused_at"),
            "progress": progress,
            "input_dir": str(self.input_dir),
            "output_dir": str(self.output_dir)
        }
