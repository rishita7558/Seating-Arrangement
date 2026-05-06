import { useState } from "react";

function JsonBlock({ title, data }) {
  const jsonText = JSON.stringify(data || {}, null, 2);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(jsonText);
    } catch (error) {
      // Clipboard might be unavailable; ignore.
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold text-slate-900">{title}</h4>
        <button
          type="button"
          onClick={handleCopy}
          className="text-xs font-semibold text-amber-600"
        >
          Copy JSON
        </button>
      </div>
      <pre className="mt-3 max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
        {jsonText}
      </pre>
    </div>
  );
}

export default function DebugPanel({ coursesBySlot, studentsByCourse, slotData }) {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <div className="rounded-3xl border border-slate-200 bg-white/80 p-6 shadow-xl">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="flex w-full items-center justify-between text-left text-sm font-semibold text-slate-900"
      >
        Developer Debug Panel
        <span className="text-xs text-slate-500">{isOpen ? "Hide" : "Show"}</span>
      </button>
      {isOpen && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <JsonBlock title="courses_by_slot" data={coursesBySlot} />
          <JsonBlock title="students_by_course" data={studentsByCourse} />
          <JsonBlock title="slot_data" data={slotData} />
        </div>
      )}
    </div>
  );
}
