import { useEffect, useMemo, useState } from "react";
import CoursesBySlot from "./components/CoursesBySlot";
import FileUpload from "./components/FileUpload";
import GroupedSlotView from "./components/GroupedSlotView";
import ProcessingSteps from "./components/ProcessingSteps";
import RoomTable from "./components/RoomTable";
import StatusBanner from "./components/StatusBanner";
import StudentsTable from "./components/StudentsTable";
import CollapsibleSection from "./components/CollapsibleSection";

const expectedHeaders = {
  timetable: [
    ["course_code", "course_name", "date", "slot"],
    ["Course Code", "Course Name", "Date", "Slot (FN/AN)"],
  ],
  students: [
    ["roll_number", "course_code"],
    ["Roll Number", "Registered Course"],
  ],
  rooms: [
    ["room_number", "columns", "rows", "students_per_bench", "capacity"],
    ["Room", "Seating Capacity", "Structure"],
  ],
};

const initialFiles = {
  timetable: { file: null, meta: null },
  students: { file: null, meta: null },
  rooms: { file: null, meta: null },
};

const initialSteps = [
  { label: "Uploading files", status: "pending" },
  { label: "Parsing data", status: "pending" },
  { label: "Validating data", status: "pending" },
  { label: "Building structures", status: "pending" },
];

const updateStepStatus = (steps, index, status) =>
  steps.map((step, idx) => (idx === index ? { ...step, status } : step));

const resetSteps = () => initialSteps.map((step) => ({ ...step }));

async function parseCsvFile(file, headers) {
  const text = await file.text();
  const lines = text.split(/\r?\n/).filter((line) => line.trim().length > 0);
  const headerRow = lines[0] || "";
  const parsedHeaders = headerRow.split(",").map((header) => header.trim());
  const rowCount = Math.max(lines.length - 1, 0);
  const previewRows = lines.slice(1, 6).map((line) =>
    line.split(",").map((cell) => cell.trim())
  );

  const headerOptions = Array.isArray(headers[0]) ? headers : [headers];
  const isValid = headerOptions.some(
    (option) =>
      parsedHeaders.length === option.length &&
      option.every((header, index) => header === parsedHeaders[index])
  );

  return {
    fileName: file.name,
    rowCount,
    headers: parsedHeaders.length > 0 ? parsedHeaders : headers,
    previewRows,
    isValid,
    validationMessage: isValid
      ? ""
      : `Expected headers: ${headerOptions
          .map((option) => option.join(", "))
          .join(" | ")}`,
  };
}

