"use client";

import { FormEvent, useState } from "react";

import { Modal } from "@/components/Modal";
import { ProjectField } from "@/components/ProjectField";
import type { ProjectValue } from "@/components/ProjectCombobox";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n-context";
import { createTable } from "@/lib/library";
import type { BulkTable } from "@/lib/types";

/** "New table": a name and a project — both required. */
export function NewTableModal({
  folderId,
  onClose,
  onCreated,
}: {
  folderId: number | null;
  onClose: () => void;
  onCreated: (table: BulkTable) => void;
}) {
  const { t } = useT();
  const [name, setName] = useState("");
  const [project, setProject] = useState<ProjectValue | null>(null);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setTried(true);
    if (!name.trim() || !project || busy) return;
    setBusy(true);
    setError(null);
    try {
      const table = await createTable({
        name: name.trim(),
        folder_id: folderId,
        project_id: project.id,
      });
      onCreated(table);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("users.saveFailed"));
      setBusy(false);
    }
  }

  return (
    <Modal onClose={onClose} size="max-w-md">
      <form onSubmit={onSubmit} className="space-y-4" data-testid="new-table-modal">
        <h2 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
          {t("library.newTableTitle")}
        </h2>
        <label className="block text-sm font-medium text-neutral-700 dark:text-neutral-300">
          {t("csvImport.tableName")}
          <input
            autoFocus
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
            className="mt-1 block w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            data-testid="new-table-name"
          />
        </label>
        <ProjectField value={project} onChange={setProject} showError={tried} />
        {error && (
          <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-neutral-300 px-4 py-2 text-sm font-medium text-neutral-700 hover:bg-neutral-50 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
          >
            {t("common.cancel")}
          </button>
          <button
            type="submit"
            disabled={busy}
            className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-800 disabled:opacity-60 dark:bg-neutral-100 dark:text-neutral-900"
            data-testid="new-table-create"
          >
            {busy ? t("common.saving") : t("common.create")}
          </button>
        </div>
      </form>
    </Modal>
  );
}
