export default function GroupedSlotView({ slotData, showFullStudentList }) {
  const slots = Object.entries(slotData || {});

  return (
    <div className="rounded-3xl bg-white/90 p-6 shadow-xl">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Grouped Slot Data</h2>
        <span className="text-xs uppercase tracking-[0.3em] text-slate-400">
          Output
        </span>
      </div>
      {slots.length === 0 ? (
        <div className="mt-4 rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
          No slot data available yet. Generate slot data to see results.
        </div>
      ) : (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          {slots.map(([slot, payload]) => (
            <div
              key={slot}
              className="rounded-2xl border border-slate-200 bg-white p-4"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-semibold text-slate-900">{slot}</h3>
                  {payload.is_single_course && (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">
                      Single Course Mode
                    </span>
                  )}
                </div>
                <span className="text-xs text-slate-500">
                  {(payload.courses || []).length} courses
                </span>
              </div>
              {(payload.courses || []).length === 0 ? (
                <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
                  No courses available for this slot yet.
                </div>
              ) : (
                <div className="mt-3 space-y-3 text-sm text-slate-700">
                  {(payload.courses || []).map((course) => (
                    <div
                      key={course}
                      className="rounded-xl border border-slate-100 bg-slate-50 px-3 py-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-slate-900">{course}</span>
                        <span className="text-xs text-slate-500">
                          {(payload.students_by_course?.[course] || []).length} students
                        </span>
                      </div>
                      {showFullStudentList && (
                        <div className="mt-2 max-h-32 overflow-y-auto rounded-lg bg-white p-2 text-xs text-slate-700">
                          <ul className="grid grid-cols-2 gap-2">
                            {(payload.students_by_course?.[course] || []).map(
                              (student) => (
                                <li
                                  key={student}
                                  className="rounded-md bg-slate-50 px-2 py-1"
                                >
                                  {student}
                                </li>
                              )
                            )}
                          </ul>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
