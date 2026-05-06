import { useEffect, useMemo, useState } from "react";
import CoursesBySlot from "./components/CoursesBySlot";
import DebugPanel from "./components/DebugPanel";
import FileUpload from "./components/FileUpload";
import GroupedSlotView from "./components/GroupedSlotView";
import ProcessingSteps from "./components/ProcessingSteps";
import RoomTable from "./components/RoomTable";
import StatusBanner from "./components/StatusBanner";
import StudentsTable from "./components/StudentsTable";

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
    dummy: false,
    generate: false,
  });
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [steps, setSteps] = useState(resetSteps());
  const [singleCourseSlots, setSingleCourseSlots] = useState([]);
  const [showFullStudentList, setShowFullStudentList] = useState(false);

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

    try {
      const response = await fetch("/upload", {
        method: "POST",
        body: buildFormData(),
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Upload failed");
      }

      const payload = await response.json();
      setProcessedData(payload);
      setStatusMessage("Files processed successfully.");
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
    } catch (generateError) {
      setError(
        generateError instanceof Error ? generateError.message : "Failed to generate seating plans."
      );
    } finally {
      setLoading((prev) => ({ ...prev, generate: false }));
    }
  };

  const handleLoadDummy = async () => {
    setError("");
    setStatusMessage("");
    setLoading((prev) => ({ ...prev, dummy: true }));
    try {
      const response = await fetch("/dummy", { method: "GET" });
      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || "Failed to load dummy data");
      }
      const payload = await response.json();
      setProcessedData(payload);
      setStatusMessage("Dummy data loaded.");
    } catch (dummyError) {
      setError(dummyError instanceof Error ? dummyError.message : "Dummy data failed.");
    } finally {
      setLoading((prev) => ({ ...prev, dummy: false }));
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
              label="Timetable CSV"
              accept=".csv"
              fileState={uploadedFiles.timetable}
              onFileSelect={handleFileSelect("timetable")}
            />
            <FileUpload
              id="students"
              label="Student List CSV"
              accept=".csv"
              fileState={uploadedFiles.students}
              onFileSelect={handleFileSelect("students")}
            />
            <FileUpload
              id="rooms"
              label="Room Configuration CSV"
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
                {loading.upload ? "Processing..." : "Process Data"}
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
                onClick={handleLoadDummy}
                disabled={loading.dummy}
                className={
                  "inline-flex items-center justify-center rounded-full px-6 py-3 text-sm font-semibold transition " +
                  (loading.dummy
                    ? "cursor-not-allowed bg-slate-200 text-slate-500"
                    : "bg-white text-slate-900 ring-1 ring-slate-200 hover:bg-slate-50")
                }
              >
                {loading.dummy ? "Loading..." : "Load Dummy Data"}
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
          <section className="mt-10 grid gap-8">
            <CoursesBySlot
              coursesBySlot={processedData.courses_by_slot}
              studentsByCourse={processedData.students_by_course}
              singleCourseSlots={singleCourseSlots}
            />
            <StudentsTable studentsByCourse={processedData.students_by_course} />
            <RoomTable rooms={processedData.rooms} />
          </section>
        )}

        <section className="mt-10 grid gap-6">
          <div className="flex items-center justify-between rounded-3xl bg-white/90 px-6 py-4 shadow-xl">
            <div>
              <p className="text-lg font-semibold text-slate-900">Grouped Output</p>
              <p className="text-sm text-slate-500">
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
          <GroupedSlotView slotData={groupedData || {}} showFullStudentList={showFullStudentList} />
        </section>

        <section className="mt-10">
          <DebugPanel
            coursesBySlot={processedData?.courses_by_slot}
            studentsByCourse={processedData?.students_by_course}
            slotData={groupedData}
          />
        </section>
      </div>
    </div>
  );
}
