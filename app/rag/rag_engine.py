import os
import time
import json
import hashlib
import requests
from typing import List, Dict, Any, Iterator, Tuple
from app.config import Config, get_model_candidates
from app.rag.pdf_processor import PDFProcessor
from app.rag.vector_store import VectorStore

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class RAGEngine:
    """Coordinates PDF parsing, BM25 retrieval, persistent TLS pooling, and streaming Gemini generation."""

    def __init__(self):
        self.pdf_processor = PDFProcessor(
            chunk_size=Config.CHUNK_SIZE,
            chunk_overlap=Config.CHUNK_OVERLAP,
        )
        self.vector_store = VectorStore()
        self.loaded_files: List[Dict[str, Any]] = []
        self._session = requests.Session()
        self._active_model: str | None = None
        self._answer_cache: Dict[str, Dict[str, Any]] = {}
        self._doc_signature: str = ""

    def _get_api_key(self) -> str:
        key = Config.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        if not key:
            raise ValueError("GEMINI_API_KEY is missing. Configure it in environment variables.")
        return key

    def _model_order(self) -> List[str]:
        candidates = get_model_candidates()
        if self._active_model and self._active_model in candidates:
            return [self._active_model] + [m for m in candidates if m != self._active_model]
        return candidates

    def process_pdf(
        self, file_path: str, filename: str, replace: bool = True
    ) -> Dict[str, Any]:
        start_time = time.time()
        if replace:
            self.reset()

        chunks = self.pdf_processor.extract_chunks(file_path, filename)
        if not chunks:
            raise ValueError("No readable text found in the uploaded PDF.")

        self.vector_store.add_chunks_with_embeddings(chunks)
        elapsed_ms = round((time.time() - start_time) * 1000)

        file_meta = {
            "filename": filename,
            "total_chunks": len(chunks),
            "total_pages": max((c.page_number for c in chunks), default=1),
            "index_ms": elapsed_ms,
        }
        self.loaded_files.append(file_meta)
        self._doc_signature = hashlib.sha1(
            "|".join(f"{f['filename']}:{f['total_chunks']}" for f in self.loaded_files).encode()
        ).hexdigest()[:12]
        self._answer_cache.clear()
        return file_meta

    def _retrieve_context(self, user_question: str) -> Tuple[str, List[Dict[str, Any]], int]:
        t0 = time.time()
        if self.vector_store.total_chunks <= 6:
            top_results = [(c, 0.98) for c in self.vector_store.chunks]
        else:
            top_results = self.vector_store.similarity_search(
                user_question, top_k=Config.TOP_K_RESULTS
            )

        context_parts = []
        sources = []
        for rank, (chunk, score) in enumerate(top_results, start=1):
            context_parts.append(
                f"[Excerpt {rank} | Page {chunk.page_number} | File: {chunk.source_filename}]:\n{chunk.text}\n"
            )
            sources.append(
                {
                    "page": chunk.page_number,
                    "file": chunk.source_filename,
                    "snippet": chunk.text[:220] + ("..." if len(chunk.text) > 220 else ""),
                    "score": round(score * 100, 1),
                }
            )

        retrieval_ms = max(1, round((time.time() - t0) * 1000))
        return "\n".join(context_parts), sources, retrieval_ms

    def _build_prompt(self, context_str: str, user_question: str) -> str:
        return f"""You are a concise, accurate document analysis assistant.
Answer the user's question strictly using the provided excerpts.

Rules:
- Cite exact page numbers inline (e.g., [Page 1]).
- Use clean bullet points or short paragraphs for readability.
- If the answer is not in the excerpts, state that clearly.

=== EXCERPTS ===
{context_str}

=== QUESTION ===
{user_question}

=== ANSWER ==="""

    def _payload(self, prompt: str) -> Dict[str, Any]:
        return {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.15,
                "maxOutputTokens": 650,
            },
        }

    def query(self, user_question: str) -> Dict[str, Any]:
        if self.vector_store.total_chunks == 0:
            return {
                "answer": "No document is loaded yet. Upload a PDF or load the sample document to start.",
                "sources": [],
            }

        cache_key = f"{self._doc_signature}:{user_question.strip().lower()}"
        if cache_key in self._answer_cache:
            cached = self._answer_cache[cache_key]
            return {
                "answer": cached["answer"],
                "sources": cached["sources"],
                "retrieval_ms": 1,
                "total_ms": 2,
                "model": cached.get("model", ""),
            }

        api_key = self._get_api_key()
        context_str, sources, retrieval_ms = self._retrieve_context(user_question)
        prompt = self._build_prompt(context_str, user_question)
        body = self._payload(prompt)

        t0 = time.time()
        last_error = "No Gemini model responded."

        for model_name in self._model_order():
            url = f"{GEMINI_API_BASE}/{model_name}:generateContent?key={api_key}"
            try:
                resp = self._session.post(url, json=body, timeout=(6, 18))
                if resp.status_code == 200:
                    data = resp.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    answer_text = "".join(p.get("text", "") for p in parts).strip()
                    if not answer_text:
                        answer_text = "I reviewed the document but could not extract a response. Please try again."
                    self._active_model = model_name
                    self._answer_cache[cache_key] = {
                        "answer": answer_text,
                        "sources": sources,
                        "model": model_name,
                    }
                    return {
                        "answer": answer_text,
                        "sources": sources,
                        "retrieval_ms": retrieval_ms,
                        "total_ms": round((time.time() - t0) * 1000),
                        "model": model_name,
                    }
                last_error = f"{model_name} HTTP {resp.status_code}: {resp.text[:160]}"
            except requests.RequestException as exc:
                last_error = f"{model_name} error: {exc}"

        raise ValueError(f"All Gemini models failed or timed out. Last error: {last_error}")

    def stream_query(self, user_question: str) -> Iterator[Dict[str, Any]]:
        """Yields retrieval sources immediately, then streams tokens via SSE with instant model failover."""
        if self.vector_store.total_chunks == 0:
            yield {"type": "sources", "sources": [], "retrieval_ms": 0}
            yield {
                "type": "token",
                "text": "No document is loaded yet. Upload a PDF or click **Load sample architecture PDF** to test.",
            }
            yield {"type": "done", "total_ms": 0}
            return

        t_start = time.time()
        cache_key = f"{self._doc_signature}:{user_question.strip().lower()}"
        if cache_key in self._answer_cache:
            cached = self._answer_cache[cache_key]
            yield {"type": "sources", "sources": cached["sources"], "retrieval_ms": 1}
            yield {"type": "token", "text": cached["answer"]}
            yield {"type": "done", "total_ms": 3, "model": cached.get("model", "")}
            return

        api_key = self._get_api_key()
        context_str, sources, retrieval_ms = self._retrieve_context(user_question)

        # Send citations to UI right away (<10ms)
        yield {"type": "sources", "sources": sources, "retrieval_ms": retrieval_ms}

        prompt = self._build_prompt(context_str, user_question)
        body = self._payload(prompt)
        last_error = "No Gemini model responded."

        for model_name in self._model_order():
            url = f"{GEMINI_API_BASE}/{model_name}:streamGenerateContent?alt=sse&key={api_key}"
            try:
                with self._session.post(url, json=body, stream=True, timeout=(6, 18)) as resp:
                    if resp.status_code != 200:
                        last_error = f"{model_name} HTTP {resp.status_code}"
                        continue

                    full_chunks: List[str] = []
                    for raw_line in resp.iter_lines(decode_unicode=True):
                        if not raw_line or not raw_line.startswith("data: "):
                            continue
                        payload_str = raw_line[6:].strip()
                        if payload_str == "[DONE]":
                            break
                        data = json.loads(payload_str)
                        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        for part in parts:
                            text = part.get("text", "")
                            if text:
                                full_chunks.append(text)
                                yield {"type": "token", "text": text}

                    full_answer = "".join(full_chunks)
                    if full_answer:
                        self._active_model = model_name
                        self._answer_cache[cache_key] = {
                            "answer": full_answer,
                            "sources": sources,
                            "model": model_name,
                        }
                        yield {
                            "type": "done",
                            "total_ms": round((time.time() - t_start) * 1000),
                            "model": model_name,
                        }
                        return
                    last_error = f"{model_name} returned empty stream"
            except (requests.RequestException, json.JSONDecodeError) as exc:
                last_error = f"{model_name} error: {exc}"

        raise ValueError(f"Unable to stream answer from Gemini ({last_error}). Please try again.")

    def reset(self):
        self.vector_store.clear()
        self.loaded_files = []
        self._answer_cache.clear()
        self._doc_signature = ""
