async function request(url, options = {}) {
  const res = await fetch(url, options);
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
  getState: (useLlm = false) => request(`/api/state?use_llm=${useLlm}`),

  processUpload: (file, { useLlm = false, commit = true, asOf = "" } = {}) => {
    const form = new FormData();
    form.append("file", file);
    form.append("use_llm", String(useLlm));
    form.append("commit", String(commit));
    if (asOf) form.append("as_of", asOf);
    return request("/api/process", { method: "POST", body: form });
  },

  processSample: (filename, { useLlm = false, commit = true, asOf = "" } = {}) =>
    request(`/api/samples/${encodeURIComponent(filename)}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_llm: useLlm, commit, as_of: asOf || null }),
    }),

  runDemo: ({ useLlm = false, asOf = "" } = {}) =>
    request("/api/demo/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_llm: useLlm, commit: true, as_of: asOf || null }),
    }),

  resetLedger: () => request("/api/ledger/reset", { method: "POST" }),

  getReport: (stem) => request(`/api/reports/${encodeURIComponent(stem)}`),

  pdfUrl: (filename) => `/api/pdf/${encodeURIComponent(filename)}`,
};
