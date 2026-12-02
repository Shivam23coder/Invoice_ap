import { useState } from "react";
import { Building2, Plus, Trash2, Lock } from "lucide-react";
import { formatMoney } from "../utils/format";

const EMPTY_LINE = () => ({ desc: "", qty: "1", unit_price: "" });

export function PurchaseOrdersPanel({ purchaseOrders, vendors, onCreatePO }) {
  const vendorEntries = Object.entries(vendors || {});
  const [poId, setPoId] = useState("");
  const [vendorId, setVendorId] = useState(vendorEntries[0]?.[0] || "V001");
  const [poDate, setPoDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [currency, setCurrency] = useState("INR");
  const [lines, setLines] = useState([EMPTY_LINE()]);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);
  const [formSuccess, setFormSuccess] = useState(null);

  const updateLine = (idx, field, value) => {
    setLines((prev) => prev.map((l, i) => (i === idx ? { ...l, [field]: value } : l)));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError(null);
    setFormSuccess(null);
    setSubmitting(true);
    try {
      const payload = {
        po_id: poId.trim().toUpperCase(),
        vendor_id: vendorId,
        date: poDate,
        currency,
        lines: lines.map((l) => ({
          desc: l.desc.trim(),
          qty: Number(l.qty),
          unit_price: Number(l.unit_price),
        })),
      };
      const res = await onCreatePO(payload);
      setFormSuccess(`Placed ${res.po_id}. It is now locked and cannot be edited.`);
      setPoId("");
      setLines([EMPTY_LINE()]);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="stack">
      {onCreatePO && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Plus size={16} /> Place New Purchase Order
            </h3>
            <span className="badge badge-muted">
              <Lock size={11} /> Immutable once placed
            </span>
          </div>
          <form className="card-body stack" style={{ gap: 12 }} onSubmit={handleSubmit}>
            {formError && <div className="alert-error" style={{ marginBottom: 0 }}>{formError}</div>}
            {formSuccess && (
              <div className="badge badge-approve" style={{ padding: "8px 12px", borderRadius: 8 }}>
                {formSuccess}
              </div>
            )}

            <div className="kv-grid">
              <label className="kv-box">
                <span className="kv-label">PO ID</span>
                <input
                  required
                  placeholder="PO-6001"
                  value={poId}
                  onChange={(e) => setPoId(e.target.value)}
                  style={{ width: "100%", marginTop: 4, padding: "5px 8px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                />
              </label>

              <label className="kv-box">
                <span className="kv-label">Vendor</span>
                <select
                  value={vendorId}
                  onChange={(e) => setVendorId(e.target.value)}
                  style={{ width: "100%", marginTop: 4, padding: "5px 8px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                >
                  {vendorEntries.map(([vid, v]) => (
                    <option key={vid} value={vid}>
                      {vid} — {v.name} ({v.status})
                    </option>
                  ))}
                </select>
              </label>

              <label className="kv-box">
                <span className="kv-label">Date</span>
                <input
                  type="date"
                  required
                  value={poDate}
                  onChange={(e) => setPoDate(e.target.value)}
                  style={{ width: "100%", marginTop: 4, padding: "5px 8px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                />
              </label>

              <label className="kv-box">
                <span className="kv-label">Currency</span>
                <select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  style={{ width: "100%", marginTop: 4, padding: "5px 8px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                >
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                </select>
              </label>
            </div>

            <div className="stack" style={{ gap: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ fontSize: 13 }}>Line Items</strong>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setLines((prev) => [...prev, EMPTY_LINE()])}
                >
                  <Plus size={12} /> Add Line
                </button>
              </div>
              {lines.map((line, idx) => (
                <div key={idx} style={{ display: "grid", gridTemplateColumns: "1fr 110px 140px auto", gap: 8 }}>
                  <input
                    required
                    placeholder="Item description"
                    value={line.desc}
                    onChange={(e) => updateLine(idx, "desc", e.target.value)}
                    style={{ padding: "6px 9px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                  />
                  <input
                    type="number"
                    required
                    min="0.01"
                    step="any"
                    placeholder="Qty"
                    value={line.qty}
                    onChange={(e) => updateLine(idx, "qty", e.target.value)}
                    style={{ padding: "6px 9px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                  />
                  <input
                    type="number"
                    required
                    min="0"
                    step="any"
                    placeholder="Unit price"
                    value={line.unit_price}
                    onChange={(e) => updateLine(idx, "unit_price", e.target.value)}
                    style={{ padding: "6px 9px", borderRadius: 6, border: "1px solid var(--border-strong)" }}
                  />
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    disabled={lines.length === 1}
                    onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Placing PO..." : "Place PO"}
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="po-grid">
        {purchaseOrders.map((po) => {
          const pct = po.net > 0 ? Math.min(100, Math.round((po.used_net / po.net) * 100)) : 0;
          return (
            <div key={po.po_id} className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title mono">{po.po_id}</h3>
                  <div style={{ fontSize: 12, color: "var(--text-subtle)" }}>
                    {po.vendor_name} ({po.vendor_id}) · Raised {po.date}
                  </div>
                </div>
                <span className={`badge badge-${po.status === "open" ? "approve" : "muted"}`}>
                  {po.status}
                </span>
              </div>
              <div className="card-body stack" style={{ gap: 12 }}>
                <div>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 12,
                      marginBottom: 6,
                    }}
                  >
                    <span>
                      Used: <strong className="mono">{formatMoney(po.used_net, po.currency)}</strong>
                    </span>
                    <span>
                      Remaining: <strong className="mono">{formatMoney(po.remaining_net, po.currency)}</strong>
                    </span>
                  </div>
                  <div className="progress-track">
                    <div
                      className={`progress-fill ${pct >= 100 ? "full" : ""}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--text-subtle)", marginTop: 4 }}>
                    PO Total (net): {formatMoney(po.net, po.currency)} ({pct}% billed)
                    {po.invoices.length > 0 && ` · Invoices: ${po.invoices.join(", ")}`}
                  </div>
                </div>

                <div style={{ border: "1px solid var(--border)", borderRadius: 8, overflow: "hidden" }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Line Item</th>
                        <th className="num">Ordered</th>
                        <th className="num">Billed</th>
                        <th className="num">Left</th>
                        <th className="num">Price</th>
                      </tr>
                    </thead>
                    <tbody>
                      {po.lines.map((line) => (
                        <tr key={line.index}>
                          <td>{line.desc}</td>
                          <td className="num mono">{line.qty}</td>
                          <td className="num mono">{line.billed_qty}</td>
                          <td className="num mono" style={{ fontWeight: 600 }}>
                            {line.remaining_qty}
                          </td>
                          <td className="num mono">{formatMoney(line.unit_price, po.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Building2 size={16} /> Vendor Master ({vendorEntries.length})
          </h3>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Vendor Name</th>
                <th>GSTIN</th>
                <th>Aliases</th>
                <th className="num">Tax Rate</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {vendorEntries.map(([vid, v]) => (
                <tr key={vid}>
                  <td className="mono" style={{ fontWeight: 600 }}>
                    {vid}
                  </td>
                  <td>{v.name}</td>
                  <td className="mono">{v.gstin}</td>
                  <td style={{ color: "var(--text-muted)" }}>
                    {v.aliases?.length ? v.aliases.join(", ") : "—"}
                  </td>
                  <td className="num mono">{Math.round((v.tax_rate || 0) * 100)}%</td>
                  <td>
                    <span className={`badge badge-${v.status === "approved" ? "approve" : "reject"}`}>
                      {v.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
