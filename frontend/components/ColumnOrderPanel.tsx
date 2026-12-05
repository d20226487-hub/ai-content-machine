"use client";

import { useMemo, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { useT } from "@/lib/i18n-context";
import { reorderColumns } from "@/lib/library";
import type { BulkColumn } from "@/lib/types";

/**
 * «Обновить таблицу → Изменить порядок»: the table's columns as a list the
 * user rearranges (drag a row, or the ↑ ↓ buttons — also keyboard-friendly),
 * then saves in one request. Nothing is sent until «Сохранить порядок».
 */
export function ColumnOrderPanel({
  tableId,
  columns,
  onSaved,
  onCancel,
}: {
  tableId: number;
  columns: BulkColumn[];
  onSaved: () => void;
  onCancel: () => void;
}) {
  const { t } = useT();
  const initial = useMemo(
    () => [...columns].sort((a, b) => a.position - b.position || a.id - b.id),
    [columns],
  );
  const [order, setOrder] = useState<BulkColumn[]>(initial);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [overIndex, setOverIndex] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const changed = order.some((c, i) => c.id !== initial[i]?.id);

  function move(from: number, to: number) {
    if (to < 0 || to >= order.length || from === to) return;
    setOrder((cur) => {
      const next = [...cur];
      const [item] = next.splice(from, 1);
      next.splice(to, 0, item);
      return next;
    });
  }

  async function save() {
    if (!changed || saving) return;
    setSaving(true);
    setError(null);
    try {
      await reorderColumns(tableId, order.map((c) => c.id));
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  if (order.length === 0) {
    return <p className="text-sm text-neutral-500 dark:text-neutral-400">{t("columnOrder.none")}</p>;
  }

  const arrowBtn =
    "rounded border border-neutral-300 px-2 py-0.5 text-xs text-neutral-700 hover:bg-neutral-100 disabled:opacity-30 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800";

  return (
    <div className="space-y-4" data-testid="column-order">
      <ol className="max-h-[55vh] space-y-1 overflow-y-auto pr-1">
        {order.map((c, i) => {
          const moved = c.id !== initial[i]?.id;
          return (
            <li
              key={c.id}
              draggable
              onDragStart={(e) => {
                setDragIndex(i);
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", String(c.id));
              }}
              onDragOver={(e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = "move";
                if (overIndex !== i) setOverIndex(i);
              }}
              onDrop={(e) => {
                e.preventDefault();
                if (dragIndex !== null) move(dragIndex, i);
                setDragIndex(null);
                setOverIndex(null);
              }}
              onDragEnd={() => {
                setDragIndex(null);
                setOverIndex(null);
              }}
              className={
                "flex items-center gap-3 rounded-md border px-3 py-2 text-sm transition-colors " +
                (dragIndex === i
                  ? "opacity-40 "
                  : "") +
                (overIndex === i && dragIndex !== null && dragIndex !== i
                  ? "border-neutral-900 bg-neutral-100 dark:border-neutral-100 dark:bg-neutral-800"
                  : moved
                  ? "border-amber-300 bg-amber-50/60 dark:border-amber-800 dark:bg-amber-950/20"
                  : "border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-900")
              }
              data-testid="column-order-item"
            >
              <span
                className="cursor-grab select-none text-neutral-400 active:cursor-grabbing"
                title={t("columnOrder.drag")}
                aria-hidden
              >
                ⋮⋮
              </span>
              <span className="w-6 shrink-0 text-right font-mono text-xs text-neutral-400">{i + 1}</span>
              <span className="min-w-0 flex-1 truncate font-medium text-neutral-900 dark:text-neutral-100" title={c.name}>
                {c.name}
              </span>
              <span
                className={
                  "shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium " +
                  (c.kind === "output"
                    ? "bg-violet-100 text-violet-800 dark:bg-violet-900/40 dark:text-violet-300"
                    : "bg-neutral-100 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300")
                }
              >
                {c.kind === "output" ? t("columnOrder.output") : t("columnOrder.input")}
              </span>
              <span className="flex shrink-0 gap-1">
                <button
                  type="button"
                  className={arrowBtn}
                  onClick={() => move(i, i - 1)}
                  disabled={i === 0}
                  title={t("columnOrder.up")}
                  aria-label={`${t("columnOrder.up")}: ${c.name}`}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className={arrowBtn}
                  onClick={() => move(i, i + 1)}
                  disabled={i === order.length - 1}
                  title={t("columnOrder.down")}
                  aria-label={`${t("columnOrder.down")}: ${c.name}`}
                >
                  ↓
                </button>
              </span>
            </li>
          );
        })}
      </ol>

      {error != null && <ErrorPanel error={error} />}

      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-neutral-200 pt-4 dark:border-neutral-800">
        {!changed && (
          <span className="mr-auto text-xs text-neutral-500 dark:text-neutral-400">{t("columnOrder.unchanged")}</span>
        )}
        {changed && (
          <button
            type="button"
            onClick={() => setOrder(initial)}
            disabled={saving}
            className="mr-auto rounded-md px-3 py-2 text-sm text-neutral-600 hover:bg-neutral-100 disabled:opacity-60 dark:text-neutral-300 dark:hover:bg-neutral-800"
          >
            {t("columnOrder.reset")}
          </button>
        )}
        <button
          type="button"
          onClick={onCancel}
          disabled={saving}
          className="rounded-md border border-neutral-300 px-4 py-2 text-sm font-medium text-neutral-700 hover:bg-neutral-50 disabled:opacity-60 dark:border-neutral-700 dark:text-neutral-200 dark:hover:bg-neutral-800"
        >
          {t("common.cancel")}
        </button>
        <button
          type="button"
          onClick={() => void save()}
          disabled={!changed || saving}
          className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-800 disabled:opacity-60 dark:bg-neutral-100 dark:text-neutral-900 dark:hover:bg-neutral-200"
          data-testid="column-order-save"
        >
          {saving ? t("common.saving") : t("columnOrder.save")}
        </button>
      </div>
    </div>
  );
}
