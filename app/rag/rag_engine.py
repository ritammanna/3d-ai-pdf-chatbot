import os
import time
from typing import List, Dict, Any, Iterator, Tuple
import google.generativeai as genai
from app.config import Config, resolve_model_name
from app.rag.pdf_processor import PDFProcessor, DocumentChunk
from app.rag.vector_store import VectorStore


class RAGEngine:
    """Coordinates PDF parsing, BM25 retrieval, and streaming Gemini generation."""

    def __init__(self):
        self.pdf_processor = PDFProcessor(
            chunk_size=Config.CHUNK_SIZE,
            chunk_overlap=Config.CHUNK_OVERLAP,
        )
        self.vector_store = VectorStore()
        self.loaded_files: List[Dict[str, Any]] = []
        self._model = None
        self._configured_key = None
        self._init_models()

    def _get_api_key(self) -> str:
        return Config.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")

    def _init_models(self):
        api_key = self._get_api_key()
        if api_key and (api_key != self._configured_key or self._model is None):
            genai.configure(api_key=api_key, transport="rest")
            self._model = genai.GenerativeModel(resolve_model_name())
            self._configured_key = api_key

    def _ensure_model(self):
        api_key = self._get_api_key()
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Configure it in .env.")
        self._init_models()
        return self._model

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

    def query(self, user_question: str) -> Dict[str, Any]:
        if self.vector_store.total_chunks == 0:
            return {
                "answer": "No document is loaded yet. Upload a PDF or load the sample document to start.",
                "sources": [],
            }

        model = self._ensure_model()
        context_str, sources, retrieval_ms = self._retrieve_context(user_question)
        prompt = self._build_prompt(context_str, user_question)

        generation_config = genai.types.GenerationConfig(
            temperature=0.15,
            max_output_tokens=650,
        )

        t0 = time.time()
        response = model.generate_content(
            prompt,
            generation_config=generation_config,
            request_options={"timeout": 20},
        )

        if not response:
            raise ValueError("Could not generate answer from Gemini.")

        try:
            answer_text = response.text
        except Exception:
            if response and hasattr(response, "candidates") and response.candidates:
                answer_text = response.candidates[0].content.parts[0].text
            else:
                answer_text = "Could not extract response text. Please try again."

        return {
            "answer": answer_text,
            "sources": sources,
            "retrieval_ms": retrieval_ms,
            "total_ms": round((time.time() - t0) * 1000),
        }

    def stream_query(self, user_question: str) -> Iterator[Dict[str, Any]]:
        """Yields retrieval sources immediately, then streams tokens as Gemini generates them."""
        if self.vector_store.total_chunks == 0:
            yield {
                "type": "sources",
                "sources": [],
                "retrieval_ms": 0,
            }
            yield {
                "type": "token",
                "text": "No document is loaded yet. Upload a PDF or click **Load Sample PDF** to test.",
            }
            yield {"type": "done", "total_ms": 0}
            return

        t_start = time.time()
        model = self._ensure_model()
        context_str, sources, retrieval_ms = self._retrieve_context(user_question)

        # Send citations immediately before waiting on LLM generation
        yield {
            "type": "sources",
            "sources": sources,
            "retrieval_ms": retrieval_ms,
        }

        prompt = self._build_prompt(context_str, user_question)
        generation_config = genai.types.GenerationConfig(
            temperature=0.15,
            max_output_tokens=650,
        )

        response = model.generate_content(
            prompt,
            generation_config=generation_config,
            stream=True,
            request_options={"timeout": 25},
        )

        for chunk in response:
            text = ""
            try:
                text = chunk.text or ""
            except Exception:
                if getattr(chunk, "candidates", None):
                    parts = getattr(chunk.candidates[0].content, "parts", [])
                    text = "".join(getattr(p, "text", "") for p in parts)
            if text:
                yield {"type": "token", "text": text}

        yield {
            "type": "done",
            "total_ms": round((time.time() - t_start) * 1000),
        }

    def reset(self):
        self.vector_store.clear()
        self.loaded_files = []