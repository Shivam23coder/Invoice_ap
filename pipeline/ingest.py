from pypdf import PdfReader


def ingest(path, cfg) -> dict:
    """Pull the text layer out of the PDF. Scanned/image-only PDFs have none -> flagged downstream.
    (OCR plug-in point: if has_text_layer is False, run OCR here and set text/ocr=True.)"""
    reader = PdfReader(str(path))
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    chars = len(text.strip())
    return {"text": text, "pages": len(reader.pages), "chars": chars,
            "has_text_layer": chars >= cfg["min_text_chars"], "ocr": False}
