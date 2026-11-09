"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useT } from "@/lib/i18n-context";
import { listProjects, PROJECTS_PAGE_SIZE, type Project } from "@/lib/projects";

export type ProjectValue = { id: number; name: string; is_test?: boolean };

/**
 * Searchable project picker (not a free-form field): type to filter, pick
 * from the list. Loads 20 at a time with "Show more" for long lists. Test
 * projects carry an "only for tests" label so they aren't picked by mistake.
 *
 * The parent owns the selection; this component only fetches and renders.
 */
export function ProjectCombobox({
  value,
  onChange,
  placeholder,
  disabled,
  invalid,
  autoFocus,
  testId,
}: {
  value: ProjectValue | null;
  onChange: (p: ProjectValue) => void;
  placeholder?: string;
  disabled?: boolean;
  /** Red outline — e.g. the user tried to submit without a project. */
  invalid?: boolean;
  autoFocus?: boolean;
  testId?: string;
}) {
  const { t } = useT();
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Project[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const tokenRef = useRef(0);

  const load = useCallback(
    async (q: string, p: number) => {
      const token = ++tokenRef.current;
      setLoading(true);
      setError(null);
      try {
        const r = await listProjects({ q, page: p, pageSize: PROJECTS_PAGE_SIZE });
        if (token !== tokenRef.current) return; // a newer search won
        setItems((cur) => (p === 1 ? r.items : [...cur, ...r.items]));
        setTotal(r.total);
        setPage(p);
      } catch (e) {
        if (token !== tokenRef.current) return;
        setError(e instanceof Error ? e.message : t("projects.loadFailed"));
      } finally {
        if (token === tokenRef.current) setLoading(false);
      }
    },
    [t],
  );

  // First page when the popover opens; debounced refetch while typing.
  useEffect(() => {
    if (!open) return;
    const h = window.setTimeout(() => void load(query, 1), query ? 200 : 0);
    return () => window.clearTimeout(h);
  }, [open, query, load]);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  const inputValue = open ? query : value?.name ?? "";

  return (
    <div ref={wrapRef} className="relative" data-testid={testId}>
      <input
        type="text"
        value={inputValue}
        placeholder={placeholder ?? t("projects.pickPlaceholder")}
        disabled={disabled}
        autoFocus={autoFocus}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          if (!open) setOpen(true);
          setQuery(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
        }}
        className={
          "block w-full rounded-md border bg-white px-3 py-2 text-sm dark:bg-neutral-900 dark:text-neutral-100 " +
          (invalid
            ? "border-red-500 focus:border-red-500 focus:outline-none focus:ring-1 focus:ring-red-500"
            : "border-neutral-300 focus:border-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-500 dark:border-neutral-700")
        }
      />
      {!open && value?.is_test && (
        <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
          {t("projects.testLabel")}
        </span>
      )}
      {open && (
        <div className="absolute z-40 mt-1 max-h-72 w-full overflow-auto rounded-md border border-neutral-300 bg-white py-1 text-sm shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          {error && <div className="px-3 py-2 text-xs text-red-700 dark:text-red-300">{error}</div>}
          {!error && items.length === 0 && (
            <div className="px-3 py-2 text-xs text-neutral-500 dark:text-neutral-400">
              {loading
                ? t("common.loading")
                : query.trim()
                ? t("projects.noMatches", { q: query.trim() })
                : t("projects.noneYet")}
            </div>
          )}
          {!error &&
            items.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  onChange({ id: p.id, name: p.name, is_test: p.is_test });
                  setOpen(false);
                  setQuery("");
                }}
                className={
                  "flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left hover:bg-neutral-100 dark:hover:bg-neutral-800" +
                  (value?.id === p.id ? " bg-neutral-100 font-medium dark:bg-neutral-800" : "")
                }
              >
                <span className="truncate">{p.name}</span>
                {p.is_test && (
                  <span className="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
                    {t("projects.testLabel")}
                  </span>
                )}
              </button>
            ))}
          {!error && items.length < total && (
            <button
              type="button"
              disabled={loading}
              onClick={() => void load(query, page + 1)}
              className="w-full border-t border-neutral-200 px-3 py-1.5 text-left text-xs font-medium text-neutral-600 hover:bg-neutral-50 disabled:opacity-60 dark:border-neutral-800 dark:text-neutral-300 dark:hover:bg-neutral-800"
            >
              {loading ? t("common.loading") : t("projects.showMore", { shown: items.length, total })}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
