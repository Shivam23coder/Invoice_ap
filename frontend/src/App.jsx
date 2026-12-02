import { useCallback, useEffect, useState } from "react";
import {
  FileCheck2,
  PlayCircle,
  RotateCcw,
  Calendar,
  Cpu,
  LayoutDashboard,
  ClipboardList,
  Database,
  AlertCircle,
  X,
} from "lucide-react";
import { api } from "./api";
import { SampleQueue } from "./components/SampleQueue";
import { InvoiceDetail } from "./components/InvoiceDetail";
import { PurchaseOrdersPanel } from "./components/PurchaseOrdersPanel";
import { LedgerPanel } from "./components/LedgerPanel";
import { DECISION_META } from "./utils/format";

export default function App() {
  const [state, setState] = useState(null);
  const [tab, setTab] = useState("workbench"); // workbench | pos | ledger
  const [useLlm, setUseLlm] = useState(false);
  const [commitToLedger, setCommitToLedger] = useState(true);
  const [asOfMode, setAsOfMode] = useState("demo"); // demo | today
  const [busyFile, setBusyFile] = useState(null);
  const [demoRunning, setDemoRunning] = useState(false);
  const [demoSummary, setDemoSummary] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [reportsByFile, setReportsByFile] = useState({});
  const [error, setError] = useState(null);

  const loadState = useCallback(async (llmFlag) => {
    try {
      const next = await api.getState(llmFlag);
      setState(next);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    loadState(useLlm);
  }, [loadState, useLlm]);

  const asOfValue = asOfMode === "today" ? "today" : "";

  const storeReport = (payload) => {
    const file = payload.result.file;
    setReportsByFile((prev) => ({
      ...prev,
      [file]: { result: payload.result, markdown: payload.markdown },
    }));
    setSelectedFile(file);
    if (payload.state) setState(payload.state);
  };

  const handleUpload = async (file) => {
    setError(null);
    setBusyFile("__upload__");
    try {
      const data = await api.processUpload(file, {
        useLlm,
        commit: commitToLedger,
        asOf: asOfValue,
      });
      storeReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyFile(null);
    }
  };

  const handleProcessSample = async (filename) => {
    setError(null);
    setBusyFile(filename);
    try {
      const data = await api.processSample(filename, {
        useLlm,
        commit: true,
        asOf: asOfValue,
      });
      storeReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyFile(null);
    }
  };

  const handleRunDemo = async () => {
    setError(null);
    setDemoRunning(true);
    try {
      const data = await api.runDemo({ useLlm, asOf: asOfValue });
      const nextReports = {};
      for (const item of data.results) {
        nextReports[item.result.file] = {
          result: item.result,
          markdown: item.markdown,
        };
      }
      setReportsByFile(nextReports);
      setState(data.state);
      setDemoSummary(data.summary);
      if (data.results.length > 0) {
        setSelectedFile((prev) => (prev && nextReports[prev] ? prev : data.results[0].result.file));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setDemoRunning(false);
    }
  };

  const handleResetLedger = async () => {
    setError(null);
    try {
      const data = await api.resetLedger();
      setState(data.state);
      setReportsByFile({});
      setSelectedFile(null);
      setDemoSummary(null);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSelectFile = async (filename) => {
    setSelectedFile(filename);
    setTab("workbench");
    if (reportsByFile[filename]) return;
    try {
      const rep = await api.getReport(filename);
      setReportsByFile((prev) => ({ ...prev, [filename]: rep }));
    } catch {
      // File has not been processed yet; leave empty state or prompt to run.
    }
  };

  const activeReport = selectedFile ? reportsByFile[selectedFile] : null;
  const counts = state?.ledger_counts || {};

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <FileCheck2 size={20} />
          </div>
          <div>
            <h1>Invoice AP Workbench</h1>
            <p>PDF extraction, PO matching &amp; reasoned decision audit</p>
          </div>
        </div>

        <div className="topbar-controls">
          <label className="control-chip" title="Evaluation date for age / future-date checks">
            <Calendar size={14} />
            <span>As of</span>
            <select value={asOfMode} onChange={(e) => setAsOfMode(e.target.value)}>
              <option value="demo">2026-11-29 (Demo)</option>
              <option value="today">Today</option>
            </select>
          </label>

          <label
            className="control-chip"
            style={{ cursor: "pointer" }}
            title={state?.llm_status || "Checking LLM status"}
          >
            <Cpu size={14} />
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
            />
            <span>LLM fallback</span>
            <span className="badge badge-muted">
              {useLlm ? (state?.llm_available ? "ready" : "no key") : "off"}
            </span>
          </label>

          <button
            type="button"
            className="btn btn-primary"
            disabled={demoRunning || Boolean(busyFile)}
            onClick={handleRunDemo}
          >
            <PlayCircle size={15} />
            {demoRunning ? "Running 13 cases..." : "Run 13-Case Demo"}
          </button>

          <button
            type="button"
            className="btn btn-danger"
            disabled={demoRunning || Boolean(busyFile)}
            onClick={handleResetLedger}
          >
            <RotateCcw size={14} />
            Reset Ledger
          </button>
        </div>
      </header>

      <div className="subnav">
        <nav className="tabs">
          <button
            type="button"
            className={`tab-btn ${tab === "workbench" ? "active" : ""}`}
            onClick={() => setTab("workbench")}
          >
            <LayoutDashboard size={15} /> Workbench
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "pos" ? "active" : ""}`}
            onClick={() => setTab("pos")}
          >
            <ClipboardList size={15} /> Purchase Orders &amp; Vendors
          </button>
          <button
            type="button"
            className={`tab-btn ${tab === "ledger" ? "active" : ""}`}
            onClick={() => setTab("ledger")}
          >
            <Database size={15} /> Ledger &amp; Policy ({state?.ledger?.length ?? 0})
          </button>
        </nav>

        <div className="summary-strip">
          {demoSummary && (
            <span className="badge badge-approve">
              Demo: {demoSummary.matched}/{demoSummary.total} matched expected
            </span>
          )}
          {Object.entries(DECISION_META).map(([key, meta]) => (
            <span key={key} className={`badge badge-${meta.tone}`}>
              {meta.label}: {counts[key] ?? 0}
            </span>
          ))}
        </div>
      </div>

      <main className="main-content">
        {error && (
          <div className="alert-error">
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <AlertCircle size={16} /> {error}
            </span>
            <button type="button" className="btn btn-sm" onClick={() => setError(null)}>
              <X size={13} />
            </button>
          </div>
        )}

        {!state ? (
          <div className="card">
            <div className="empty-state">Connecting to Invoice AP backend...</div>
          </div>
        ) : tab === "workbench" ? (
          <div className="workbench-grid">
            <SampleQueue
              samples={state.samples}
              selectedFile={selectedFile}
              busyFile={busyFile}
              commitToLedger={commitToLedger}
              onToggleCommit={setCommitToLedger}
              onUploadFile={handleUpload}
              onProcessSample={handleProcessSample}
              onSelectSample={(s) => handleSelectFile(s.file)}
            />
            <InvoiceDetail
              result={activeReport?.result || null}
              markdown={activeReport?.markdown || ""}
            />
          </div>
        ) : tab === "pos" ? (
          <PurchaseOrdersPanel
            purchaseOrders={state.purchase_orders}
            vendors={state.vendors}
            onCreatePO={async (payload) => {
              const data = await api.createPurchaseOrder(payload);
              setState(data.state);
              return data;
            }}
          />
        ) : (
          <LedgerPanel
            ledger={state.ledger}
            config={state.config}
            onSelectEntry={handleSelectFile}
          />
        )}
      </main>
    </div>
  );
}
