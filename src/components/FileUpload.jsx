import UploadField from "./UploadField";
import DataPreview from "./DataPreview";

export default function FileUpload({
  id,
  label,
  accept,
  fileState,
  onFileSelect,
}) {
  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
      <UploadField
        id={id}
        label={label}
        accept={accept}
        file={fileState.file}
        onFileSelect={onFileSelect}
      />
      <DataPreview meta={fileState.meta} />
    </div>
  );
}
