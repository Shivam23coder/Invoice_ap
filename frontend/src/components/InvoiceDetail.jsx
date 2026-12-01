import { useState } from "react";
import { Eye, FileCode2, CheckSquare, GitBranch, Receipt, X } from "lucide-react";
import { DecisionBadge } from "./DecisionBadge";
import { CHECK_TONE, DECISION_META, formatConf, formatMoney } from "../utils/format";
import { api } from "../api";

function FieldBox({ label, value, conf, source, derived }) {
  return (
    <div className="kv-box">
      <div className="kv-label">
        <span>{label}</span>
        <span style={{ display: "inline-flex", gap: 4 }}>
          {source && <span className="badge badge-info">{source}</span>}
          {derived && <span className="badge badge-muted">derived</span>}
          {conf !== undefined && <span className="mono">{formatConf(conf)}</span>}
        </span>
      </div>
      <div className="kv-val">{value || "—"}</div>
    </div>
  );
}

function ReasonBlock({ title, items }) {
  if (!items || items.length === 0) return null;
  return (
    <div>
      <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em" }}>
        {title}
      </div>
      <ul className="reason-list">
        {items.map((item, idx) => (
          <li key={`${item.check}-${idx}`}>
            <strong className="mono">[{item.check}]</strong> {item.message}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function InvoiceDetail({ result, markdown }) {
  const [showPdf, setShowPdf] = useState(false);
  const [rawTab, setRawTab] = useState(null); // null | "markdown" | "json"

  if (!result) {
    return (
      <div className="card">
        <div className="empty-state">
          <Receipt size={34} style={{ opacity: 0.45 }} />
          <h3 style={{ margin: "10px 0 4px" }}>No invoice selected</h3>
          <p style={{ margin: 0 }}>
            Upload an invoice PDF, click <strong>Run</strong> on a sample edge case, or click{" "}
            <strong>Run 13-Case Demo</strong> in the header.
          </p>
        </div>
      </div>
    );
  }

  const inv = result.invoice;
  const tone = DECISION_META[result.decision]?.tone || "muted";
  const derivedSet = new Set(inv.derived_fields || []);
  const conf = inv.confidence || {};
  const sources = inv.sources || {};
  const candidates = result.po_resolution?.candidates || [];

  return (
    <div className="stack">
      <div className={`decision-banner tone-${tone}`}>
        <div className="banner-head">
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <DecisionBadge decision={result.decision} />
            <span className="mono" style={{ fontWeight: 700, fontSize: 15 }}>
              {result.file}
            </span>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-sm" onClick={() => setShowPdf(true)}>
              <Eye size={13} /> View PDF
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setRawTab(rawTab === "markdown" ? null : "markdown")}
            >
              <FileCode2 size={13} /> {rawTab === "markdown" ? "Hide Markdown" : "Markdown"}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setRawTab(rawTab === "json" ? null : "json")}
            >
              <FileCode2 size={13} /> {rawTab === "json" ? "Hide JSON" : "JSON"}
            </button>
          </div>
        </div>

        <div style={{ fontSize: 13.5 }}>
          <strong>Next action:</strong> {result.action}
        </div>

        <ReasonBlock title="Why" items={result.reasons} />
        <ReasonBlock title="Also flagged" items={result.also_flagged} />
        <ReasonBlock title="Notes / conditions" items={result.conditions_notes} />
      </div>

      {rawTab && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">{rawTab === "markdown" ? "Markdown Report" : "JSON Output"}</h3>
            <button type="button" className="btn btn-sm" onClick={() => setRawTab(null)}>
              <X size={13} /> Close
            </button>
          </div>
          <div className="card-body">
            <pre className="code-block">
              {rawTab === "markdown" ? markdown : JSON.stringify(result, null, 2)}
            </pre>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Receipt size={16} /> Extracted Invoice Fields
          </h3>
          {inv.tax_embedded && <span className="badge badge-info">Tax Embedded in Total</span>}
        </div>
        <div className="card-body stack">
          <div className="kv-grid">
            <FieldBox
              label="Vendor"
              value={inv.vendor_name ? `${inv.vendor_name}${inv.vendor_id ? ` (${inv.vendor_id})` : ""}` : null}
              conf={conf.vendor}
              source={sources.vendor_id}
            />
            <FieldBox
              label="Invoice Number"
              value={inv.invoice_number}
              conf={conf.invoice_number}
              source={sources.invoice_number}
            />
            <FieldBox
              label="Invoice Date"
              value={inv.invoice_date}
              conf={conf.invoice_date}
              source={sources.invoice_date}
            />
            <FieldBox
              label="Resolved PO"
              value={
                result.po
                  ? `${result.po} (${result.po_resolution?.method || "explicit"})`
                  : inv.po_reference
                    ? `${inv.po_reference} (unresolved)`
                    : "None"
              }
              conf={conf.po_reference}
              source={sources.po_reference}
            />
            <FieldBox
              label="Subtotal (Net)"
              value={formatMoney(inv.subtotal, inv.currency)}
              conf={conf.subtotal}
              source={sources.subtotal}
              derived={derivedSet.has("subtotal")}
            />
            <FieldBox
              label="Tax"
              value={formatMoney(inv.tax, inv.currency)}
              conf={conf.tax}
              source={sources.tax}
              derived={derivedSet.has("tax")}
            />
            <FieldBox
              label="Total"
              value={formatMoney(inv.total, inv.currency)}
              conf={conf.total}
              source={sources.total}
            />
            <FieldBox label="Reference Text" value={inv.reference_text} />
          </div>

          {inv.lines?.length > 0 && (
            <div>
              <h4 style={{ margin: "4px 0 8px", fontSize: 13 }}>
                Line Items ({inv.lines.length})
                {sources.lines && (
                  <span className="badge badge-info" style={{ marginLeft: 8 }}>
                    {sources.lines}
                  </span>
                )}
              </h4>
              <div style={{ overflowX: "auto", border: "1px solid var(--border)", borderRadius: 8 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Description</th>
                      <th className="num">Qty</th>
                      <th className="num">Unit Price</th>
                      <th className="num">Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inv.lines.map((line, i) => (
                      <tr key={i}>
                        <td>{line.description}</td>
                        <td className="num mono">{line.qty}</td>
                        <td className="num mono">{formatMoney(line.unit_price, inv.currency)}</td>
                        <td className="num mono">{formatMoney(line.amount, inv.currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {candidates.length > 0 && (
            <div>
              <h4 style={{ margin: "4px 0 8px", fontSize: 13 }}>Inferred PO Candidates</h4>
              <div style={{ overflowX: "auto", border: "1px solid var(--border)", borderRadius: 8 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>PO</th>
                      <th className="num">Combined Score</th>
                      <th className="num">Amount Score</th>
                      <th className="num">Text Score</th>
                      <th className="num">Remaining Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {candidates.map((c) => (
                      <tr key={c.po_id}>
                        <td className="mono" style={{ fontWeight: 600 }}>
                          {c.po_id}
                          {result.po === c.po_id && (
                            <span className="badge badge-approve" style={{ marginLeft: 8 }}>
                              Selected
                            </span>
                          )}
                        </td>
                        <td className="num mono">{c.score}</td>
                        <td className="num mono">{c.amount_score}</td>
                        <td className="num mono">{c.text_score}</td>
                        <td className="num mono">{formatMoney(c.remaining, inv.currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <CheckSquare size={16} /> Validation Checks ({result.checks.length})
          </h3>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Check</th>
                <th>Status</th>
                <th>Route</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {result.checks.map((c, idx) => (
                <tr key={`${c.id}-${idx}`}>
                  <td className="mono" style={{ fontWeight: 600, whiteSpace: "nowrap" }}>
                    {c.id}
                  </td>
                  <td>
                    <span className={`badge badge-${CHECK_TONE[c.status] || "muted"}`}>{c.status}</span>
                  </td>
                  <td className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    {c.route || "—"}
                  </td>
                  <td>{c.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <GitBranch size={16} /> Pipeline Trace ({result.trace.length} steps)
          </h3>
        </div>
        <div className="card-body">
          <div className="trace-list">
            {result.trace.map((step, idx) => (
              <div key={idx} className="trace-item">
                <div className="trace-head">
                  <strong>{step.step}</strong>
                  <span className="mono" style={{ color: "var(--text-subtle)" }}>
                    {step.ms} ms
                  </span>
                </div>
                <div className="trace-summary">{step.summary}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {showPdf && (
        <div className="modal-backdrop" onClick={() => setShowPdf(false)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title mono">{result.file}</h3>
              <button type="button" className="btn btn-sm" onClick={() => setShowPdf(false)}>
                <X size={14} /> Close
              </button>
            </div>
            <iframe title={result.file} src={api.pdfUrl(result.file)} />
          </div>
        </div>
      )}
    </div>
  );
}
