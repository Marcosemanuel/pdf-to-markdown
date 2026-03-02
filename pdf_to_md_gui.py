#!/usr/bin/env python3
"""
PDF to Markdown Converter - Desktop GUI Application (Intuitiva)
Modern UI with ttkbootstrap, sidebar layout, and simplified UX.
"""

import os
import sys
import shutil
import subprocess
import threading
import queue
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from datetime import datetime
from typing import Optional, List, Dict
from dataclasses import dataclass
from enum import Enum
import ctypes

# Enable DPI awareness on Windows
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

# Import ttkbootstrap
try:
    import ttkbootstrap as ttk
    from ttkbootstrap.constants import *
    try:
        from ttkbootstrap.widgets import ToolTip
    except ImportError:
        from ttkbootstrap.tooltip import ToolTip
    HAS_TTKBOOTSTRAP = True
except ImportError:
    from tkinter import ttk
    HAS_TTKBOOTSTRAP = False
    print("WARNING: ttkbootstrap not installed. Install with: pip install ttkbootstrap")
    # Dummy ToolTip to prevent crash if not installed
    class ToolTip:
        def __init__(self, widget, text): pass

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None
    print("WARNING: PyMuPDF not installed. Run: pip install pymupdf")


# =============================================================================
# Constants
# =============================================================================

DEFAULT_INPUT_DIR = r"C:\Users\Alienware Marcos\Desktop\PDF"
DEFAULT_OUTPUT_DIR = r"C:\Users\Alienware Marcos\Desktop\PDF TO MARKDOWN\md"
MIN_CHARS_PER_PAGE = 200
SAMPLE_PAGES = 3


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"
    OCR_DONE = "ocr_done"


class AppStatus(Enum):
    STOPPED = "Pronto para iniciar"
    RUNNING = "Trabalhando..."
    PAUSED = "Pausado"
    STOPPING = "Parando..."


@dataclass
class ConversionResult:
    pdf_path: str
    md_path: str
    status: JobStatus
    used_ocr: bool = False
    error: Optional[str] = None


@dataclass
class ConversionStats:
    total: int = 0
    done: int = 0
    ocr: int = 0
    failed: int = 0
    skipped: int = 0
    
    def processed(self) -> int:
        return self.done + self.failed + self.skipped
    
    def percentage(self) -> float:
        return (self.processed() / self.total * 100) if self.total > 0 else 0.0


# =============================================================================
# PDF Conversion Functions
# =============================================================================

def check_ocrmypdf_available() -> bool:
    return shutil.which("ocrmypdf") is not None

def check_tesseract_available() -> bool:
    return shutil.which("tesseract") is not None

