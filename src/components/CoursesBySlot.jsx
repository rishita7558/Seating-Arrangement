export default function CoursesBySlot({
  coursesBySlot,
  studentsByCourse,
  singleCourseSlots,
}) {
  const slots = ["FN", "AN"];

  return (
    <div className="rounded-3xl bg-white/90 p-6 shadow-xl">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Courses by Slot</h2>
        <span className="text-xs uppercase tracking-[0.3em] text-slate-400">
          Summary
        </span>
      </div>
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {slots.map((slot) => {
          const courses = coursesBySlot?.[slot] || [];
          return (
            <div
              key={slot}
              className="rounded-2xl border border-slate-200 bg-white p-4"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-semibold text-slate-800">{slot}</h3>
                  {singleCourseSlots.includes(slot) && (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">
                      single course
                    </span>
                  )}
                </div>
                <span className="text-xs text-slate-500">{courses.length} courses</span>
              </div>
              {courses.length === 0 ? (
                <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
                  No courses available for this slot yet.
                </div>
              ) : (
                <ul className="mt-3 space-y-2 text-sm text-slate-700">
                  {courses.map((course) => {
                    const count = studentsByCourse?.[course]?.length || 0;
                    return (
                      <li key={course} className="text-sm text-slate-700">
                        <span className="font-medium text-slate-900">
                          {slot}: {course} -&gt; {count} students
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
