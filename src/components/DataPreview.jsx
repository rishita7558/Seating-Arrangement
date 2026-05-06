export default function DataPreview({ meta }) {
  if (!meta) {
    return (
      <div className="mt-4 rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
        No file selected yet.
      </div>
    );
  }

  return (
    <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-slate-900">{meta.fileName}</p>
          <p className="text-xs text-slate-500">{meta.rowCount} rows</p>
        </div>
        <span
          className={
            "rounded-full px-3 py-1 text-xs font-semibold " +
            (meta.isValid
              ? "bg-emerald-100 text-emerald-700"
              : "bg-rose-100 text-rose-700")
          }
        >
          {meta.isValid ? "Valid format" : "Invalid format"}
        </span>
      </div>

      {!meta.isValid && meta.validationMessage && (
        <p className="mt-3 text-xs text-rose-600">{meta.validationMessage}</p>
      )}

      {meta.previewRows.length > 0 ? (
        <div className="mt-4 overflow-hidden rounded-xl border border-slate-200">
          <div className="max-h-48 overflow-auto">
            <table className="min-w-full text-left text-xs text-slate-700">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-400">
                <tr>
                  {meta.headers.map((header) => (
                    <th key={header} className="px-3 py-2">
                      {header}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {meta.previewRows.map((row, index) => (
                  <tr key={index} className="border-t border-slate-100">
                    {row.map((cell, cellIndex) => (
                      <td key={cellIndex} className="px-3 py-2">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="bg-slate-50 px-3 py-2 text-xs text-slate-500">
            Showing first 5 rows
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
          No preview rows available.
        </div>
      )}
    </div>
  );
}
