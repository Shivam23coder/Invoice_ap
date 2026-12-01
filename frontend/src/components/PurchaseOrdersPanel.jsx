import { ClipboardList, Building2 } from "lucide-react";
import { formatMoney } from "../utils/format";

export function PurchaseOrdersPanel({ purchaseOrders, vendors }) {
  const vendorEntries = Object.entries(vendors || {});

  return (
    <div className="stack">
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
