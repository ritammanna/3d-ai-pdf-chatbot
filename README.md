# 🧠 3D AI PDF Chatbot (RAG)

An interactive Retrieval-Augmented Generation (RAG) PDF assistant built with **FastAPI**, **LangChain**, and **Three.js**, featuring real-time SSE streaming and exact page-level citations.

🔗 **Live Demo:** [threed-ai-pdf-chatbot.onrender.com](https://threed-ai-pdf-chatbot.onrender.com/)  
> **Note:** Hosted on Render's free tier — the first request may take ~30–50 seconds to wake up the server.

---

## ✨ Key Features
- **PDF Ingestion & RAG Pipeline:** Parses uploaded PDFs, chunks text, and retrieves contextually relevant passages.
- **Exact Page Citations:** Answers reference the specific PDF page numbers used to generate the response.
- **Direct SSE Streaming:** Streams responses in real time to avoid request timeouts and improve perceived latency.
- **Interactive 3D UI:** Three.js neural core visualization paired with a futuristic chat interface.

## 📸 Preview
<!-- Add 1-2 screenshots of your app UI here (drag & drop image into GitHub README editor) -->

## 🛠️ Tech Stack
- **Backend:** Python, FastAPI, LangChain, Server-Sent Events (SSE)
- **LLM:** Gemini API *(replace with exact model you use)*
- **Frontend:** HTML, CSS, JavaScript, Three.js
