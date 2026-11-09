"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  BulkTableGrid,
  DEFAULT_PAGE_SIZE,
  PAGE_SIZE_STORAGE_KEY,
  readPageSize,
  type PageSize,
} from "@/components/BulkTableGrid";
import { BulkTableTools } from "@/components/BulkTableTools";
import { ErrorPanel } from "@/components/ErrorPanel";
import { GdocsSlugAuditPanel } from "@/components/GdocsSlugAuditPanel";
import { TableCostPanel } from "@/components/TableCostPanel";
import { TableProjectPicker } from "@/components/TableProjectPicker";
import { GdocsStructurePanel } from "@/components/GdocsStructurePanel";
import { UpdateTableModal } from "@/components/UpdateTableModal";
import { useAuth } from "@/lib/auth-context";
import { useT } from "@/lib/i18n-context";
import {
  deleteTable,
  duplicateTable,
  getTable,
  renameTable,
} from "@/lib/library";
import {
  createExportJob,
  downloadExportJob,
  getExportJob,
  type CsvExportStatus,
} from "@/lib/csvExport";
import type { BulkTable } from "@/lib/types";

export default function LibraryTablePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { t } = useT();
  const { user } = useAuth();
  const id = Number(params.id);

  const [table, setTable] = useState<BulkTable | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState("");
  const [updateOpen, setUpdateOpen] = useState(false);

  const [saving, setSaving] = useState(false);
  const [lastSaved, setLastSaved] = useState<number | null>(null);
  // Background CSV export progress (null = idle). Drives the Export button label.
  const [exportState, setExportState] = useState<{
    status: CsvExportStatus;
    pct: number;
  } | null>(null);

  // ---- Server-side pagination state ----
  const [pageIndex, setPageIndex] = useState(0);
  const [pageSize, setPageSize] = useState<PageSize>(DEFAULT_PAGE_SIZE);
  const [loading, setLoading] = useState(false);
  // Refs so the polling / structural-mutation closures always reload the
  // page the user is currently on, without re-subscribing on every change.
  const pageIndexRef = useRef(0);
  const pageSizeRef = useRef<PageSize>(DEFAULT_PAGE_SIZE);
  pageIndexRef.current = pageIndex;
  pageSizeRef.current = pageSize;

  // Fetch one page. Clamps the requested page into range once we learn the
  // real total (e.g. after deleting the last row of the last page). `silent`
  // skips the loading overlay — used by the generation poll so the grid
  // doesn't flash a spinner every 1.5s.
  const reload = useCallback(
    async (
      targetPage: number = pageIndexRef.current,
      size: PageSize = pageSizeRef.current,
      opts: { silent?: boolean } = {},
    ): Promise<void> => {
      if (!Number.isFinite(id)) return;
      if (!opts.silent) setLoading(true);
      try {
        const fresh = await getTable(id, { page: targetPage + 1, page_size: size });
        const maxPage = Math.max(
          0,
          Math.ceil((fresh.total_row_count || 0) / size) - 1,
        );
        if (targetPage > maxPage && fresh.total_row_count > 0) {
          // Requested page fell off the end — refetch the last valid page.
          return await reload(maxPage, size, opts);
        }
        setTable(fresh);
        setPageIndex(targetPage);
        setPageSize(size);
      } catch (e) {
        console.error("[LibraryTable] load failed", e);
        setError(e);
      } finally {
        if (!opts.silent) setLoading(false);
      }
    },
    [id],
  );

  // Initial load: hydrate page size from localStorage, then fetch page 1.
  useEffect(() => {
    if (!Number.isFinite(id)) return;
    const size = readPageSize();
    pageSizeRef.current = size;
    setPageSize(size);
    void reload(0, size);
  }, [id, reload]);

  const onPageChange = useCallback(
    (index: number) => {
      void reload(index, pageSizeRef.current);
    },
    [reload],
  );

  const onPageSizeChange = useCallback(
    (size: PageSize) => {
      if (typeof window !== "undefined") {
        window.localStorage.setItem(PAGE_SIZE_STORAGE_KEY, String(size));
      }
      void reload(0, size);
    },
    [reload],
  );

  const reloadPage = useCallback(
    (opts: { silent?: boolean } = {}) =>
      reload(pageIndexRef.current, pageSizeRef.current, opts),
    [reload],
  );

  async function commitRename() {
    if (!table) return;
    const name = nameDraft.trim();
    setEditingName(false);
    if (!name || name === table.name) return;
    try {
      const updated = await renameTable(table.id, { name });
      setTable({ ...table, name: updated.name });
    } catch (e) {
      console.error("[LibraryTable] rename failed", e);
    }
  }

  async function onDuplicate() {
    if (!table) return;
    try {
      const dup = await duplicateTable(table.id);
      router.push(`/library/${dup.id}`);
    } catch (e) {
      console.error("[LibraryTable] duplicate failed", e);
    }
  }

  async function onDelete() {
    if (!table) return;
    if (!window.confirm(t("libraryTable.confirmDelete", { name: table.name }))) return;
    try {
      await deleteTable(table.id);
      router.replace("/library");
    } catch (e) {
      console.error("[LibraryTable] delete failed", e);
    }
  }

  // Export runs as a background job: the worker builds + gzips the CSV (no long
  // HTTP stream that would trip the proxy/CDN timeout on big tables), we poll
  // for progress, then download the prepared blob.
  async function onExport() {
    if (!table || exportState) return; // guard double-click while in flight
    setExportState({ status: "queued", pct: 0 });
    try {
      const job = await createExportJob(table.id);
      let cur = job;
      while (cur.status === "queued" || cur.status === "running") {
        const pct =
          cur.rows_total > 0
            ? Math.round((100 * cur.rows_done) / cur.rows_total)
            : 0;
        setExportState({ status: cur.status, pct });
        await new Promise((r) => setTimeout(r, 1500));
        cur = await getExportJob(job.id);
      }
      if (cur.status === "done") {
        setExportState({ status: "done", pct: 100 });
        await downloadExportJob(cur.id, cur.filename || `${table.name}.csv`);
      } else {
        alert(t("libraryTable.exportFailed", { error: cur.error ?? "" }));
      }
    } catch (e) {
      alert(
        e instanceof Error
          ? e.message
          : t("libraryTable.exportFailed", { error: "" }),
      );
    } finally {
      setExportState(null);
    }
  }

  if (error) {
    return (
      <main className="mx-auto max-w-5xl p-8">
        <Link
          href="/library"
          className="text-sm text-neutral-500 hover:underline dark:text-neutral-400"
        >
          {t("libraryTable.back")}
        </Link>
        <div className="mt-6">
          <ErrorPanel title={t("libraryTable.failedLoad")} error={error} />
        </div>
      </main>
    );
  }

  if (!table) {
    return (
      <main className="mx-auto max-w-5xl p-8 text-sm text-neutral-500 dark:text-neutral-400">
        {t("common.loading")}
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-7xl p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <Link
            href="/library"
            className="text-xs text-neutral-500 hover:underline dark:text-neutral-400"
          >
            {t("libraryTable.back")}
          </Link>
          <div className="mt-1 flex items-center gap-3">
            {editingName ? (
              <input
                type="text"
                autoFocus
                value={nameDraft}
                onChange={(e) => setNameDraft(e.target.value)}
                onBlur={commitRename}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void commitRename();
                  if (e.key === "Escape") setEditingName(false);
                }}
                className="block rounded-md border border-neutral-300 px-2 py-1 text-2xl font-semibold dark:border-neutral-700 dark:bg-neutral-900"
              />
            ) : (
              <h1
                onClick={() => {
                  setNameDraft(table.name);
                  setEditingName(true);
                }}
                className="cursor-pointer truncate text-2xl font-semibold text-neutral-900 hover:underline dark:text-neutral-100"
                title={t("libraryTable.clickToRename")}
              >
                {table.name}
              </h1>
            )}
            <SaveIndicator
              saving={saving}
              lastSaved={lastSaved}
              savingLabel={t("common.saving")}
              savedLabel={t("common.saved")}
              savedAtLabel={(time: string) => t("libraryTable.savedAt", { time })}
            />
          </div>
        </div>
        <div className="flex shrink-0 gap-2">
          <button
            onClick={onExport}
            disabled={exportState !== null}
            className="rounded-md border border-neutral-300 px-3 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50 disabled:opacity-60 dark:border-neutral-700 dark:text-neutral-300 dark:hover:bg-neutral-800"
          >
            {exportState === null
              ? t("libraryTable.exportCsv")
              : exportState.status === "done"
                ? t("libraryTable.exportDownloading")
                : exportState.status === "running" && exportState.pct > 0
                  ? t("libraryTable.exportPreparingPct", { pct: exportState.pct })
                  : t("libraryTable.exportPreparing")}
          </button>
          <button
            onClick={() => setUpdateOpen(true)}
            className="rounded-md border border-neutral-300 px-3 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50 dark:border-neutral-700 dark:text-neutral-300 dark:hover:bg-neutral-800"
          >
            {t("libraryTable.updateTable")}
          </button>
          <button
            onClick={onDuplicate}
            className="rounded-md border border-neutral-300 px-3 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50 dark:border-neutral-700 dark:text-neutral-300 dark:hover:bg-neutral-800"
          >
            {t("common.duplicate")}
          </button>
          {/* Owner or admin only (server rule) — shared tables stay editable. */}
          {(user?.role?.name === "admin" ||
            (user != null && table.created_by_id === user.id)) && (
            <button
              onClick={onDelete}
              className="rounded-md border border-neutral-300 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 dark:border-neutral-700 dark:text-red-400 dark:hover:bg-red-950/40"
            >
              {t("common.delete")}
            </button>
          )}
        </div>
      </div>

      <div className="mt-3 text-xs text-neutral-500 dark:text-neutral-400">
        {t("libraryTable.tableMeta", { cols: table.columns.length, rows: table.total_row_count })}
        {table.created_by_name && (
          <>
            {t("libraryTable.createdBy")}
            <span className="text-neutral-700 dark:text-neutral-300">
              {table.created_by_name}
            </span>
          </>
        )}
        <span className="mx-1.5">·</span>
        {t("projects.field")}:{" "}
        <TableProjectPicker
          tableId={table.id}
          project={
            table.project_id != null && table.project_name
              ? { id: table.project_id, name: table.project_name, is_test: table.project_is_test }
              : null
          }
          onChanged={(p) =>
            setTable({
              ...table,
              project_id: p.id,
              project_name: p.name,
              project_is_test: !!p.is_test,
            })
          }
        />
      </div>

      <TableCostPanel tableId={table.id} />

      <div className="mt-6">
        <BulkTableGrid
          table={table}
          totalRowCount={table.total_row_count}
          pageIndex={pageIndex}
          pageSize={pageSize}
          loading={loading}
          onTableChange={setTable}
          onPageChange={onPageChange}
          onPageSizeChange={onPageSizeChange}
          reloadPage={reloadPage}
          onSavingChange={(s, ts) => {
            setSaving(s);
            if (ts) setLastSaved(ts);
          }}
        />
      </div>

      <BulkTableTools tableId={table.id} />

      {updateOpen && (
        <UpdateTableModal
          tableId={table.id}
          columns={table.columns}
          onClose={() => setUpdateOpen(false)}
          onUpdated={() => reloadPage()}
        />
      )}

      {table.gdocs_structure && table.gdocs_structure.length > 0 && (
        <GdocsStructurePanel sites={table.gdocs_structure} />
      )}

      {table.gdocs_slug_audit && table.gdocs_slug_audit.length > 0 && (
        <GdocsSlugAuditPanel
          rows={table.gdocs_slug_audit}
          multiSite={(table.gdocs_structure?.length ?? 0) > 1}
        />
      )}
    </main>
  );
}

function SaveIndicator({
  saving,
  lastSaved,
  savingLabel,
  savedLabel,
  savedAtLabel,
}: {
  saving: boolean;
  lastSaved: number | null;
  savingLabel: string;
  savedLabel: string;
  savedAtLabel: (time: string) => string;
}) {
  if (saving) {
    return (
      <span className="text-xs text-neutral-500 dark:text-neutral-400">{savingLabel}</span>
    );
  }
  if (lastSaved) {
    const ago = Math.max(0, Math.round((Date.now() - lastSaved) / 1000));
    const label =
      ago < 5
        ? savedLabel
        : savedAtLabel(new Date(lastSaved).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
    return <span className="text-xs text-green-600 dark:text-green-400">{label}</span>;
  }
  return null;
}
