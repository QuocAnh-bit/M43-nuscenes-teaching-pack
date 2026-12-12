// MV3 Background Service Worker: fetches M43 Studio calibration directly
// (avoids cross-origin Origin header from localhost:8080 so Studio PR #21 CSRF protection stays 100% intact).
const STUDIO_BASES = ["http://127.0.0.1:8765", "http://localhost:8765"];

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || msg.type !== "M43_FETCH_CALIB") return false;
  const scene = encodeURIComponent(msg.scene || "");
  (async () => {
    let lastErr = "M43 Studio chưa chạy (localhost:8765)";
    for (const base of STUDIO_BASES) {
      try {
        const res = await fetch(`${base}/api/calibration?scene=${scene}`, { cache: "no-store" });
        if (res.ok) {
          const data = await res.json();
          sendResponse({ ok: true, data });
          return;
        }
        lastErr = `HTTP ${res.status}`;
      } catch (e) {
        lastErr = e?.message || lastErr;
      }
    }
    sendResponse({ ok: false, error: lastErr });
  })();
  return true; // keep message channel open for async sendResponse
});
