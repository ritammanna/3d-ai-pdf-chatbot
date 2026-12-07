import os
import json
import shutil
import asyncio
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from app.config import Config
from app.rag.rag_engine import RAGEngine

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB

app = FastAPI(title="DocQuery RAG Workspace", version="2.0.0")

app.mount("/static", StaticFiles(directory=str(Config.STATIC_DIR)), name="static")

rag_engine = RAGEngine()


class QueryRequest(BaseModel):
    question: str


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = Config.STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/resume", response_class=HTMLResponse)
async def serve_resume():
    resume_file = Config.BASE_DIR / "Ritam_Manna_Resume_2026.html"
    if not resume_file.exists():
        raise HTTPException(status_code=404, detail="Resume HTML not found")
    return HTMLResponse(content=resume_file.read_text(encoding="utf-8"))


@app.get("/api/status")
async def get_status():
    api_key_set = bool(Config.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY"))
    return {
        "status": "ready" if api_key_set else "needs_api_key",
        "api_key_configured": api_key_set,
        "loaded_files": rag_engine.loaded_files,
        "total_chunks": rag_engine.vector_store.total_chunks,
        "model": Config.GEMINI_MODEL,
    }


@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...), replace: bool = Form(True)):
    safe_name = Path(file.filename or "document.pdf").name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="PDF file exceeds 25 MB limit.")

    file_path = Config.UPLOAD_DIR / safe_name
    try:
        file_path.write_bytes(file_bytes)
        meta = await asyncio.to_thread(
            rag_engine.process_pdf, str(file_path), safe_name, replace
        )
        return {
            "success": True,
            "filename": safe_name,
            "total_chunks": meta["total_chunks"],
            "total_pages": meta["total_pages"],
            "index_ms": meta.get("index_ms", 0),
            "message": f"Indexed {meta['total_chunks']} chunks from {safe_name} ({meta['total_pages']} pages) in {meta.get('index_ms', 0)}ms.",
        }
    except Exception as e:
        print(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/load-sample")
async def load_sample_pdf():
    sample_src = Config.STATIC_DIR / "sample_rag_guide.pdf"
    if not sample_src.exists():
        raise HTTPException(status_code=404, detail="Sample PDF not found.")

    sample_name = "RAG_Architecture_Guide.pdf"
    dest_path = Config.UPLOAD_DIR / sample_name
    shutil.copyfile(sample_src, dest_path)

    meta = await asyncio.to_thread(
        rag_engine.process_pdf, str(dest_path), sample_name, True
    )
    return {
        "success": True,
        "filename": sample_name,
        "total_chunks": meta["total_chunks"],
        "total_pages": meta["total_pages"],
        "index_ms": meta.get("index_ms", 0),
    }


@app.post("/api/chat")
async def chat(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        response = await asyncio.to_thread(rag_engine.query, req.question)
        return response
    except Exception as e:
        print(f"[API /chat ERROR]: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat/stream")
async def chat_stream(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    def event_generator():
        try:
            for item in rag_engine.stream_query(req.question):
                yield json.dumps(item) + "\n"
        except Exception as e:
            print(f"[API /chat/stream ERROR]: {e}")
            yield json.dumps({"type": "error", "detail": str(e)}) + "\n"

    return StreamingResponse(
        event_generator(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/reset")
async def reset_knowledge():
    rag_engine.reset()
    return {"success": True, "message": "Knowledge base reset successfully."}


@app.get("/api/pdf/{filename}")
async def get_pdf(filename: str):
    safe_name = Path(filename).name
    file_path = Config.UPLOAD_DIR / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="PDF not found.")
    return FileResponse(file_path, media_type="application/pdf")
