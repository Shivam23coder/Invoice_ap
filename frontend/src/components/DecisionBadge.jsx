import { CheckCircle2, AlertTriangle, HelpCircle, XCircle } from "lucide-react";
import { DECISION_META } from "../utils/format";

const ICONS = {
  AUTO_APPROVE: CheckCircle2,
  ROUTE_TO_REVIEW: AlertTriangle,
  REQUEST_INFO: HelpCircle,
  REJECT: XCircle,
};

export function DecisionBadge({ decision, compact = false }) {
  if (!decision) {
    return <span className="badge badge-muted">Not run</span>;
  }
  const meta = DECISION_META[decision] || { label: decision, tone: "muted" };
  const Icon = ICONS[decision];
  return (
    <span className={`badge badge-${meta.tone}`}>
      {Icon && <Icon size={12} />}
      {compact ? decision : meta.label}
    </span>
  );
}
