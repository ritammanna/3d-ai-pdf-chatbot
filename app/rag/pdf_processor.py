import os
import re
import time
from dataclasses import dataclass
from typing import List
from pypdf import PdfReader

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
    except ImportError:
        class RecursiveCharacterTextSplitter:
            def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200, separators: List[str] = None):
                self.chunk_size = chunk_size
                self.chunk_overlap = chunk_overlap
                self.separators = separators or ["\n\n", "\n", ". ", " ", ""]

            def split_text(self, text: str) -> List[str]:
                if not text:
                    return []
                chunks = []
                start = 0
                text_len = len(text)
                while start < text_len:
                    end = min(start + self.chunk_size, text_len)
                    if end < text_len:
                        split_pos = -1
                        for sep in self.separators:
                            if not sep:
                                continue
                            pos = text.rfind(sep, start, end)
                            if pos > start:
                                split_pos = pos + len(sep)
                                break
                        if split_pos != -1:
                            end = split_pos
                    chunk = text[start:end].strip()
                    if chunk:
                        chunks.append(chunk)
                    if end >= text_len:
                        break
                    start = max(end - self.chunk_overlap, start + 1)
                return chunks

@dataclass
class DocumentChunk:
    chunk_id: str
    text: str
    page_number: int
    source_filename: str
    chunk_index: int

class PDFProcessor:
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""]
        )

    def extract_chunks(self, file_path: str, filename: str) -> List[DocumentChunk]:
        t0 = time.time()
        print(f"\n[1/2] Reading PDF structure: {filename}")
        reader = PdfReader(file_path)
        chunks: List[DocumentChunk] = []
        global_chunk_idx = 0

        total_pages = len(reader.pages)
        for page_idx in range(total_pages):
            page_num = page_idx + 1
            page = reader.pages[page_idx]
            page_text = page.extract_text() or ""
            page_text = page_text.strip()
            
            if not page_text:
                continue

            page_chunks = self.splitter.split_text(page_text)
            for sub_idx, chunk_text in enumerate(page_chunks):
                chunk_id = f"{filename}_p{page_num}_c{sub_idx}"
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        text=chunk_text,
                        page_number=page_num,
                        source_filename=filename,
                        chunk_index=global_chunk_idx
                    )
                )
                global_chunk_idx += 1

        if chunks:
            print(f"Extracted {len(chunks)} chunks instantly via native PDF parser ({round(time.time() - t0, 2)}s).")
            return chunks

        # Fallback for Scanned / Image-based PDFs (e.g. Canva CV)
        print("[2/2] No selectable text found. Invoking Gemini Vision OCR...")
        chunks = self._extract_with_gemini_vision(file_path, filename)
        return chunks

    def _extract_with_gemini_vision(self, file_path: str, filename: str) -> List[DocumentChunk]:
        import base64
        import requests
        from app.config import Config, get_model_candidates

        api_key = Config.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not configured in environment.")

        with open(file_path, "rb") as f:
            pdf_b64 = base64.b64encode(f.read()).decode("ascii")

        prompt = """Extract all readable text cleanly from this PDF.
Format pages as:
=== PAGE 1 ===
<full text of page 1>"""

        body = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inline_data": {"mime_type": "application/pdf", "data": pdf_b64}},
                        {"text": prompt},
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.1},
        }

        full_text = ""
        last_err = "Vision OCR failed"
        for model_name in get_model_candidates():
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            try:
                resp = requests.post(url, json=body, timeout=(8, 45))
                if resp.status_code == 200:
                    data = resp.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    full_text = "".join(p.get("text", "") for p in parts).strip()
                    if full_text:
                        break
                last_err = f"{model_name} HTTP {resp.status_code}"
            except requests.RequestException as exc:
                last_err = f"{model_name} error: {exc}"

        if not full_text:
            raise ValueError(f"Vision OCR could not read PDF ({last_err}).")
        print(f"Vision OCR extracted {len(full_text)} characters.")

        page_pattern = re.compile(r'===\s*PAGE\s*(\d+)\s*===', re.IGNORECASE)
        splits = page_pattern.split(full_text)

        chunks: List[DocumentChunk] = []
        global_chunk_idx = 0

        if len(splits) > 1:
            for i in range(1, len(splits), 2):
                p_num = int(splits[i])
                p_text = splits[i+1].strip()
                if not p_text:
                    continue
                p_chunks = self.splitter.split_text(p_text)
                for sub_idx, c_text in enumerate(p_chunks):
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"{filename}_ocr_p{p_num}_c{sub_idx}",
                            text=c_text,
                            page_number=p_num,
                            source_filename=filename,
                            chunk_index=global_chunk_idx
                        )
                    )
                    global_chunk_idx += 1
        else:
            if full_text.strip():
                p_chunks = self.splitter.split_text(full_text.strip())
                for sub_idx, c_text in enumerate(p_chunks):
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"{filename}_ocr_p1_c{sub_idx}",
                            text=c_text,
                            page_number=1,
                            source_filename=filename,
                            chunk_index=global_chunk_idx
                        )
                    )
                    global_chunk_idx += 1

        return chunks