export default function App() {
  const [uploadedFiles, setUploadedFiles] = useState(initialFiles);
  const [processedData, setProcessedData] = useState(null);
  const [groupedData, setGroupedData] = useState(null);
  const [loading, setLoading] = useState({
    upload: false,
    group: false,
    generate: false,
  });
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [steps, setSteps] = useState(resetSteps());
  const [singleCourseSlots, setSingleCourseSlots] = useState([]);
  const [showFullStudentList, setShowFullStudentList] = useState(false);
  const [outputFiles, setOutputFiles] = useState([]);
  const [outputLoading, setOutputLoading] = useState(false);
  const [outputError, setOutputError] = useState("");

  const isUploadReady = useMemo(
    () =>
      uploadedFiles.timetable.file &&
      uploadedFiles.students.file &&
      uploadedFiles.rooms.file,
    [uploadedFiles]
  );

  useEffect(() => {
    if (processedData) {
      setGroupedData(null);
      setSingleCourseSlots(processedData.single_course_slots || []);
    }
  }, [processedData]);

  const outputSummary = useMemo(() => {
    const byDate = {};
    let unseated = null;

    outputFiles.forEach((file) => {
      if (file.type === "unseated") {
        unseated = file;
        return;
      }

      const dateKey = file.date || "Unknown date";
      if (!byDate[dateKey]) {
        byDate[dateKey] = [];
      }
      byDate[dateKey].push(file);
    });

    Object.values(byDate).forEach((files) =>
      files.sort((a, b) => String(a.slot || "").localeCompare(String(b.slot || "")))
    );

    return { byDate, unseated };
  }, [outputFiles]);

  const loadOutputFiles = async () => {
    setOutputLoading(true);
    setOutputError("");
    try {
      const response = await fetch("/files");
      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Failed to load output files");
      }
      const payload = await response.json();
      setOutputFiles(Array.isArray(payload.files) ? payload.files : []);
    } catch (fetchError) {
      setOutputError(
        fetchError instanceof Error ? fetchError.message : "Failed to load output files."
      );
      setOutputFiles([]);
    } finally {
      setOutputLoading(false);
    }
  };

  useEffect(() => {
    loadOutputFiles();
  }, []);

  const handleFileSelect = (key) => async (file) => {
    if (!file) {
      setUploadedFiles((prev) => ({
        ...prev,
        [key]: { file: null, meta: null },
      }));
      return;
    }

    const meta = await parseCsvFile(file, expectedHeaders[key]);
    setUploadedFiles((prev) => ({
      ...prev,
      [key]: { file, meta },
    }));
  };

  const buildUploadFormData = () => {
    const formData = new FormData();
    formData.append("course_data", uploadedFiles.timetable.file);
    formData.append("student_data", uploadedFiles.students.file);
    formData.append("classroom_data", uploadedFiles.rooms.file);
    return formData;
  };

  const buildFormData = () => {
    const formData = new FormData();
    formData.append("timetable", uploadedFiles.timetable.file);
    formData.append("students", uploadedFiles.students.file);
    formData.append("rooms", uploadedFiles.rooms.file);
    return formData;
  };

  const handleSubmit = async () => {
    if (!isUploadReady) {
      setError("Please select all three CSV files before processing.");
      return;
    }

    setError("");
    setStatusMessage("");
    setProcessedData(null);
    setGroupedData(null);
    setSteps(updateStepStatus(resetSteps(), 0, "active"));
    setLoading((prev) => ({ ...prev, upload: true }));
    setStatusMessage("Saving files...");

    try {
      const response = await fetch("/upload", {
        method: "POST",
        body: buildUploadFormData(),
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Upload failed");
      }

      await response.json();
      setStatusMessage("Files saved successfully.");

      const processResponse = await fetch("/process", { method: "POST" });
      if (!processResponse.ok) {
        const errorText = await processResponse.text();
        throw new Error(errorText || "Processing failed");
      }

      const payload = await processResponse.json();
      setProcessedData(payload);
      setStatusMessage("Files processed successfully.");
      loadOutputFiles();
      setSteps((prevSteps) =>
        prevSteps.map((step, index) => ({
          ...step,
          status: index === 0 ? "done" : "done",
        }))
      );
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Processing failed.");
      setSteps((prevSteps) => updateStepStatus(prevSteps, 0, "error"));
    } finally {
      setLoading((prev) => ({ ...prev, upload: false }));
    }
  };

  const handleGenerateSlotData = async () => {
    if (!processedData) {
      setError("Process the CSV files before generating slot data.");
      return;
    }

    setError("");
    setLoading((prev) => ({ ...prev, group: true }));
    try {
      const response = await fetch("/group", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          courses_by_slot: processedData.courses_by_slot,
          students_by_course: processedData.students_by_course,
        }),
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Failed to generate slot data");
      }

      const payload = await response.json();
      setGroupedData(payload.slot_data || {});
      setStatusMessage("Grouped data generated.");
    } catch (groupError) {
      setError(groupError instanceof Error ? groupError.message : "Slot data failed.");
    } finally {
      setLoading((prev) => ({ ...prev, group: false }));
    }
  };

  const handleGenerateSeatingPlans = async () => {
    if (!isUploadReady) {
      setError("Please select all three CSV files before generating seating plans.");
      return;
    }

    setError("");
    setStatusMessage("");
    setLoading((prev) => ({ ...prev, generate: true }));
    try {
      const response = await fetch("/generate", {
        method: "POST",
        body: buildFormData(),
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Failed to generate seating plans");
      }

      const payload = await response.json();
      const count = Array.isArray(payload?.excel_files) ? payload.excel_files.length : 0;
      setStatusMessage(
        `Generated ${count} Excel file(s) in the output folder: ${payload?.output_dir || "output"}`
      );
      loadOutputFiles();
    } catch (generateError) {
      setError(
        generateError instanceof Error ? generateError.message : "Failed to generate seating plans."
      );
    } finally {
      setLoading((prev) => ({ ...prev, generate: false }));
    }
  };


  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_top,_#fff7ed,_#f8fafc_60%,_#e2e8f0_100%)] px-6 py-12 text-slate-900">
      <div className="mx-auto max-w-6xl">
        <header className="rounded-3xl bg-white/70 px-6 py-8 shadow-[0_25px_50px_-30px_rgba(15,23,42,0.3)] backdrop-blur">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Seating Arrangement System
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Upload your CSV files to generate seating arrangements.
          </p>
        </header>

        <section className="mt-8 grid gap-6 rounded-3xl bg-white/90 p-6 shadow-xl">
          <div className="grid gap-6 lg:grid-cols-3">
            <FileUpload
              id="timetable"
              label="Upload Course Data"
              accept=".csv"
              fileState={uploadedFiles.timetable}
              onFileSelect={handleFileSelect("timetable")}
            />
            <FileUpload
              id="students"
              label="Upload Student Data"
              accept=".csv"
              fileState={uploadedFiles.students}
              onFileSelect={handleFileSelect("students")}
            />
            <FileUpload
              id="rooms"
              label="Upload Classroom Data"
              accept=".csv"
              fileState={uploadedFiles.rooms}
              onFileSelect={handleFileSelect("rooms")}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={handleSubmit}
                disabled={loading.upload}
                className={
                  "inline-flex items-center justify-center rounded-full px-6 py-3 text-sm font-semibold transition " +
                  (loading.upload
                    ? "cursor-not-allowed bg-slate-200 text-slate-500"
                    : "bg-slate-900 text-white hover:bg-slate-800")
                }
              >
                {loading.upload ? "Saving files..." : "Save Files"}
              </button>
              <button
                type="button"
                onClick={handleGenerateSlotData}
                disabled={loading.group}
                className={
                  "inline-flex items-center justify-center rounded-full px-6 py-3 text-sm font-semibold transition " +
                  (loading.group
                    ? "cursor-not-allowed bg-slate-200 text-slate-500"
                    : "bg-amber-500 text-slate-900 hover:bg-amber-400")
                }
              >
                {loading.group ? "Generating..." : "Generate Grouped Data"}
              </button>
              <button
                type="button"
                onClick={handleGenerateSeatingPlans}
                disabled={loading.generate}
                className={
                  "inline-flex items-center justify-center rounded-full px-6 py-3 text-sm font-semibold transition " +
                  (loading.generate
                    ? "cursor-not-allowed bg-slate-200 text-slate-500"
                    : "bg-emerald-600 text-white hover:bg-emerald-500")
                }
              >
                {loading.generate ? "Generating plans..." : "Generate Seating Plans (ZIP)"}
              </button>
            </div>
            <ProcessingSteps steps={steps} />
          </div>

          {error && <StatusBanner status="error" message={error} />}
          {statusMessage && <StatusBanner status="success" message={statusMessage} />}
        </section>

        {processedData && (
          <section className="mt-10 grid gap-6">
            <CollapsibleSection title="Courses by Slot" defaultOpen={false}>
              <CoursesBySlot
                coursesBySlot={processedData.courses_by_slot}
                studentsByCourse={processedData.students_by_course}
                singleCourseSlots={singleCourseSlots}
              />
            </CollapsibleSection>
            <CollapsibleSection title="Students by Course" defaultOpen={false}>
              <StudentsTable studentsByCourse={processedData.students_by_course} />
            </CollapsibleSection>
            <CollapsibleSection title="Rooms Summary" defaultOpen={false}>
              <RoomTable rooms={processedData.rooms} />
            </CollapsibleSection>
          </section>
        )}

        <section className="mt-10 grid gap-6">
          <CollapsibleSection title="Output Files" defaultOpen={false}>
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-5 py-4">
              <div>
                <p className="text-sm font-semibold text-slate-900">Download all files</p>
                <p className="text-xs text-slate-500">
                  View and download the generated Excel files.
                </p>
              </div>
              <a
                href="/download-zip"
                className="inline-flex items-center justify-center rounded-full bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800"
              >
                Download All Files (ZIP)
              </a>
            </div>

            {outputLoading && (
              <div className="mt-4 rounded-2xl border border-slate-200 bg-white px-6 py-4 text-sm text-slate-600">
                Loading output files...
              </div>
            )}

            {outputError && (
              <div className="mt-4">
                <StatusBanner status="error" message={outputError} />
              </div>
            )}

            {!outputLoading && !outputError && outputFiles.length === 0 && (
              <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-8 text-center text-sm text-slate-500">
                No output files generated yet.
              </div>
            )}

            {Object.entries(outputSummary.byDate).map(([date, files]) => (
              <div key={date} className="mt-4 rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-slate-900">{date}</h3>
                </div>
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  {files.map((file) => (
                    <div
                      key={file.name}
                      className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-slate-50/60 p-4"
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <p className="text-sm font-semibold text-slate-900">{file.name}</p>
                          <p className="text-xs text-slate-500">Slot file</p>
                        </div>
                        <span
                          className={
                            "rounded-full px-3 py-1 text-xs font-semibold " +
                            (file.slot === "FN"
                              ? "bg-blue-100 text-blue-700"
                              : file.slot === "AN"
                                ? "bg-emerald-100 text-emerald-700"
                                : "bg-slate-200 text-slate-600")
                          }
                        >
                          {file.slot || "N/A"}
                        </span>
                      </div>
                      <div className="flex gap-3">
                        <a
                          href={file.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex flex-1 items-center justify-center rounded-full bg-white px-4 py-2 text-xs font-semibold text-slate-700 ring-1 ring-slate-200 transition hover:bg-slate-50"
                        >
                          View
                        </a>
                        <a
                          href={file.url}
                          download
                          className="inline-flex flex-1 items-center justify-center rounded-full bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
                        >
                          Download
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}

            {outputSummary.unseated && (
              <div className="mt-4 rounded-3xl border border-red-200 bg-red-50/60 p-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <p className="text-base font-semibold text-red-700">Unseated Students</p>
                    <p className="text-xs text-red-600">{outputSummary.unseated.name}</p>
                  </div>
                  <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-semibold text-red-700">
                    Unseated
                  </span>
                </div>
                <div className="mt-4 flex gap-3">
                  <a
                    href={outputSummary.unseated.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex flex-1 items-center justify-center rounded-full bg-white px-4 py-2 text-xs font-semibold text-red-700 ring-1 ring-red-200 transition hover:bg-red-50"
                  >
                    View
                  </a>
                  <a
                    href={outputSummary.unseated.url}
                    download
                    className="inline-flex flex-1 items-center justify-center rounded-full bg-red-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-red-500"
                  >
                    Download
                  </a>
                </div>
              </div>
            )}
          </CollapsibleSection>
        </section>

        <section className="mt-10 grid gap-6">
          <CollapsibleSection title="Grouped Data" defaultOpen={false}>
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-5 py-4">
              <div>
                <p className="text-sm font-semibold text-slate-900">Grouped Output</p>
                <p className="text-xs text-slate-500">
                  Toggle full student lists for grouped data.
                </p>
              </div>
              <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={showFullStudentList}
                  onChange={(event) => setShowFullStudentList(event.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-amber-500"
                />
                Show Full Student List
              </label>
            </div>
            <div className="mt-4">
              <GroupedSlotView
                slotData={groupedData || {}}
                showFullStudentList={showFullStudentList}
              />
            </div>
          </CollapsibleSection>
        </section>

      </div>
    </div>
  );
}
