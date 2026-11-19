"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n-context";
import {
  bulkCreateProjects,
  createProject,
  deleteProject,
  listProjects,
  PROJECTS_PAGE_SIZE,
  renameProject,
  type Project,
  type ProjectBulkResult,
} from "@/lib/projects";

/**
 * Settings → Projects (admins and SEO managers). Add a project by name,
 * rename it inline, delete it. Search + 20 per page. Deleting a project
 * leaves its tables in place, without a project — the confirmation says how
 * many.
 */
export function ProjectsCard() {
  const { t } = useT();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ items: Project[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [adding, setAdding] = useState(false);
  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  // Bulk paste: one project per line.
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkText, setBulkText] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkResult, setBulkResult] = useState<ProjectBulkResult | null>(null);
  // 409 = the name is taken; everything else shows the server's message.
  const saveError = (err: unknown) =>
    err instanceof ApiError
      ? err.status === 409
        ? t("projects.duplicate")
        : err.message
      : t("users.saveFailed");

  const reload = useCallback(
    async (query: string, p: number) => {
      try {
        const r = await listProjects({ q: query, page: p });
        // Deleting the last item of the last page leaves it empty — step back.
        if (r.items.length === 0 && p > 1) {
          setPage(p - 1);
          return;
        }
        setData({ items: r.items, total: r.total });
        setError(null);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : t("projects.loadFailed"));
      }
    },
    [t],
  );

  useEffect(() => {
    const h = window.setTimeout(() => void reload(q, page), q ? 200 : 0);
    return () => window.clearTimeout(h);
  }, [q, page, reload]);

  async function onAdd(e: React.FormEvent) {
    e.preventDefault();
    const name = newName.trim();
    if (!name || adding) return;
    setAdding(true);
    setError(null);
    try {
      await createProject(name);
      setNewName("");
      setQ("");
      setPage(1);
      await reload("", 1);
    } catch (err) {
      setError(saveError(err));
    } finally {
      setAdding(false);
    }
  }

  async function onBulkAdd() {
    if (!bulkText.trim() || bulkBusy) return;
    setBulkBusy(true);
    setError(null);
    setBulkResult(null);
    try {
      const r = await bulkCreateProjects(bulkText);
      setBulkResult(r);
      setBulkText("");
      setQ("");
      setPage(1);
      await reload("", 1);
    } catch (err) {
      setError(saveError(err));
    } finally {
      setBulkBusy(false);
    }
  }

  async function onRename(p: Project) {
    const name = editName.trim();
    if (!name || name === p.name) {
      setEditId(null);
      return;
    }
    setBusyId(p.id);
    setError(null);
    try {
      await renameProject(p.id, name);
      setEditId(null);
      await reload(q, page);
    } catch (err) {
      setError(saveError(err));
    } finally {
      setBusyId(null);
    }
  }

  async function onDelete(p: Project) {
    const msg =
      p.table_count > 0
        ? t("projects.confirmDeleteWithTables", { name: p.name, n: p.table_count })
        : t("projects.confirmDelete", { name: p.name });
    if (!window.confirm(msg)) return;
    setBusyId(p.id);
    setError(null);
    try {
      await deleteProject(p.id);
      await reload(q, page);
    } catch (err) {
      setError(saveError(err));
    } finally {
      setBusyId(null);
    }
  }

  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PROJECTS_PAGE_SIZE));
  const inputCls =
    "block w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100";

  return (
    <div className="rounded-lg border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900" data-testid="projects-card">
      <h2 className="text-base font-semibold text-neutral-900 dark:text-neutral-100">
        {t("projects.title")}
      </h2>
      <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">{t("projects.subtitle")}</p>

      <form onSubmit={onAdd} className="mt-4 flex max-w-xl flex-wrap gap-2">
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder={t("projects.newPlaceholder")}
          maxLength={200}
          className={inputCls + " min-w-[12rem] flex-1 basis-48"}
          data-testid="project-new-name"
          onPaste={(e) => {
            // Pasting a multi-line list into the one-name field would glue
            // the names together — route it to the list box instead.
            const text = e.clipboardData.getData("text");
            if (!/\r?\n/.test(text.trim())) return;
            e.preventDefault();
            setBulkOpen(true);
            setBulkResult(null);
            setBulkText((cur) => (cur.trim() ? `${cur.replace(/\s+$/, "")}\n${text}` : text));
          }}
        />
        <button
          type="submit"
          disabled={adding || !newName.trim()}
          className="shrink-0 rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-800 disabled:opacity-60 dark:bg-neutral-100 dark:text-neutral-900"
          data-testid="project-add"
        >
          {adding ? t("common.saving") : t("projects.add")}
        </button>
        <button
          type="button"
          onClick={() => {
            setBulkOpen((v) => !v);
            setBulkResult(null);
          }}
          aria-expanded={bulkOpen}
          className={
            "inline-flex shrink-0 items-center gap-1.5 rounded-md border px-3 py-2 text-sm font-medium transition-colors " +
            (bulkOpen
              ? "border-neutral-900 bg-neutral-100 text-neutral-900 dark:border-neutral-100 dark:bg-neutral-800 dark:text-neutral-100"
              : "border-neutral-300 text-neutral-700 hover:bg-neutral-100 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800")
          }
          data-testid="project-bulk-toggle"
        >
          <svg aria-hidden viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.5">
            <rect x="3" y="2.5" width="10" height="12" rx="1.5" />
            <path d="M6 2.5V1.5h4v1M5.5 6.5h5M5.5 9h5M5.5 11.5h3" strokeLinecap="round" />
          </svg>
          {t("projects.bulkShow")}
        </button>
      </form>
      {bulkOpen && (
        <div className="mt-2 max-w-xl">
          <textarea
            rows={6}
            value={bulkText}
            onChange={(e) => setBulkText(e.target.value)}
            placeholder={t("projects.bulkPlaceholder")}
            spellCheck={false}
            className="block w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-500 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100"
            data-testid="project-bulk-text"
          />
          <div className="mt-2 flex items-center gap-3">
            <button
              type="button"
              onClick={() => void onBulkAdd()}
              disabled={bulkBusy || !bulkText.trim()}
              className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-800 disabled:opacity-60 dark:bg-neutral-100 dark:text-neutral-900"
              data-testid="project-bulk-add"
            >
              {bulkBusy ? t("common.saving") : t("projects.bulkAdd")}
            </button>
            <span className="text-xs text-neutral-500 dark:text-neutral-400">
              {t("projects.bulkHint")}
            </span>
          </div>
          {bulkResult && (
            <div
              className="mt-2 rounded-md border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm dark:border-neutral-700 dark:bg-neutral-800/50"
              data-testid="project-bulk-result"
            >
              <p className="font-medium text-neutral-800 dark:text-neutral-200">
                {t("projects.bulkSummary", {
                  created: bulkResult.created,
                  skipped: bulkResult.skipped.length,
                })}
              </p>
              {bulkResult.skipped.length > 0 && (
                <ul className="mt-1 max-h-32 space-y-0.5 overflow-auto text-xs text-neutral-600 dark:text-neutral-400">
                  {bulkResult.skipped.map((s) => (
                    <li key={s.line}>
                      <span className="font-mono">{t("addDomain.lineNo", { n: s.line })}</span>{" "}
                      {s.name} — {t(`projects.skip.${s.reason}` as never)}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <input
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
          placeholder={t("projects.searchPlaceholder")}
          className={inputCls + " max-w-xs"}
        />
        <span className="text-xs text-neutral-500 dark:text-neutral-400">
          {t("projects.count", { n: total })}
        </span>
      </div>

      {error && (
        <p className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </p>
      )}

      <div className="mt-3 overflow-hidden rounded-md border border-neutral-200 dark:border-neutral-800">
        <table className="w-full text-sm">
          <thead className="bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500 dark:bg-neutral-800/50 dark:text-neutral-400">
            <tr>
              <th className="px-3 py-2 font-medium">{t("projects.colName")}</th>
              <th className="w-28 px-3 py-2 text-right font-medium">{t("projects.colTables")}</th>
              <th className="w-48 px-3 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-neutral-200 dark:divide-neutral-800">
            {data?.items.map((p) => (
              <tr key={p.id} data-testid={`project-row-${p.id}`}>
                <td className="px-3 py-2">
                  {editId === p.id ? (
                    <input
                      autoFocus
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void onRename(p);
                        if (e.key === "Escape") setEditId(null);
                      }}
                      maxLength={200}
                      className={inputCls + " py-1"}
                    />
                  ) : (
                    <span className="inline-flex items-center gap-2 text-neutral-900 dark:text-neutral-100">
                      {p.name}
                      {p.is_test && (
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
                          {t("projects.testLabel")}
                        </span>
                      )}
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-neutral-600 dark:text-neutral-300">
                  {p.table_count}
                </td>
                <td className="px-3 py-2 text-right text-xs">
                  {editId === p.id ? (
                    <span className="inline-flex gap-3">
                      <button type="button" disabled={busyId === p.id} onClick={() => void onRename(p)} className="font-medium text-neutral-900 hover:underline dark:text-neutral-100">
                        {t("common.save")}
                      </button>
                      <button type="button" onClick={() => setEditId(null)} className="text-neutral-500 hover:underline">
                        {t("common.cancel")}
                      </button>
                    </span>
                  ) : (
                    <span className="inline-flex gap-3">
                      <button
                        type="button"
                        onClick={() => {
                          setEditId(p.id);
                          setEditName(p.name);
                        }}
                        className="font-medium text-neutral-700 hover:underline dark:text-neutral-300"
                      >
                        {t("common.rename")}
                      </button>
                      <button
                        type="button"
                        disabled={busyId === p.id}
                        onClick={() => void onDelete(p)}
                        className="font-medium text-red-600 hover:underline disabled:opacity-60 dark:text-red-400"
                      >
                        {t("common.delete")}
                      </button>
                    </span>
                  )}
                </td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <td colSpan={3} className="px-3 py-6 text-center text-sm text-neutral-500 dark:text-neutral-400">
                  {q.trim() ? t("projects.noMatches", { q: q.trim() }) : t("projects.noneYet")}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {pages > 1 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-xs">
          <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded border border-neutral-300 px-2 py-1 disabled:opacity-40 dark:border-neutral-700">
            ‹
          </button>
          <span className="text-neutral-600 dark:text-neutral-300">{t("projects.pageOf", { page, pages })}</span>
          <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)} className="rounded border border-neutral-300 px-2 py-1 disabled:opacity-40 dark:border-neutral-700">
            ›
          </button>
        </div>
      )}
    </div>
  );
}