def is_scanned_pdf(pdf_path: str) -> bool:
    if fitz is None:
        return False
    try:
        doc = fitz.open(pdf_path)
        total_pages = len(doc)
        if total_pages == 0:
            doc.close()
            return True
        pages_to_check = min(SAMPLE_PAGES, total_pages)
        step = max(1, total_pages // pages_to_check)
        total_chars = 0
        for i in range(0, total_pages, step):
            if i >= total_pages:
                break
            page = doc[i]
            text = page.get_text().replace('\n', '').replace(' ', '')
            total_chars += len(text)
        doc.close()
        return (total_chars / pages_to_check) < MIN_CHARS_PER_PAGE
    except Exception:
        return False

def extract_text_pymupdf(pdf_path: str) -> str:
    if fitz is None:
        raise RuntimeError("PyMuPDF not installed")
    doc = fitz.open(pdf_path)
    text_parts = []
    for page_num, page in enumerate(doc):
        page_text = page.get_text()
        if page_text.strip():
            text_parts.append(f"<!-- Page {page_num + 1} -->\n\n{page_text}")
    doc.close()
    return "\n\n".join(text_parts)

def run_ocr(pdf_path: str, output_pdf: str, lang: str = "por") -> bool:
    if not check_ocrmypdf_available():
        return False
    cmd = [
        "ocrmypdf", "--skip-text", "--force-ocr", "--optimize", "1",
        "--output-type", "pdf", "--language", lang, "--deskew", "--jobs", "2",
        str(pdf_path), str(output_pdf)
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        return result.returncode == 0 or Path(output_pdf).exists()
    except Exception:
        return False

def cleanup_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace('\x00', '')
    lines = [line.rstrip() for line in text.split('\n')]
    result, blank_count = [], 0
    for line in lines:
        if not line:
            blank_count += 1
            if blank_count <= 3:
                result.append(line)
        else:
            blank_count = 0
            result.append(line)
    return '\n'.join(result)

def convert_single_pdf(pdf_path: str, md_path: str, tmp_dir: str, 
                       ocr_lang: str = "por", overwrite: bool = False) -> ConversionResult:
    pdf_name = Path(pdf_path).name
    md_file = Path(md_path)
    
    if md_file.exists() and not overwrite:
        return ConversionResult(pdf_path, md_path, JobStatus.SKIPPED)
    
    try:
        used_ocr = False
        if is_scanned_pdf(pdf_path) and check_ocrmypdf_available():
            tmp_path = Path(tmp_dir)
            tmp_path.mkdir(parents=True, exist_ok=True)
            ocr_pdf = tmp_path / f"{Path(pdf_path).stem}_ocr.pdf"
            try:
                if run_ocr(pdf_path, str(ocr_pdf), ocr_lang):
                    text = extract_text_pymupdf(str(ocr_pdf))
                    used_ocr = True
                else:
                    text = extract_text_pymupdf(pdf_path)
            finally:
                if ocr_pdf.exists():
                    ocr_pdf.unlink(missing_ok=True)
        else:
            text = extract_text_pymupdf(pdf_path)
        
        text = cleanup_text(text)
        if not text.strip():
            return ConversionResult(pdf_path, md_path, JobStatus.FAILED, error="Não foi possível ler texto")
        
        md_content = f"# {Path(pdf_path).stem}\n\n> Converted from: `{pdf_name}`\n\n---\n\n{text}"
        md_file.parent.mkdir(parents=True, exist_ok=True)
        md_file.write_text(md_content, encoding='utf-8')
        
        return ConversionResult(pdf_path, md_path, 
                               JobStatus.OCR_DONE if used_ocr else JobStatus.DONE, 
                               used_ocr=used_ocr)
    except Exception as e:
        return ConversionResult(pdf_path, md_path, JobStatus.FAILED, error=str(e))


# =============================================================================
# Worker Thread
# =============================================================================

class ConversionWorker:
    def __init__(self, pdf_files: List[Path], output_dir: Path, result_queue: queue.Queue,
                 workers: int = 4, ocr_lang: str = "por", overwrite: bool = False):
        self.pdf_files = pdf_files
        self.output_dir = output_dir
        self.result_queue = result_queue
        self.workers = workers
        self.ocr_lang = ocr_lang
        self.overwrite = overwrite
        self.tmp_dir = output_dir / "_tmp_ocr"
        self.pause_event = threading.Event()
        self.stop_event = threading.Event()
        self.pause_event.set()
        self.thread = None
        self.stats = ConversionStats(total=len(pdf_files))
        self.start_time = None
    
    def start(self):
        self.start_time = time.time()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
    
    def pause(self): self.pause_event.clear()
    def resume(self): self.pause_event.set()
    def stop(self):
        self.stop_event.set()
        self.pause_event.set()
    
    def get_eta(self) -> str:
        if not self.start_time or self.stats.processed() == 0:
            return "--:--"
        elapsed = time.time() - self.start_time
        rate = self.stats.processed() / elapsed
        remaining = self.stats.total - self.stats.processed()
        if rate > 0:
            eta_seconds = remaining / rate
            mins, secs = divmod(int(eta_seconds), 60)
            return f"{mins:02d}m {secs:02d}s"
        return "--:--"
    
    def _run(self):
        try:
            with ThreadPoolExecutor(max_workers=self.workers) as executor:
                futures = {}
                for pdf_path in self.pdf_files:
                    if self.stop_event.is_set():
                        break
                    while not self.pause_event.is_set() and not self.stop_event.is_set():
                        time.sleep(0.1)
                    if self.stop_event.is_set():
                        break
                    md_path = self.output_dir / f"{pdf_path.stem}.md"
                    future = executor.submit(convert_single_pdf, str(pdf_path), str(md_path),
                                           str(self.tmp_dir), self.ocr_lang, self.overwrite)
                    futures[future] = pdf_path
                
                for future in as_completed(futures):
                    if self.stop_event.is_set():
                        break
                    try:
                        result = future.result(timeout=60)
                        self._update_stats(result)
                        self.result_queue.put(("result", result))
                    except Exception as e:
                        pdf_path = futures[future]
                        result = ConversionResult(str(pdf_path), 
                                                str(self.output_dir / f"{pdf_path.stem}.md"),
                                                JobStatus.FAILED, error=str(e))
                        self._update_stats(result)
                        self.result_queue.put(("result", result))
        except Exception as e:
            self.result_queue.put(("error", str(e)))
        finally:
            shutil.rmtree(self.tmp_dir, ignore_errors=True)
            self.result_queue.put(("done", self.stats))
    
    def _update_stats(self, result: ConversionResult):
        if result.status == JobStatus.DONE:
            self.stats.done += 1
        elif result.status == JobStatus.OCR_DONE:
            self.stats.done += 1
            self.stats.ocr += 1
        elif result.status == JobStatus.FAILED:
            self.stats.failed += 1
        elif result.status == JobStatus.SKIPPED:
            self.stats.skipped += 1


# =============================================================================
# GUI Application
# =============================================================================

class PDFToMarkdownApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PDF to Markdown - Conversor Simplificado")
        
        # Determine icon path
        try:
            icon_path = Path(__file__).parent / "icon.png"
            if icon_path.exists():
                img = tk.PhotoImage(file=str(icon_path))
                self.root.iconphoto(True, img)
        except Exception:
            pass
        
        # State
        self.worker = None
        self.result_queue = queue.Queue()
        self.app_status = AppStatus.STOPPED
        self.stats = ConversionStats()
        
        # Variables
        self.mode_var = tk.StringVar(value="directory")
        self.input_path_var = tk.StringVar(value=DEFAULT_INPUT_DIR)
        self.output_path_var = tk.StringVar(value=DEFAULT_OUTPUT_DIR)
        self.workers_var = tk.IntVar(value=min(4, os.cpu_count() or 4))
        self.ocr_lang_var = tk.StringVar(value="por")
        self.overwrite_var = tk.BooleanVar(value=False)
        
        self._build_ui()
        self._start_polling()
    
    def _build_ui(self):
        # Configure layout (Sidebar | Main)
        self.root.columnconfigure(0, weight=0)
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        self._build_sidebar()
        self._build_main_area()
    
    def _build_sidebar(self):
        sidebar = ttk.Frame(self.root)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
        
        # Title
        ttk.Label(sidebar, text="📄 PDF → MD", font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(0, 2))
        ttk.Label(sidebar, text="Conversor Automático", font=("Segoe UI", 10), foreground="#aaa").pack(anchor="w")
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", pady=20)
        
        # 1. O que converter?
        ttk.Label(sidebar, text="1. O que você quer converter?", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 10))
        
        mode_frame = ttk.Frame(sidebar)
        mode_frame.pack(fill="x", pady=(0, 15))
        
        rb1 = ttk.Radiobutton(mode_frame, text="Uma Pasta Inteira (Vários PDFs)", variable=self.mode_var, value="directory")
        rb1.pack(anchor="w", pady=2)
        ToolTip(rb1, text="Escolha esta opção para converter automaticamente\ntodos os PDFs dentro de uma pasta.")
        
        rb2 = ttk.Radiobutton(mode_frame, text="Apenas Um Arquivo", variable=self.mode_var, value="file")
        rb2.pack(anchor="w", pady=2)
        ToolTip(rb2, text="Escolha esta opção para converter\num único arquivo PDF específico.")
        
        # Input Path
        ttk.Label(sidebar, text="Local dos Arquivos PDF:", font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 5))
        
        input_row = ttk.Frame(sidebar)
        input_row.pack(fill="x", pady=(0, 20))
        
        self.input_entry = ttk.Entry(input_row, textvariable=self.input_path_var)
        self.input_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ToolTip(self.input_entry, text="Caminho onde seus arquivos PDF estão salvos.")
        
        if HAS_TTKBOOTSTRAP:
            btn_choose = ttk.Button(input_row, text="📂 Buscar...", command=self._choose_input, bootstyle="outline")
        else:
            btn_choose = ttk.Button(input_row, text="📂 Buscar...", command=self._choose_input)
        btn_choose.pack(side="right")
        
        # 2. Onde salvar?
        ttk.Label(sidebar, text="2. Onde salvar o resultado?", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 10))
        ttk.Label(sidebar, text="Pasta de Saída (Markdown):", font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 5))
        
        output_row = ttk.Frame(sidebar)
        output_row.pack(fill="x", pady=(0, 20))
        
        self.output_entry = ttk.Entry(output_row, textvariable=self.output_path_var)
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ToolTip(self.output_entry, text="Onde os arquivos convertidos (.md) serão criados.")
        
        if HAS_TTKBOOTSTRAP:
            btn_out = ttk.Button(output_row, text="📂 Escolher...", command=self._choose_output, bootstyle="outline")
        else:
            btn_out = ttk.Button(output_row, text="📂 Escolher...", command=self._choose_output)
        btn_out.pack(side="right")
        
        # 3. Opções Avançadas (Collapsible ideally, but kept visible for now)
        ttk.Label(sidebar, text="3. Opções (Opcional)", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 10))
        
        opts_frame = ttk.Frame(sidebar)
        opts_frame.pack(fill="x")
        
        # Language
        lang_row = ttk.Frame(opts_frame)
        lang_row.pack(fill="x", pady=2)
        lbl_lang = ttk.Label(lang_row, text="Idioma do Texto:", width=15)
        lbl_lang.pack(side="left")
        entry_lang = ttk.Entry(lang_row, textvariable=self.ocr_lang_var, width=10)
        entry_lang.pack(side="right")
        ToolTip(entry_lang, text="Código do idioma para OCR usar em imagens (ex: por, eng, por+eng).")
        
        # Checkbox
        chk = ttk.Checkbutton(opts_frame, text="Refazer arquivos já existentes", variable=self.overwrite_var)
        chk.pack(anchor="w", pady=5)
        ToolTip(chk, text="Se marcado, vai converter novamente arquivos que já foram convertidos antes.\nSe desmarcado, pula arquivos já prontos.")
        
        # Spacer
        ttk.Frame(sidebar).pack(fill="both", expand=True)
        
        # Action Button
        if HAS_TTKBOOTSTRAP:
            self.start_btn = ttk.Button(
                sidebar, text="▶  INICIAR CONVERSÃO", 
                command=self._start_conversion, 
                bootstyle="success", width=25
            )
        else:
            self.start_btn = ttk.Button(sidebar, text="▶  INICIAR CONVERSÃO", command=self._start_conversion)
        self.start_btn.pack(fill="x", ipady=12, pady=(0, 10))
        
        # Status Footer
        status_frame = ttk.Frame(sidebar)
        status_frame.pack(fill="x")
        
        if check_ocrmypdf_available():
            ttk.Label(status_frame, text="✓ Leitura Inteligente (OCR) Ativa", foreground="#28a745", font=("Segoe UI", 9)).pack(side="left")
        else:
            ttk.Label(status_frame, text="⚠ Sem Leitura de Imagem (OCR ausente)", foreground="#ffc107", font=("Segoe UI", 9)).pack(side="left")

    
    def _build_main_area(self):
        main = ttk.Frame(self.root)
        main.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)
        
        # Header Status
        header = ttk.Frame(main)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        
        self.status_icon = ttk.Label(header, text="●", font=("", 24), foreground="gray")
        self.status_icon.pack(side="left", padx=(0, 15))
        
        text_frame = ttk.Frame(header)
        text_frame.pack(side="left")
        
        self.status_label = ttk.Label(text_frame, text="Pronto para iniciar", font=("Segoe UI", 16, "bold"))
        self.status_label.pack(anchor="w")
        
        self.current_status_detail = ttk.Label(text_frame, text="Selecione os arquivos e clique em iniciar.", foreground="gray")
        self.current_status_detail.pack(anchor="w")
        
        self.eta_label = ttk.Label(header, text="", font=("Segoe UI", 12))
        self.eta_label.pack(side="right")
        
        # Cards
        cards_frame = ttk.Frame(main)
        cards_frame.grid(row=1, column=0, sticky="ew", pady=(0, 20))
        
        self.card_labels = {}
        # Simple stats for user
        stats_def = [
            ("total", "Total de Arquivos", "secondary"),
            ("done", "Sucesso", "success"),
            ("failed", "Falhas", "danger")
        ]
        
        for i, (key, title, color) in enumerate(stats_def):
            cards_frame.columnconfigure(i, weight=1)
            if HAS_TTKBOOTSTRAP:
                card = ttk.Frame(cards_frame, bootstyle=f"{color}-bg")
            else:
                card = ttk.Frame(cards_frame, relief="raised", borderwidth=1)
            card.grid(row=0, column=i, sticky="ew", padx=5)
            
            inner = ttk.Frame(card)
            # Use separate padding packing if LabelFrame doesn't support it
            inner.pack(fill="both", padx=15, pady=15)
            
            val = ttk.Label(inner, text="0", font=("Segoe UI", 24, "bold"))
            val.pack()
            ttk.Label(inner, text=title, font=("Segoe UI", 10)).pack()
            self.card_labels[key] = val
            
        # Progress Bar
        self.progress_bar = ttk.Progressbar(main, mode="determinate")
        if HAS_TTKBOOTSTRAP:
            self.progress_bar.configure(bootstyle="success-striped")
        self.progress_bar.grid(row=3, column=0, sticky="ew", pady=(10, 5))
        
        self.progress_text = ttk.Label(main, text="0%", font=("Segoe UI", 10, "bold"))
        self.progress_text.grid(row=3, column=1, padx=(10,0))
        
        # Controls (Pause/Stop)
        ctrl_frame = ttk.Frame(main)
        ctrl_frame.grid(row=4, column=0, sticky="ew", pady=(0, 20))
        
        if HAS_TTKBOOTSTRAP:
            self.stop_btn = ttk.Button(ctrl_frame, text="⏹ Parar Tudo", command=self._stop_conversion, state="disabled", bootstyle="danger-outline")
            self.pause_btn = ttk.Button(ctrl_frame, text="⏸ Pausar", command=self._toggle_pause, state="disabled", bootstyle="warning-outline")
        else:
            self.stop_btn = ttk.Button(ctrl_frame, text="⏹ Parar Tudo", command=self._stop_conversion, state="disabled")
            self.pause_btn = ttk.Button(ctrl_frame, text="⏸ Pausar", command=self._toggle_pause, state="disabled")
        
        self.stop_btn.pack(side="right")
        self.pause_btn.pack(side="right", padx=10)
        
        # Log Area
        log_group = ttk.LabelFrame(main, text="Histórico de Atividades")
        log_group.grid(row=2, column=0, columnspan=2, sticky="nsew")
        
        self.log_text = ScrolledText(log_group, height=10, state="disabled", font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_configure("ok", foreground="green")
        self.log_text.tag_configure("fail", foreground="red")
        self.log_text.tag_configure("info", foreground="blue")
    
    def _choose_input(self):
        if self.mode_var.get() == "file":
            path = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        else:
            path = filedialog.askdirectory()
        if path:
            self.input_path_var.set(path)
    
    def _choose_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output_path_var.set(path)
    
    def _update_ui(self):
        is_running = self.app_status in (AppStatus.RUNNING, AppStatus.PAUSED)
        
        # Main Button State
        self.start_btn.configure(state="disabled" if is_running else "normal")
        
        # Controls State
        self.stop_btn.configure(state="normal" if is_running else "disabled")
        self.pause_btn.configure(state="normal" if self.app_status == AppStatus.RUNNING else "disabled")
        if self.app_status == AppStatus.PAUSED:
            self.pause_btn.configure(state="normal", text="▶ Continuar")
        else:
            self.pause_btn.configure(text="⏸ Pausar")
            
        # Status Text & Color
        self.status_label.configure(text=self.app_status.value)
        colors = {AppStatus.STOPPED: "gray", AppStatus.RUNNING: "#28a745", AppStatus.PAUSED: "#ffc107", AppStatus.STOPPING: "#dc3545"}
        self.status_icon.configure(foreground=colors.get(self.app_status, "gray"))
        
        # Update Cards
        self.card_labels["total"].configure(text=str(self.stats.total))
        self.card_labels["done"].configure(text=str(self.stats.done))
        self.card_labels["failed"].configure(text=str(self.stats.failed))
        
        # Progress & ETA
        pct = self.stats.percentage()
        self.progress_bar["value"] = pct
        self.progress_text.configure(text=f"{pct:.1f}%")
        
        if self.worker and self.app_status == AppStatus.RUNNING:
            self.eta_label.configure(text=f"Tempo restante: {self.worker.get_eta()}")
        else:
            self.eta_label.configure(text="")

    def _log(self, msg, tag=""):
        self.log_text.configure(state="normal")
        ts = datetime.now().strftime("%H:%M")
        self.log_text.insert("end", f"[{ts}] {msg}\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _start_conversion(self):
        if fitz is None:
            messagebox.showerror("Erro de Instalação", "O componente principal (PyMuPDF) não foi encontrado.")
            return
            
        # Validate Input
        input_p = self.input_path_var.get().strip()
        if not input_p:
            messagebox.showwarning("Atenção", "Por favor, escolha onde estão os arquivos PDF.")
            return
        
        # Gather Files
        path = Path(input_p)
        files = []
        if self.mode_var.get() == "file":
            if path.exists() and path.suffix.lower() == ".pdf":
                files = [path]
        elif path.is_dir():
             files = list(path.rglob("*.pdf"))
        
        if not files:
            messagebox.showinfo("Nenhum Arquivo", "Não encontrei nenhum arquivo PDF na pasta selecionada.")
            return
            
        # Confirm lots of files
        if len(files) > 1000:
            if not messagebox.askyesno("Muitos Arquivos", f"Encontrei {len(files)} arquivos. Isso pode demorar um pouco. Quer continuar?"):
                return

        # Start
        output_dir = Path(self.output_path_var.get())
        output_dir.mkdir(parents=True, exist_ok=True)
        
        self.stats = ConversionStats(total=len(files))
        self.result_queue = queue.Queue()
        
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self._log(f"Iniciando conversão de {len(files)} arquivo(s)...", "info")
        
        self.worker = ConversionWorker(
            files, output_dir, self.result_queue,
            self.workers_var.get(), self.ocr_lang_var.get(), self.overwrite_var.get()
        )
        
        self.app_status = AppStatus.RUNNING
        self._update_ui()
        self.worker.start()
        
    def _stop_conversion(self):
        if self.worker:
            self.app_status = AppStatus.STOPPING
            self.worker.stop()
            self._update_ui()
            self._log("Processo interrompido pelo usuário.", "fail")

    def _toggle_pause(self):
        if self.worker:
            if self.app_status == AppStatus.RUNNING:
                self.worker.pause()
                self.app_status = AppStatus.PAUSED
                self._log("Pausado.")
            elif self.app_status == AppStatus.PAUSED:
                self.worker.resume()
                self.app_status = AppStatus.RUNNING
                self._log("Continuando...")
            self._update_ui()

    def _start_polling(self):
        try:
            while True:
                msg, data = self.result_queue.get_nowait()
                if msg == "result":
                    name = Path(data.pdf_path).name
                    if data.status == JobStatus.DONE:
                        self.stats.done += 1
                        self._log(f"Sucesso: {name}", "ok")
                    elif data.status == JobStatus.OCR_DONE:
                        self.stats.done += 1
                        self.stats.ocr += 1
                        self._log(f"Sucesso (com OCR): {name}", "ok")
                    elif data.status == JobStatus.FAILED:
                        self.stats.failed += 1
                        self._log(f"Falha: {name} - {data.error}", "fail")
                    elif data.status == JobStatus.SKIPPED:
                        self.stats.skipped += 1
                        self._log(f"Pulado (já existe): {name}", "info")
                        
                    self.current_status_detail.configure(text=f"Processando: {name}")
                    self._update_ui()
                    
                elif msg == "done":
                    # Finished
                    self.stats = data
                    self.app_status = AppStatus.STOPPED
                    self.current_status_detail.configure(text="Concluído!")
                    self._update_ui()
                    messagebox.showinfo("Sucesso", f"Processo finalizado!\n{data.done} convertidos com sucesso.")
                    
        except queue.Empty:
            pass
        self.root.after(200, self._start_polling)


def main():
    if HAS_TTKBOOTSTRAP:
        root = ttk.Window(title="PDF to Markdown", themename="darkly", size=(950, 720))
    else:
        root = tk.Tk()
        root.geometry("950x720")
    PDFToMarkdownApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
