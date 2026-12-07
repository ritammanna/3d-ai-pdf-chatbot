/**
 * DocQuery Client Logic — Streaming RAG, Real-Time Upload Progress, & Citations
 */

document.addEventListener('DOMContentLoaded', () => {
  const uploadDropzone = document.getElementById('upload-dropzone');
  const fileInput = document.getElementById('pdf-file-input');
  const loadSampleBtn = document.getElementById('load-sample-btn');
  const uploadStatus = document.getElementById('upload-status');
  const uploadStatusText = document.getElementById('upload-status-text');
  const uploadPercent = document.getElementById('upload-percent');
  const uploadProgress = document.getElementById('upload-progress');
  const docInfoCard = document.getElementById('doc-info-card');
  const docName = document.getElementById('doc-name');
  const docIndexMeta = document.getElementById('doc-index-meta');
  const docPages = document.getElementById('doc-pages');
  const docChunks = document.getElementById('doc-chunks');
  const chatMessages = document.getElementById('chat-messages');
  const chatForm = document.getElementById('chat-form');
  const chatInput = document.getElementById('chat-input');
  const sendBtn = document.getElementById('send-btn');
  const resetBtn = document.getElementById('reset-btn');
  const apiKeyStatus = document.getElementById('api-key-status');
  const pdfModal = document.getElementById('pdf-modal');
  const pdfModalTitle = document.getElementById('pdf-modal-title');
  const pdfFrame = document.getElementById('pdf-frame');
  const closePdfModal = document.getElementById('close-pdf-modal');
  const viewPdfBtn = document.getElementById('view-pdf-btn');
  const openPdfNewtab = document.getElementById('open-pdf-newtab');
  const toggle3dBtn = document.getElementById('toggle-3d-btn');
  const toggle3dDot = document.getElementById('toggle-3d-dot');

  // Mobile Drawer & Quick Bar
  const pdfSidebar = document.getElementById('pdf-sidebar');
  const sidebarBackdrop = document.getElementById('sidebar-backdrop');
  const mobileSidebarToggle = document.getElementById('mobile-sidebar-toggle');
  const closeSidebarBtn = document.getElementById('close-sidebar-btn');
  const mobileUploadTrigger = document.getElementById('mobile-upload-trigger');
  const mobileViewPdfBtn = document.getElementById('mobile-view-pdf-btn');
  const mobileDocLabel = document.getElementById('mobile-doc-label');
  const mobileDocDot = document.getElementById('mobile-doc-dot');

  let currentFilename = null;
  let isQuerying = false;

  function openMobileSidebar() {
    if (!pdfSidebar) return;
    pdfSidebar.classList.remove('-translate-x-full');
    if (sidebarBackdrop) sidebarBackdrop.classList.remove('hidden');
  }

  function closeMobileSidebar() {
    if (!pdfSidebar) return;
    pdfSidebar.classList.add('-translate-x-full');
    if (sidebarBackdrop) sidebarBackdrop.classList.add('hidden');
  }

  if (mobileSidebarToggle) mobileSidebarToggle.addEventListener('click', openMobileSidebar);
  if (closeSidebarBtn) closeSidebarBtn.addEventListener('click', closeMobileSidebar);
  if (sidebarBackdrop) sidebarBackdrop.addEventListener('click', closeMobileSidebar);
  if (mobileUploadTrigger) {
    mobileUploadTrigger.addEventListener('click', () => fileInput.click());
  }
  if (mobileViewPdfBtn) {
    mobileViewPdfBtn.addEventListener('click', () => {
      if (currentFilename) openPdfViewer(currentFilename);
    });
  }

  if (toggle3dBtn) {
    toggle3dBtn.addEventListener('click', () => {
      if (!window.hologramScene) return;
      const on = window.hologramScene.toggleEnabled();
      if (toggle3dDot) {
        toggle3dDot.className = `w-1.5 h-1.5 rounded-full ${on ? 'bg-indigo-400' : 'bg-zinc-600'}`;
      }
    });
  }

  // 1. Initial Status Check
  async function fetchStatus() {
    try {
      const res = await fetch('/api/status');
      const data = await res.json();

      if (data.api_key_configured) {
        apiKeyStatus.innerHTML = `
          <span class="w-2 h-2 rounded-full bg-emerald-400 shrink-0"></span>
          <span class="text-[11px] text-zinc-200 font-medium truncate">Connected</span>
        `;
      } else {
        apiKeyStatus.innerHTML = `
          <span class="w-2 h-2 rounded-full bg-amber-400 shrink-0"></span>
          <span class="text-[11px] text-amber-300 font-medium truncate">API Key Missing</span>
        `;
      }

      if (data.loaded_files && data.loaded_files.length > 0) {
        const lastFile = data.loaded_files[data.loaded_files.length - 1];
        showDocInfo(lastFile.filename, lastFile.total_pages, data.total_chunks, lastFile.index_ms);
      }
    } catch (err) {
      console.error('Status check failed:', err);
    }
  }

  fetchStatus();

  // 2. Upload Handling with Real-Time Progress via XHR
  uploadDropzone.addEventListener('click', () => fileInput.click());

  uploadDropzone.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadDropzone.classList.add('border-indigo-500', 'bg-zinc-900');
  });

  uploadDropzone.addEventListener('dragleave', () => {
    uploadDropzone.classList.remove('border-indigo-500', 'bg-zinc-900');
  });

  uploadDropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadDropzone.classList.remove('border-indigo-500', 'bg-zinc-900');
    if (e.dataTransfer.files.length > 0) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
      handleFileUpload(e.target.files[0]);
      fileInput.value = '';
    }
  });

  function setUploadProgress(pct, label) {
    uploadStatus.classList.remove('hidden');
    uploadProgress.style.width = `${pct}%`;
    if (uploadPercent) uploadPercent.innerText = `${pct}%`;
    if (uploadStatusText && label) uploadStatusText.innerText = label;
  }

  function handleFileUpload(file) {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      alert('Please upload a valid .pdf file.');
      return;
    }

    setUploadProgress(5, `Uploading ${file.name}...`);

    const formData = new FormData();
    formData.append('file', file);
    formData.append('replace', 'true');

    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/upload', true);

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        const pct = Math.min(85, Math.max(10, Math.round((e.loaded / e.total) * 85)));
        setUploadProgress(pct, pct >= 85 ? `Indexing ${file.name}...` : `Uploading ${file.name}...`);
      }
    };

    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText || '{}');
        if (xhr.status < 200 || xhr.status >= 300) {
          throw new Error(data.detail || 'Upload failed');
        }

        setUploadProgress(100, 'Indexed');
        setTimeout(() => {
          uploadStatus.classList.add('hidden');
          uploadProgress.style.width = '0%';
        }, 450);

        showDocInfo(data.filename, data.total_pages, data.total_chunks, data.index_ms);
        closeMobileSidebar();

        const timing = data.index_ms ? ` in ${data.index_ms}ms` : '';
        appendSystemMessage(
          `Indexed <strong>${escapeHtml(data.filename)}</strong> (${data.total_pages} pages, ${data.total_chunks} chunks${timing}).`
        );
      } catch (err) {
        uploadStatus.classList.add('hidden');
        alert(`Error indexing PDF: ${err.message}`);
      }
    };

    xhr.onerror = () => {
      uploadStatus.classList.add('hidden');
      alert('Network error while uploading PDF. Please try again.');
    };

    xhr.send(formData);
  }

  // 2b. One-Click Sample PDF Loader
  if (loadSampleBtn) {
    loadSampleBtn.addEventListener('click', async () => {
      loadSampleBtn.disabled = true;
      setUploadProgress(50, 'Loading sample PDF...');
      try {
        const res = await fetch('/api/load-sample', { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Failed to load sample PDF');

        setUploadProgress(100, 'Ready');
        setTimeout(() => {
          uploadStatus.classList.add('hidden');
          uploadProgress.style.width = '0%';
        }, 350);

        showDocInfo(data.filename, data.total_pages, data.total_chunks, data.index_ms);
        closeMobileSidebar();
        appendSystemMessage(
          `Loaded sample document <strong>${escapeHtml(data.filename)}</strong> (${data.total_pages} pages, ${data.total_chunks} chunks in ${data.index_ms}ms).`
        );
      } catch (err) {
        uploadStatus.classList.add('hidden');
        alert(`Could not load sample PDF: ${err.message}`);
      } finally {
        loadSampleBtn.disabled = false;
      }
    });
  }

  function showDocInfo(name, pages, chunks, indexMs) {
    currentFilename = name;
    docName.innerText = name;
    docPages.innerText = `${pages}`;
    docChunks.innerText = `${chunks}`;
    if (docIndexMeta) {
      docIndexMeta.innerText = indexMs ? `Indexed in ${indexMs}ms` : 'Active knowledge base';
    }
    docInfoCard.classList.remove('hidden');

    if (mobileDocLabel) {
      mobileDocLabel.innerText = `${name} (${pages}p)`;
      mobileDocLabel.classList.remove('text-zinc-400');
      mobileDocLabel.classList.add('text-zinc-100', 'font-medium');
    }
    if (mobileDocDot) {
      mobileDocDot.classList.remove('bg-zinc-600');
      mobileDocDot.classList.add('bg-emerald-400');
    }
    if (mobileViewPdfBtn) {
      mobileViewPdfBtn.classList.remove('hidden');
    }
  }

  // 3. Reset Button
  resetBtn.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/reset', { method: 'POST' });
      if (res.ok) {
        docInfoCard.classList.add('hidden');
        currentFilename = null;
        if (mobileDocLabel) {
          mobileDocLabel.innerText = 'No PDF indexed';
          mobileDocLabel.classList.remove('text-zinc-100', 'font-medium');
          mobileDocLabel.classList.add('text-zinc-400');
        }
        if (mobileDocDot) {
          mobileDocDot.classList.remove('bg-emerald-400');
          mobileDocDot.classList.add('bg-zinc-600');
        }
        if (mobileViewPdfBtn) {
          mobileViewPdfBtn.classList.add('hidden');
        }
        closeMobileSidebar();
        appendSystemMessage('Knowledge base cleared. Upload a new PDF to continue.');
      }
    } catch (err) {
      console.error(err);
    }
  });

  // 4. PDF Modal Viewer
  if (viewPdfBtn) {
    viewPdfBtn.addEventListener('click', () => {
      if (!currentFilename) return;
      closeMobileSidebar();
      openPdfViewer(currentFilename);
    });
  }

  closePdfModal.addEventListener('click', () => {
    pdfModal.classList.add('hidden');
    pdfFrame.src = '';
    if (openPdfNewtab) openPdfNewtab.href = '#';
  });

  function openPdfViewer(filename, pageNumber = 1) {
    const pdfUrl = `/api/pdf/${encodeURIComponent(filename)}#page=${pageNumber}`;
    pdfFrame.src = pdfUrl;
    if (openPdfNewtab) openPdfNewtab.href = pdfUrl;
    if (pdfModalTitle) pdfModalTitle.innerText = `${filename} — Page ${pageNumber}`;
    pdfModal.classList.remove('hidden');
  }

  window.viewPdfAtPage = (pageNum) => {
    if (currentFilename) {
      openPdfViewer(currentFilename, pageNum);
    }
  };

  // 5. Streaming Chat Submission
  chatForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = chatInput.value.trim();
    if (!query || isQuerying) return;

    isQuerying = true;
    chatInput.value = '';
    sendBtn.disabled = true;

    const welcomeState = document.getElementById('welcome-state');
    if (welcomeState) welcomeState.remove();

    appendUserMessage(query);
    if (window.hologramScene) window.hologramScene.setQueryingState(true);

    const streamCard = createStreamingAICard();
    let fullAnswer = '';
    let receivedSources = [];
    let retrievalMs = 0;

    try {
      const res = await fetch('/api/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: query }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || 'Failed to stream response');
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.trim()) continue;
          const evt = JSON.parse(line);

          if (evt.type === 'sources') {
            receivedSources = evt.sources || [];
            retrievalMs = evt.retrieval_ms || 0;
            streamCard.setMeta(`BM25 ${retrievalMs}ms · Generating...`);
            streamCard.renderSources(receivedSources, retrievalMs);
          } else if (evt.type === 'token') {
            fullAnswer += evt.text || '';
            streamCard.updateMarkdown(fullAnswer, true);
            scrollToBottom();
          } else if (evt.type === 'done') {
            const totalSec = ((evt.total_ms || 0) / 1000).toFixed(2);
            streamCard.updateMarkdown(fullAnswer, false);
            streamCard.setMeta(
              evt.total_ms ? `${totalSec}s · BM25 ${retrievalMs}ms` : 'Done'
            );
            streamCard.enableCopy(fullAnswer);
          } else if (evt.type === 'error') {
            throw new Error(evt.detail || 'Streaming error');
          }
        }
      }

      if (!fullAnswer && !receivedSources.length) {
        streamCard.updateMarkdown('No response generated. Please try again.', false);
      } else {
        streamCard.updateMarkdown(fullAnswer, false);
      }
    } catch (err) {
      streamCard.remove();
      appendErrorMessage(err.message);
    } finally {
      isQuerying = false;
      sendBtn.disabled = false;
      if (window.hologramScene) window.hologramScene.setQueryingState(false);
      if (window.innerWidth >= 768) chatInput.focus();
    }
  });

  function appendUserMessage(text) {
    const el = document.createElement('div');
    el.className = 'flex justify-end mb-3 sm:mb-4';
    el.innerHTML = `
      <div class="max-w-[90%] sm:max-w-[78%] rounded-xl rounded-tr-sm bg-indigo-600 px-3.5 sm:px-4 py-2.5 sm:py-3 text-white shadow-sm text-sm leading-relaxed break-words">
        ${escapeHtml(text)}
      </div>
    `;
    chatMessages.appendChild(el);
    scrollToBottom();
  }

  function createStreamingAICard() {
    const el = document.createElement('div');
    el.className = 'flex justify-start mb-4 w-full';
    el.innerHTML = `
      <div class="max-w-[98%] sm:max-w-[90%] w-full sm:w-auto min-w-[260px] surface-card rounded-xl rounded-tl-sm p-3.5 sm:p-5 shadow-md overflow-hidden">
        <div class="flex items-center justify-between gap-3 mb-2.5 pb-2 border-b border-zinc-800">
          <div class="flex items-center gap-2 min-w-0">
            <div class="w-5 h-5 rounded-md bg-zinc-800 border border-zinc-700 flex items-center justify-center text-indigo-400 text-[10px] font-mono font-semibold shrink-0">
              AI
            </div>
            <span class="text-xs font-semibold text-zinc-200 truncate">Assistant</span>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span class="ai-meta text-[10px] font-mono text-zinc-500">Retrieving...</span>
            <button type="button" class="copy-btn hidden text-[10px] font-mono text-zinc-400 hover:text-zinc-100 bg-zinc-900 border border-zinc-800 px-2 py-0.5 rounded transition">
              Copy
            </button>
          </div>
        </div>
        <div class="ai-body prose-custom text-sm stream-cursor">
          <span class="text-zinc-500 text-xs">Searching document chunks...</span>
        </div>
        <div class="ai-sources"></div>
      </div>
    `;

    chatMessages.appendChild(el);
    scrollToBottom();

    const bodyEl = el.querySelector('.ai-body');
    const metaEl = el.querySelector('.ai-meta');
    const sourcesEl = el.querySelector('.ai-sources');
    const copyBtn = el.querySelector('.copy-btn');

    return {
      setMeta(txt) {
        if (metaEl) metaEl.innerText = txt;
      },
      updateMarkdown(markdownText, streaming) {
        if (!bodyEl) return;
        bodyEl.classList.toggle('stream-cursor', Boolean(streaming));
        bodyEl.innerHTML = window.marked
          ? window.marked.parse(markdownText || '')
          : escapeHtml(markdownText || '');
      },
      renderSources(sources, retrievalMs) {
        if (!sourcesEl || !sources.length) return;
        const uniquePages = [...new Set(sources.map((s) => s.page))].sort((a, b) => a - b);

        const badgesHtml = uniquePages.length
          ? `<div class="mt-3 pt-3 border-t border-zinc-800 flex flex-wrap items-center gap-1.5">
              <span class="text-[11px] font-mono text-zinc-500 mr-1">Sources:</span>
              ${uniquePages
                .map(
                  (p) =>
                    `<button type="button" class="source-badge" onclick="window.viewPdfAtPage(${p})">p. ${p}</button>`
                )
                .join('')}
            </div>`
          : '';

        const inspectorHtml = `
          <details class="mt-2.5 group">
            <summary class="cursor-pointer text-[11px] font-mono text-zinc-400 hover:text-zinc-200 transition-colors flex items-center gap-1.5 select-none">
              <svg class="w-3 h-3 transition-transform group-open:rotate-90" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"></path>
              </svg>
              <span>Inspect ${sources.length} retrieved chunks (${retrievalMs}ms)</span>
            </summary>
            <div class="mt-2 space-y-2">
              ${sources
                .map(
                  (s, idx) => `
                  <div class="bg-zinc-950/70 border border-zinc-800 rounded-lg p-2.5 text-xs text-zinc-300">
                    <div class="flex items-center justify-between gap-2 mb-1 text-zinc-400">
                      <span class="font-mono text-[11px] text-indigo-300 truncate">#${idx + 1} · Page ${s.page} (${escapeHtml(s.file)})</span>
                      <span class="font-mono text-[10px] text-emerald-400 bg-emerald-950/50 border border-emerald-500/20 px-1.5 py-0.5 rounded shrink-0">${s.score}%</span>
                    </div>
                    <p class="font-mono text-[11px] text-zinc-400 line-clamp-3">"${escapeHtml(s.snippet)}"</p>
                  </div>
                `
                )
                .join('')}
            </div>
          </details>
        `;

        sourcesEl.innerHTML = badgesHtml + inspectorHtml;
      },
      enableCopy(text) {
        if (!copyBtn || !text) return;
        copyBtn.classList.remove('hidden');
        copyBtn.onclick = async () => {
          try {
            await navigator.clipboard.writeText(text);
            copyBtn.innerText = 'Copied';
            setTimeout(() => {
              copyBtn.innerText = 'Copy';
            }, 1500);
          } catch (_) {
            /* clipboard unavailable */
          }
        };
      },
      remove() {
        el.remove();
      },
    };
  }

  function appendErrorMessage(errText) {
    const el = document.createElement('div');
    el.className = 'flex justify-start mb-4';
    el.innerHTML = `
      <div class="max-w-[90%] bg-rose-950/60 border border-rose-500/30 rounded-xl px-4 py-3 text-xs text-rose-200">
        <strong>Error:</strong> ${escapeHtml(errText)}
      </div>
    `;
    chatMessages.appendChild(el);
    scrollToBottom();
  }

  function appendSystemMessage(htmlText) {
    const welcomeState = document.getElementById('welcome-state');
    if (welcomeState) welcomeState.classList.add('opacity-95');

    const el = document.createElement('div');
    el.className = 'flex justify-center my-2.5';
    el.innerHTML = `
      <div class="bg-zinc-900 border border-zinc-800 rounded-lg px-3.5 py-1.5 text-xs text-zinc-300 text-center">
        ${htmlText}
      </div>
    `;
    chatMessages.appendChild(el);
    scrollToBottom();
  }

  function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  function escapeHtml(str) {
    return (str || '').replace(/[&<>"']/g, (m) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;',
    })[m]);
  }

  window.sendQuickPrompt = (promptText) => {
    if (isQuerying) return;
    chatInput.value = promptText;
    chatForm.dispatchEvent(new Event('submit'));
  };
});
