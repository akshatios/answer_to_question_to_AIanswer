import fitz  # pymupdf


def pdf_to_images(pdf_path: str, dpi: int = 200) -> list[bytes]:
    """
    Convert every page of a PDF to a PNG byte string.
    dpi=200 gives good quality for handwriting OCR without being too heavy.
    """
    doc = fitz.open(pdf_path)
    images = []

    zoom = dpi / 72          # 72 is the default PDF DPI
    mat = fitz.Matrix(zoom, zoom)

    for page_num in range(len(doc)):
        page = doc[page_num]
        pix = page.get_pixmap(matrix=mat, alpha=False)
        images.append(pix.tobytes("png"))

    doc.close()
    return images
