import { API_BASE } from "./api";

/**
 * Stream SSE from a POST endpoint.
 * Calls onDelta(token) for each text chunk; onMeta(meta) for sources/count; onDone() at end.
 * Returns a function to abort.
 */
export function streamSSE(path, body, { onDelta, onMeta, onDone, onError }) {
  const ctrl = new AbortController();
  const token = localStorage.getItem("lumen_token");
  fetch(`${API_BASE}${path}`, {
    method: "POST",
    signal: ctrl.signal,
    headers: {
      "Content-Type": "application/json",
      "Accept": "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  })
    .then(async (res) => {
      if (!res.ok || !res.body) {
        onError && onError(new Error(`HTTP ${res.status}`));
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      // event accumulator
      let evName = "message";
      let evData = "";
      const dispatch = () => {
        if (!evData) { evName = "message"; return; }
        try {
          const obj = JSON.parse(evData);
          if (evName === "meta") onMeta && onMeta(obj);
          else if (evName === "error") onError && onError(new Error(obj.message || "stream error"));
          else if (evName === "done") onDone && onDone();
          else if (typeof obj.delta === "string") onDelta && onDelta(obj.delta);
        } catch (_e) { /* skip malformed event */ }
        evName = "message"; evData = "";
      };
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n")) !== -1) {
          const line = buf.slice(0, idx).replace(/\r$/, "");
          buf = buf.slice(idx + 1);
          if (line === "") { dispatch(); continue; }
          if (line.startsWith("event:")) evName = line.slice(6).trim();
          else if (line.startsWith("data:")) evData += (evData ? "\n" : "") + line.slice(5).trim();
        }
      }
      dispatch();
      onDone && onDone();
    })
    .catch((e) => { if (e.name !== "AbortError") onError && onError(e); });
  return () => ctrl.abort();
}
