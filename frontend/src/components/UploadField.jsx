import { useRef, useState } from "react";

export default function UploadField({ id, label, accept, file, onFileSelect }) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (files) => {
    const selected = files && files[0] ? files[0] : null;
    onFileSelect(selected);
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    handleFiles(event.dataTransfer.files);
  };

  const openFilePicker = () => {
    if (inputRef.current) {
      inputRef.current.click();
    }
  };

  return (
    <div className="w-full">
      <label htmlFor={id} className="block text-sm font-semibold text-slate-800">
        {label}
      </label>
      <div
        className={
          "mt-2 flex min-h-[120px] cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-6 text-center transition " +
          (isDragging
            ? "border-amber-400 bg-amber-50"
            : "border-slate-300 bg-white hover:border-slate-400")
        }
        onClick={openFilePicker}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            openFilePicker();
          }
        }}
        aria-label={`Upload ${label}`}
      >
        <input
          id={id}
          ref={inputRef}
          type="file"
          accept={accept}
          className="hidden"
          onChange={(event) => handleFiles(event.target.files)}
        />
        <p className="text-sm font-medium text-slate-700">
          Drag and drop a file here, or click to browse
        </p>
        <p className="mt-2 text-xs text-slate-500">CSV only</p>
        <p className="mt-3 text-sm text-slate-900">
          {file ? file.name : "No file selected"}
        </p>
      </div>
    </div>
  );
}
