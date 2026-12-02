
const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");

console.log("API_BASE:", API_BASE);

async function request(path, options = {}) {
  console.log("Final URL:", `${API_BASE}/api${path}`);

  const res = await fetch(`${API_BASE}/api${path}`, options);
  const text = await res.text();

  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const msg = data?.detail || `Request failed (${res.status})`;
    throw new Error(msg);
  }

  return data;
}

export const api = {
  getState: (useLlm = false) =>
    request(`/state?use_llm=${useLlm}`),

  processUpload: (
    file,
    { useLlm = false, commit = true, asOf = "" } = {}
  ) => {
    const form = new FormData();
    form.append("file", file);
    form.append("use_llm", String(useLlm));
    form.append("commit", String(commit));
    if (asOf) form.append("as_of", asOf);

    return request("/process", {
      method: "POST",
      body: form,
    });
  },

  processSample: (
    filename,
    { useLlm = false, commit = true, asOf = "" } = {}
  ) =>
    request(`/samples/${encodeURIComponent(filename)}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        use_llm: useLlm,
        commit,
        as_of: asOf || null,
      }),
    }),

  runDemo: ({ useLlm = false, asOf = "" } = {}) =>
    request("/demo/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        use_llm: useLlm,
        commit: true,
        as_of: asOf || null,
      }),
    }),

  resetLedger: () =>
    request("/ledger/reset", { method: "POST" }),

  getReport: (stem) =>
    request(`/reports/${encodeURIComponent(stem)}`),

  createPurchaseOrder: (payload) =>
    request("/purchase-orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  pdfUrl: (filename) =>
    `${API_BASE}/api/pdf/${encodeURIComponent(filename)}`,
};
