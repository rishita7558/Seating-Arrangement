export default function RoomTable({ rooms }) {
  const entries = Object.entries(rooms || {});

  return (
    <div className="rounded-3xl bg-white/90 p-6 shadow-xl">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Rooms Summary</h2>
        <span className="text-xs uppercase tracking-[0.3em] text-slate-400">
          Capacity
        </span>
      </div>
      <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Room</th>
              <th className="px-4 py-3">Rows</th>
              <th className="px-4 py-3">Columns</th>
              <th className="px-4 py-3">Capacity</th>
              <th className="px-4 py-3">Benches</th>
            </tr>
          </thead>
          <tbody>
            {entries.length === 0 ? (
              <tr>
                <td
                  colSpan={5}
                  className="px-4 py-6 text-center text-sm text-slate-500"
                >
                  No rooms data available.
                </td>
              </tr>
            ) : (
              entries.map(([room, info]) => (
                <tr key={room} className="border-t border-slate-100">
                  <td className="px-4 py-3 font-medium text-slate-900">{room}</td>
                  <td className="px-4 py-3 text-slate-600">{info.rows}</td>
                  <td className="px-4 py-3 text-slate-600">{info.cols}</td>
                  <td className="px-4 py-3 text-slate-600">{info.capacity}</td>
                  <td className="px-4 py-3 text-slate-600">
                    {info.rows * info.cols}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
