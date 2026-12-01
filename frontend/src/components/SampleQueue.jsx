import { useRef, useState } from "react";
import { Upload, Play, FileText, Check } from "lucide-react";
import { DecisionBadge } from "./DecisionBadge";

export function SampleQueue({
  samples,
  selectedFile,
  busyFile,
  commitToLedger,
  onToggleCommit,
  onUploadFile,
  onProcessSample,
  onSelectSample,
}) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files) => {
    const file = files?.[0];
    if (file) onUploadFile(file);
  };

  return (
    <div className="stack">
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <Upload size={16} /> Upload Invoice PDF
          </h2>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={commitToLedger}
              onChange={(e) => onToggleCommit(e.target.checked)}
            />
            Record in ledger
          </label>
        </div>
        <div className="card-body">
          <div
            className={`dropzone ${dragging ? "dragging" : ""}`}
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFiles(e.dataTransfer.files);
            }}
          >
            <Upload size={20} color="var(--primary)" />
            <p>{busyFile === "__upload__" ? "Processing PDF..." : "Drop an invoice PDF here or click to browse"}</p>
            <span>Runs text extraction, validation, duplicate &amp; PO matching</span>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,application/pdf"
              style={{ display: "none" }}
              onChange={(e) => {
                handleFiles(e.target.files);
                e.target.value = "";
              }}
            />
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <FileText size={16} /> Sample Edge Cases ({samples.length})
          </h2>
          <span style={{ fontSize: 12, color: "var(--text-subtle)" }}>
            Step through in order
          </span>
        </div>
        <div className="sample-list">
          {samples.map((s) => {
            const isSelected = selectedFile === s.file;
            const isBusy = busyFile === s.file;
            const matched = s.processed && s.actual_decision === s.expected_effective;
            return (
              <div
                key={s.file}
                className={`sample-item ${isSelected ? "selected" : ""}`}
                onClick={() => onSelectSample(s)}
              >
                <div className="sample-row-top">
                  <span className="sample-name mono">{s.file}</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={Boolean(busyFile)}
                    onClick={(e) => {
                      e.stopPropagation();
                      onProcessSample(s.file);
                    }}
                  >
                    <Play size={11} />
                    {isBusy ? "Running..." : s.processed ? "Re-run" : "Run"}
                  </button>
                </div>
                <div className="sample-desc">{s.what}</div>
                <div className="sample-meta">
                  <span className="badge badge-muted">{s.edge_case}</span>
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <span style={{ fontSize: 11, color: "var(--text-subtle)" }}>
                      exp: <strong>{s.expected_effective}</strong>
                    </span>
                    {s.processed && (
                      <>
                        <DecisionBadge decision={s.actual_decision} compact />
                        {matched && <Check size={13} color="var(--approve-fg)" />}
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
