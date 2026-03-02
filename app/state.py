"""
State management with file locking for persistent state.
"""
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime
from threading import Lock
import portalocker


class StateManager:
    """Thread-safe state manager with file persistence."""
    
    DEFAULT_STATE = {
        "status": "stopped",  # stopped, running, paused
        "jobs": [],
        "current_file": None,
        "started_at": None,
        "paused_at": None,
        "stats": {
            "total": 0,
            "done": 0,
            "failed": 0,
            "skipped": 0,
            "ocr_processed": 0,
            "pending": 0,
            "running": 0
        },
        "last_updated": None
    }
    
    def __init__(self, app_dir: str):
        self.app_dir = Path(app_dir)
        self.app_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.app_dir / "state.json"
        self.lock_file = self.app_dir / "state.lock"
        self._memory_lock = Lock()
        self._state: Optional[Dict] = None
        
    def _read_state(self) -> Dict:
        """Read state from disk with file locking."""
        if not self.state_file.exists():
            return self.DEFAULT_STATE.copy()
        
        try:
            with portalocker.Lock(self.lock_file, 'r', timeout=5) as lock:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except (json.JSONDecodeError, portalocker.LockException, FileNotFoundError):
            return self.DEFAULT_STATE.copy()
    
    def _write_state(self, state: Dict) -> None:
        """Write state to disk with file locking."""
        state["last_updated"] = datetime.now().isoformat()
        
        try:
            with portalocker.Lock(self.lock_file, 'w', timeout=5):
                with open(self.state_file, 'w', encoding='utf-8') as f:
                    json.dump(state, f, indent=2, ensure_ascii=False)
        except portalocker.LockException as e:
            print(f"Warning: Could not acquire lock: {e}")
    
    def get_state(self) -> Dict:
        """Get current state."""
        with self._memory_lock:
            if self._state is None:
                self._state = self._read_state()
            return self._state.copy()
    
    def update_state(self, updates: Dict) -> Dict:
        """Update state with given values."""
        with self._memory_lock:
            if self._state is None:
                self._state = self._read_state()
            
            for key, value in updates.items():
                if key == "stats" and isinstance(value, dict):
                    self._state.setdefault("stats", {}).update(value)
                else:
                    self._state[key] = value
            
            self._write_state(self._state)
            return self._state.copy()
    
    def set_status(self, status: str) -> None:
        """Set the conversion status."""
        updates = {"status": status}
        if status == "running":
            updates["started_at"] = datetime.now().isoformat()
            updates["paused_at"] = None
        elif status == "paused":
            updates["paused_at"] = datetime.now().isoformat()
        elif status == "stopped":
            updates["current_file"] = None
        self.update_state(updates)
    
    def get_status(self) -> str:
        """Get current status."""
        return self.get_state().get("status", "stopped")
    
    def initialize_jobs(self, pdf_files: List[Path], output_dir: Path, overwrite: bool = False) -> int:
        """Initialize job queue from list of PDF files."""
        jobs = []
        skipped = 0
        
        for pdf_path in pdf_files:
            stem = pdf_path.stem
            output_path = output_dir / f"{stem}.md"
            
            # Check if already exists
            if output_path.exists() and not overwrite:
                jobs.append({
                    "id": str(pdf_path),
                    "input": str(pdf_path),
                    "output": str(output_path),
                    "status": "skipped",
                    "attempts": 0,
                    "error": None,
                    "used_ocr": False,
                    "completed_at": datetime.now().isoformat()
                })
                skipped += 1
            else:
                jobs.append({
                    "id": str(pdf_path),
                    "input": str(pdf_path),
                    "output": str(output_path),
                    "status": "pending",
                    "attempts": 0,
                    "error": None,
                    "used_ocr": False,
                    "completed_at": None
                })
        
        total = len(jobs)
        pending = total - skipped
        
        self.update_state({
            "jobs": jobs,
            "stats": {
                "total": total,
                "done": 0,
                "failed": 0,
                "skipped": skipped,
                "ocr_processed": 0,
                "pending": pending,
                "running": 0
            }
        })
        
        return pending
    
    def get_next_pending_job(self) -> Optional[Dict]:
        """Get next pending job and mark it as running."""
        with self._memory_lock:
            if self._state is None:
                self._state = self._read_state()
            
            for job in self._state.get("jobs", []):
                if job["status"] == "pending":
                    job["status"] = "running"
                    self._state["current_file"] = Path(job["input"]).name
                    
                    # Update stats
                    stats = self._state.get("stats", {})
                    stats["pending"] = stats.get("pending", 1) - 1
                    stats["running"] = stats.get("running", 0) + 1
                    self._state["stats"] = stats
                    
                    self._write_state(self._state)
                    return job.copy()
            
            return None
    
    def update_job(self, job_id: str, status: str, error: Optional[str] = None, used_ocr: bool = False) -> None:
        """Update job status."""
        with self._memory_lock:
            if self._state is None:
                self._state = self._read_state()
            
            for job in self._state.get("jobs", []):
                if job["id"] == job_id:
                    old_status = job["status"]
                    job["status"] = status
                    job["error"] = error
                    job["used_ocr"] = used_ocr
                    job["attempts"] += 1
                    
                    if status in ("done", "failed", "skipped"):
                        job["completed_at"] = datetime.now().isoformat()
                    
                    # Update stats
                    stats = self._state.get("stats", {})
                    
                    if old_status == "running":
                        stats["running"] = max(0, stats.get("running", 1) - 1)
                    
                    if status == "done":
                        stats["done"] = stats.get("done", 0) + 1
                        if used_ocr:
                            stats["ocr_processed"] = stats.get("ocr_processed", 0) + 1
                    elif status == "failed":
                        stats["failed"] = stats.get("failed", 0) + 1
                    
                    self._state["stats"] = stats
                    
                    # Clear current file if not running anymore
                    current = self._state.get("current_file")
                    if current and current == Path(job_id).name:
                        # Check if there are other running jobs
                        running_count = sum(1 for j in self._state.get("jobs", []) if j["status"] == "running")
                        if running_count == 0:
                            self._state["current_file"] = None
                    
                    self._write_state(self._state)
                    break
    
    def get_jobs_by_status(self, status: str) -> List[Dict]:
        """Get all jobs with given status."""
        state = self.get_state()
        return [j for j in state.get("jobs", []) if j["status"] == status]
    
    def has_pending_work(self) -> bool:
        """Check if there's pending work."""
        state = self.get_state()
        stats = state.get("stats", {})
        return stats.get("pending", 0) > 0 or stats.get("running", 0) > 0
    
    def get_progress(self) -> Dict:
        """Get progress information."""
        state = self.get_state()
        stats = state.get("stats", {})
        total = stats.get("total", 0)
        done = stats.get("done", 0)
        skipped = stats.get("skipped", 0)
        failed = stats.get("failed", 0)
        
        completed = done + skipped + failed
        percentage = (completed / total * 100) if total > 0 else 0
        
        return {
            "total": total,
            "done": done,
            "skipped": skipped,
            "failed": failed,
            "ocr_processed": stats.get("ocr_processed", 0),
            "pending": stats.get("pending", 0),
            "running": stats.get("running", 0),
            "completed": completed,
            "percentage": round(percentage, 1)
        }
    
    def reset(self) -> None:
        """Reset state to defaults."""
        with self._memory_lock:
            self._state = self.DEFAULT_STATE.copy()
            self._write_state(self._state)
