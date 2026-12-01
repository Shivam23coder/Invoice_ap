import { Database, Sliders } from "lucide-react";
import { DecisionBadge } from "./DecisionBadge";
import { formatMoney } from "../utils/format";

export function LedgerPanel({ ledger, config, onSelectEntry }) {
  return (
    <div className="stack">
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Database size={16} /> Processed Invoice Ledger ({ledger.length})
          </h3>
          <span style={{ fontSize: 12, color: "var(--text-subtle)" }}>
            Only AUTO_APPROVE entries consume PO balance; all entries check for duplicates
          </span>
        </div>
        {ledger.length === 0 ? (
          <div className="empty-state">Ledger is currently empty. Process invoices to populate it.</div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Vendor</th>
                  <th>Invoice #</th>
                  <th>Date</th>
                  <th>PO</th>
                  <th className="num">Net</th>
                  <th className="num">Total</th>
                  <th>Decision</th>
                  <th>PO Consumed</th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((e, idx) => (
                  <tr
                    key={`${e.file}-${idx}`}
                    style={{ cursor: "pointer" }}
                    onClick={() => onSelectEntry(e.file)}
                  >
                    <td className="mono" style={{ fontWeight: 600 }}>
                      {e.file}
                    </td>
                    <td className="mono">{e.vendor_id || "—"}</td>
                    <td className="mono">{e.invoice_number || "—"}</td>
                    <td className="mono">{e.invoice_date || "—"}</td>
                    <td className="mono">{e.po || "—"}</td>
                    <td className="num mono">{formatMoney(e.net)}</td>
                    <td className="num mono">{formatMoney(e.total)}</td>
                    <td>
                      <DecisionBadge decision={e.decision} compact />
                    </td>
                    <td>{e.decision === "AUTO_APPROVE" ? "Yes" : "No"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Sliders size={16} /> Active Policy Configuration
          </h3>
        </div>
        <div className="card-body">
          <pre className="code-block">{JSON.stringify(config, null, 2)}</pre>
        </div>
      </div>
    </div>
  );
}
