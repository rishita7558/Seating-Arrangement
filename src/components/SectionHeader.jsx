export default function SectionHeader({ title, subtitle }) {
  return (
    <div className="flex items-center justify-between">
      <h2 className="text-xl font-semibold text-slate-900">{title}</h2>
      {subtitle && (
        <span className="text-xs uppercase tracking-[0.3em] text-slate-400">
          {subtitle}
        </span>
      )}
    </div>
  );
}
