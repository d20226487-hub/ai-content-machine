"use client";

import { useMemo } from "react";

import { useT } from "@/lib/i18n-context";
import {
  FILMS_V2_COLUMNS,
  FILMS_V2_REQUIRED,
  filmsV2AutoMap,
  type PublishOperation,
} from "@/lib/publishBulk";
import type { BulkColumn } from "@/lib/types";

const OPERATIONS: readonly PublishOperation[] = ["create", "update", "upsert"];

/**
 * «Фильмы V2» settings for a bulk run: the operation, plus a read-only view of
 * which table columns will be sent. There is no field mapping — a column is
 * sent when its name is one of the API's CSV headers (FILMS_V2_COLUMNS), and
 * every other column is left out. The site column (picked below, auto-
 * detected) is never sent. Missing kinopoisk_id / Название blocks the run.
 */
export function FilmsV2Panel({
  operation,
  onOperationChange,
  columns,
  siteColumnId,
}: {
  operation: PublishOperation;
  onOperationChange: (op: PublishOperation) => void;
  columns: BulkColumn[];
  siteColumnId: number | null;
}) {
  const { t } = useT();
  const v2 = useMemo(() => filmsV2AutoMap(columns, siteColumnId), [columns, siteColumnId]);

  const opLabel: Record<string, string> = {
    create: t("bulkPub.opCreate"),
    update: t("bulkPub.opUpdate"),
    upsert: t("bulkPub.opUpsert"),
  };
  const opHint: Record<string, string> = {
    create: t("bulkPub.filmsV2CreateHint"),
    update: t("bulkPub.filmsV2UpdateHint"),
    upsert: t("bulkPub.filmsV2UpsertHint"),
  };
  const chip =
    "inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset";

  return (
    <div className="space-y-3" data-testid="films-v2-panel">
      <div>
        <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-neutral-500 dark:text-neutral-400">
          {t("bulkPub.operation")}
        </span>
        <div className="inline-flex rounded-md border border-neutral-300 p-0.5 dark:border-neutral-700">
          {OPERATIONS.map((op) => (
            <button
              key={op}
              type="button"
              onClick={() => onOperationChange(op)}
              className={
                "rounded px-3 py-1 text-sm font-medium transition-colors " +
                (operation === op
                  ? "bg-neutral-900 text-white dark:bg-neutral-100 dark:text-neutral-900"
                  : "text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100")
              }
            >
              {opLabel[op]}
            </button>
          ))}
        </div>
        <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
          {opHint[operation] ?? ""}
        </p>
      </div>

      <div className="rounded-md border border-neutral-200 bg-neutral-50 p-3 dark:border-neutral-800 dark:bg-neutral-800/30">
        <p className="text-xs font-medium uppercase tracking-wide text-neutral-500 dark:text-neutral-400">
          {t("bulkPub.filmsV2Columns")}
        </p>
        <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
          {t("bulkPub.filmsV2ColumnsHint")}
        </p>

        {v2.missing.length > 0 && (
          <p
            className="mt-2 rounded-md bg-red-50 px-2 py-1.5 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300"
            data-testid="films-v2-missing"
          >
            {t("bulkPub.filmsV2Missing", { cols: v2.missing.join(", ") })}
          </p>
        )}

        <div className="mt-2 flex flex-wrap gap-1" data-testid="films-v2-sent">
          {v2.sent.length === 0 ? (
            <span className="text-xs text-neutral-500 dark:text-neutral-400">—</span>
          ) : (
            v2.sent.map((s) => (
              <span
                key={s.header}
                title={s.name !== s.header ? `${s.name} → ${s.header}` : undefined}
                className={
                  chip +
                  (FILMS_V2_REQUIRED.includes(s.header)
                    ? " bg-emerald-50 text-emerald-800 ring-emerald-600/20 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-400/30"
                    : " bg-white text-neutral-700 ring-neutral-300 dark:bg-neutral-900 dark:text-neutral-200 dark:ring-neutral-700")
                }
              >
                {s.header}
              </span>
            ))
          )}
        </div>

        {v2.dropped.length > 0 && (
          <div className="mt-2" data-testid="films-v2-dropped">
            <p className="text-xs text-neutral-500 dark:text-neutral-400">
              {t("bulkPub.filmsV2Dropped")}
            </p>
            <div className="mt-1 flex flex-wrap gap-1">
              {v2.dropped.map((name, i) => (
                <span
                  key={`${name}-${i}`}
                  className={
                    chip +
                    " bg-neutral-100 text-neutral-500 line-through ring-neutral-200 dark:bg-neutral-800 dark:text-neutral-400 dark:ring-neutral-700"
                  }
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        )}

        <details className="mt-2 text-xs text-neutral-500 dark:text-neutral-400">
          <summary className="cursor-pointer select-none">{t("bulkPub.filmsV2Allowed")}</summary>
          <p className="mt-1 font-mono">{FILMS_V2_COLUMNS.join(" · ")}</p>
        </details>
      </div>
    </div>
  );
}
