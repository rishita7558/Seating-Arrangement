import { useState } from "react";

export default function StudentsTable({ studentsByCourse }) {
  const [expandedCourse, setExpandedCourse] = useState(null);
  const entries = Object.entries(studentsByCourse || {});

  return (
    <div className="rounded-3xl bg-white/90 p-6 shadow-xl">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Students by Course</h2>
        <span className="text-xs uppercase tracking-[0.3em] text-slate-400">
          Details
        </span>
      </div>
      <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Course</th>
              <th className="px-4 py-3">Student Count</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody>
            {entries.length === 0 ? (
              <tr>
                <td
                  colSpan={3}
                  className="px-4 py-6 text-center text-sm text-slate-500"
                >
                  No students data available.
                </td>
              </tr>
            ) : (
              entries.map(([course, students]) => (
                <tr key={course} className="border-t border-slate-100">
                  <td className="px-4 py-3 font-medium text-slate-900">{course}</td>
                  <td className="px-4 py-3 text-slate-600">{students.length}</td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedCourse(expandedCourse === course ? null : course)
                      }
                      className="text-xs font-semibold text-amber-600"
                    >
                      {expandedCourse === course ? "Hide" : "View"} roll numbers
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {expandedCourse && (
        <div className="mt-4 rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-900">
              {expandedCourse} roll numbers
            </p>
            <button
              type="button"
              onClick={() => setExpandedCourse(null)}
              className="text-xs font-semibold text-slate-500"
            >
              Close
            </button>
          </div>
          <div className="mt-3 max-h-48 overflow-y-auto">
            <ul className="grid grid-cols-2 gap-2 text-xs text-slate-700">
              {(studentsByCourse?.[expandedCourse] || []).map((student) => (
                <li
                  key={student}
                  className="rounded-md bg-white px-2 py-1 shadow-sm"
                >
                  {student}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
