"""
PDF to Markdown converters with OCR fallback.
"""
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Tuple, Optional
import logging

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

from .utils import cleanup_text, check_ocrmypdf_available, check_tesseract_available


logger = logging.getLogger("pdf_converter")


class ConversionError(Exception):
    """Custom exception for conversion errors."""
    pass


def is_scanned_pdf(pdf_path: str, min_chars_per_page: int = 50, sample_pages: int = 3) -> bool:
    """
    Detect if a PDF is scanned (image-based) by checking text content.
    
    Args:
        pdf_path: Path to PDF file
        min_chars_per_page: Minimum characters expected per page for text-based PDF
        sample_pages: Number of pages to sample for detection
    
    Returns:
        True if PDF appears to be scanned/image-based
    """
    if fitz is None:
        raise ConversionError("PyMuPDF (fitz) is not installed")
    
    try:
        doc = fitz.open(pdf_path)
        total_pages = len(doc)
        
        if total_pages == 0:
            doc.close()
            return True
        
        # Sample pages evenly
        pages_to_check = min(sample_pages, total_pages)
        step = max(1, total_pages // pages_to_check)
        
        low_text_pages = 0
        
        for i in range(0, total_pages, step):
            if i >= total_pages:
                break
            
            page = doc[i]
            text = page.get_text()
            
            # Count actual characters (excluding whitespace)
            char_count = len(text.replace('\n', '').replace(' ', '').replace('\t', ''))
            
            if char_count < min_chars_per_page:
                low_text_pages += 1
        
        doc.close()
        
        # If majority of sampled pages have low text, consider it scanned
        return low_text_pages > (pages_to_check / 2)
    
    except Exception as e:
        logger.warning(f"Error detecting if PDF is scanned: {e}")
        return False


def extract_text_pymupdf(pdf_path: str) -> str:
    """
    Extract text from PDF using PyMuPDF.
    
    Args:
        pdf_path: Path to PDF file
    
    Returns:
        Extracted text content
    """
    if fitz is None:
        raise ConversionError("PyMuPDF (fitz) is not installed")
    
    try:
        doc = fitz.open(pdf_path)
        text_parts = []
        
        for page_num, page in enumerate(doc):
            page_text = page.get_text()
            if page_text.strip():
                text_parts.append(f"<!-- Page {page_num + 1} -->\n\n{page_text}")
        
        doc.close()
        
        return "\n\n".join(text_parts)
    
    except Exception as e:
        raise ConversionError(f"PyMuPDF extraction failed: {e}")


def extract_text_with_ocr(pdf_path: str, tmp_dir: str, timeout: int = 600) -> str:
    """
    Extract text from scanned PDF using OCRmyPDF.
    
    Args:
        pdf_path: Path to PDF file
        tmp_dir: Temporary directory for intermediate files
        timeout: Timeout in seconds for OCR process
    
    Returns:
        Extracted text content
    """
    if not check_ocrmypdf_available():
        raise ConversionError("ocrmypdf is not installed or not in PATH")
    
    if not check_tesseract_available():
        raise ConversionError("tesseract is not installed or not in PATH")
    
    pdf_name = Path(pdf_path).stem
    tmp_path = Path(tmp_dir)
    tmp_path.mkdir(parents=True, exist_ok=True)
    
    # Create temporary OCR'd PDF
    ocr_pdf_path = tmp_path / f"{pdf_name}_ocr.pdf"
    
    try:
        # Run OCRmyPDF
        cmd = [
            "ocrmypdf",
            "--force-ocr",  # Force OCR even if text exists
            "--language", "por+eng",  # Portuguese + English
            "--skip-text",  # Skip pages that already have text
            "--jobs", "2",  # Parallel jobs
            "--output-type", "pdf",
            str(pdf_path),
            str(ocr_pdf_path)
        ]
        
        logger.info(f"Running OCR on: {Path(pdf_path).name}")
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tmp_dir
        )
        
        if result.returncode != 0:
            # OCRmyPDF returns non-zero for various reasons, some not fatal
            logger.warning(f"OCRmyPDF returned {result.returncode}: {result.stderr[:200]}")
        
        # If OCR'd PDF was created, extract text from it
        if ocr_pdf_path.exists():
            text = extract_text_pymupdf(str(ocr_pdf_path))
            return text
        else:
            # Fall back to original PDF extraction
            logger.warning(f"OCR failed, falling back to direct extraction")
            return extract_text_pymupdf(pdf_path)
    
    except subprocess.TimeoutExpired:
        raise ConversionError(f"OCR timeout after {timeout} seconds")
    
    except Exception as e:
        raise ConversionError(f"OCR failed: {e}")
    
    finally:
        # Cleanup temporary file
        if ocr_pdf_path.exists():
            try:
                ocr_pdf_path.unlink()
            except Exception:
                pass


def convert_pdf_to_markdown(
    pdf_path: str,
    output_path: str,
    tmp_dir: str,
    min_chars_per_page: int = 50,
    sample_pages: int = 3,
    ocr_timeout: int = 600
) -> Tuple[bool, bool, Optional[str]]:
    """
    Convert a PDF file to Markdown.
    
    Args:
        pdf_path: Path to input PDF file
        output_path: Path to output Markdown file
        tmp_dir: Temporary directory for OCR processing
        min_chars_per_page: Minimum chars per page for scanned detection
        sample_pages: Number of pages to sample for detection
        ocr_timeout: Timeout for OCR in seconds
    
    Returns:
        Tuple of (success, used_ocr, error_message)
    """
    pdf_name = Path(pdf_path).name
    
    try:
        # Check if PDF is scanned
        is_scanned = is_scanned_pdf(pdf_path, min_chars_per_page, sample_pages)
        used_ocr = False
        
        if is_scanned:
            logger.info(f"[OCR] {pdf_name} - Scanned PDF detected, using OCR")
            try:
                text = extract_text_with_ocr(pdf_path, tmp_dir, ocr_timeout)
                used_ocr = True
            except ConversionError as e:
                logger.warning(f"OCR failed for {pdf_name}, trying direct extraction: {e}")
                text = extract_text_pymupdf(pdf_path)
        else:
            logger.info(f"[EXTRACT] {pdf_name} - Text-based PDF, direct extraction")
            text = extract_text_pymupdf(pdf_path)
        
        # Clean up the text
        text = cleanup_text(text)
        
        if not text.strip():
            return False, used_ocr, "No text content extracted"
        
        # Create markdown content
        md_content = create_markdown(pdf_name, text)
        
        # Ensure output directory exists
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Write output
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        logger.info(f"[DONE] {pdf_name} -> {output_file.name}")
        return True, used_ocr, None
    
    except Exception as e:
        error_msg = str(e)
        logger.error(f"[FAILED] {pdf_name}: {error_msg}")
        return False, False, error_msg


def create_markdown(filename: str, text: str) -> str:
    """
    Create markdown formatted content from extracted text.
    
    Args:
        filename: Original PDF filename
        text: Extracted text content
    
    Returns:
        Markdown formatted string
    """
    lines = [
        f"# {Path(filename).stem}",
        "",
        f"> Converted from: `{filename}`",
        "",
        "---",
        "",
        text
    ]
    
    return '\n'.join(lines)
