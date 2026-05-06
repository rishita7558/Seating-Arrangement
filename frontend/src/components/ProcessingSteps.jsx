const STATUS_STYLES = {
  pending: "border-slate-200 text-slate-400",
  active: "border-amber-300 text-amber-700",
  done: "border-emerald-300 text-emerald-700",
  error: "border-rose-300 text-rose-700",
};

const STATUS_ICON = {
  pending: "○",
  active: "●",
  done: "✔",
  error: "!",
};

export default function ProcessingSteps({ steps }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <h3 className="text-sm font-semibold text-slate-900">Processing Steps</h3>
      <ul className="mt-3 space-y-2 text-sm">
        {steps.map((step) => (
          <li
            key={step.label}
            className={
              "flex items-center gap-2 rounded-lg border px-3 py-2 " +
              STATUS_STYLES[step.status]
            }
          >
            <span className="text-xs font-semibold">{STATUS_ICON[step.status]}</span>
            <span>{step.label}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
