import cv2
import numpy as np
import fitz  # pymupdf


def _apply_clahe(img_bytes: bytes) -> bytes:
    """Apply CLAHE to enhance contrast for low-quality scanned pages."""
    arr = np.frombuffer(img_bytes, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    enhanced = cv2.merge((l, a, b))
    enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)
    _, buf = cv2.imencode(".png", enhanced)
    return buf.tobytes()


def pdf_to_images(pdf_path: str) -> list[bytes]:
    """
    Convert every page of a PDF to a PNG byte string.
    Matrix(3, 3) = ~216 DPI — higher resolution improves GPT Vision OCR accuracy.
    CLAHE enhances contrast on low-quality scanned pages.
    """
    doc = fitz.open(pdf_path)
    images = []

    mat = fitz.Matrix(3, 3)

    for page_num in range(len(doc)):
        page = doc[page_num]
        pix  = page.get_pixmap(matrix=mat, alpha=False)
        img_bytes = _apply_clahe(pix.tobytes("png"))
        images.append(img_bytes)

    doc.close()
    return images
