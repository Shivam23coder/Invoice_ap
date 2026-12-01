export const DECISION_META = {
  AUTO_APPROVE: { label: "Auto Approve", tone: "approve" },
  ROUTE_TO_REVIEW: { label: "Route to Review", tone: "review" },
  REQUEST_INFO: { label: "Request Info", tone: "info" },
  REJECT: { label: "Reject", tone: "reject" },
};

export const CHECK_TONE = {
  PASS: "approve",
  INFO: "info",
  FLAG: "reject",
  SKIP: "muted",
};

export function formatMoney(value, currency = "INR") {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  const num = Number(value).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${currency} ${num}`;
}

export function formatConf(value) {
  if (value === null || value === undefined) return null;
  return `${Math.round(Number(value) * 100)}%`;
}
