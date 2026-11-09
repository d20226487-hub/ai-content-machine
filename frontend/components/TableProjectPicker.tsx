"use client";

import { useEffect, useRef, useState } from "react";

import { ProjectCombobox, type ProjectValue } from "@/components/ProjectCombobox";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n-context";
import { renameTable } from "@/lib/library";

/**
 * The table's project, shown as a chip on the table page's info line. Click
 * to change it (searchable dropdown in a small popover). Tables from before
 * projects existed show an amber "Set project" chip instead.
 */
export function TableProjectPicker({
  tableId,
  project,
  onChanged,
}: {
  tableId: number;
  project: ProjectValue | null;
  onChanged: (p: ProjectValue) => void;
}) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wrapRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  async function pick(p: ProjectValue) {
    if (p.id === project?.id) {
      setOpen(false);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await renameTable(tableId, { project_id: p.id });
      onChanged(p);
      setOpen(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("users.saveFailed"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <span ref={wrapRef} className="relative inline-flex items-center" data-testid="table-project">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title={t("projects.changeTitle")}
        className={
          "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium transition-colors " +
          (project
            ? "border-neutral-300 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
            : "border-amber-400 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-300")
        }
      >
        {project ? project.name : t("projects.setProject")}
        {project?.is_test && (
          <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
            {t("projects.testLabel")}
          </span>
        )}
        <span aria-hidden className="text-[9px] opacity-60">▼</span>
      </button>
      {open && (
        <div className="absolute left-0 top-full z-40 mt-1 w-72 rounded-md border border-neutral-200 bg-white p-2 shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          <ProjectCombobox value={project} onChange={(p) => void pick(p)} disabled={saving} autoFocus />
          {error && <p className="mt-1 text-xs text-red-600 dark:text-red-400">{error}</p>}
        </div>
      )}
    </span>
  );
}
