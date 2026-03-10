/* ============================================================
   AstraMind — api.js
   HTTP request helper and SSE streaming for wizard steps.
   ============================================================ */

/**
 * General JSON API request helper.
 * Throws on non-ok responses with the detail message.
 * @param {string} path
 * @param {RequestInit & { timeoutMs?: number }} options
 */
async function apiRequest(path, options = {}) {
  const { timeoutMs = 30000, ...fetchOptions } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      ...fetchOptions,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
    return data;
  } catch (err) {
    if (err.name === 'AbortError') throw new Error('请求超时，请检查后端服务是否正常');
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Stream a wizard step via SSE (POST /api/wizard/step/stream).
 * Calls callbacks.onPhase({ index, total, message }) for each phase,
 * callbacks.onResult(payload) on success,
 * callbacks.onError({ detail }) on failure,
 * callbacks.onDone() when the stream ends.
 */
async function streamStep(step, fromCheckpoint, callbacks) {
  const response = await fetch('/api/wizard/step/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ step, from_checkpoint: fromCheckpoint }),
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: 'Stream request failed' }));
    callbacks.onError?.({ detail: err.detail || 'Stream request failed' });
    callbacks.onDone?.();
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop(); // keep incomplete last line

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const raw = line.slice(6).trim();
        if (raw === '[DONE]') {
          callbacks.onDone?.();
          return;
        }
        try {
          const parsed = JSON.parse(raw);
          if (parsed.type === 'phase')  callbacks.onPhase?.(parsed);
          else if (parsed.type === 'result') callbacks.onResult?.(parsed);
          else if (parsed.type === 'error')  callbacks.onError?.(parsed);
        } catch (_) { /* ignore malformed lines */ }
      }
    }
  } finally {
    reader.releaseLock();
  }
  callbacks.onDone?.();
}

/**
 * Stream wizard initialization via SSE (POST /api/wizard/init/stream).
 * Returns an AbortController so the caller can cancel the stream.
 *
 * Callbacks:
 *   onPhase({ index, total, message })  — progress phase update
 *   onResult(payload)                   — success with checkpoint info
 *   onError({ detail })                 — error
 *   onDone()                            — stream ended
 */
function streamInit(idea, metadata, callbacks) {
  const controller = new AbortController();

  (async () => {
    let response;
    try {
      response = await fetch('/api/wizard/init/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ idea, metadata }),
        signal: controller.signal,
      });
    } catch (err) {
      if (err.name !== 'AbortError') {
        callbacks.onError?.({ detail: err.message || '初始化请求失败' });
      }
      callbacks.onDone?.();
      return;
    }

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: '初始化请求失败' }));
      callbacks.onError?.({ detail: err.detail || '初始化请求失败' });
      callbacks.onDone?.();
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split('\n');
        buffer = lines.pop();

        for (const line of lines) {
          if (line.startsWith(':')) continue; // heartbeat comment
          if (!line.startsWith('data: ')) continue;
          const raw = line.slice(6).trim();
          if (raw === '[DONE]') {
            callbacks.onDone?.();
            return;
          }
          try {
            const parsed = JSON.parse(raw);
            if (parsed.type === 'phase')  callbacks.onPhase?.(parsed);
            else if (parsed.type === 'result') callbacks.onResult?.(parsed);
            else if (parsed.type === 'error')  callbacks.onError?.(parsed);
          } catch (_) { /* ignore malformed lines */ }
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        callbacks.onError?.({ detail: err.message || '流读取失败' });
      }
    } finally {
      reader.releaseLock();
    }
    callbacks.onDone?.();
  })();

  return controller;
}
