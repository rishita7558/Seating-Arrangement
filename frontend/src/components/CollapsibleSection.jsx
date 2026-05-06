import { useState } from "react";

export default function CollapsibleSection({ title, defaultOpen = false, children }) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  const toggle = () => {
    setIsOpen((prev) => !prev);
  };

  return (
    <section className="rounded-xl bg-white/90 p-5 shadow">
      <div
        className="flex cursor-pointer items-center justify-between gap-4"
        onClick={toggle}
        role="button"
        tabIndex={0}
        aria-expanded={isOpen}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            toggle();
          }
        }}
      >
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        <span className="text-lg text-slate-500">{isOpen ? "▼" : "▶"}</span>
      </div>
      <div
        className={
          "overflow-hidden transition-all duration-300 ease-out " +
          (isOpen ? "max-h-[2000px] opacity-100" : "max-h-0 opacity-0")
        }
      >
        <div className="pt-4">{children}</div>
      </div>
    </section>
  );
}
