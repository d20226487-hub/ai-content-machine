"use client";

import { ProjectCombobox, type ProjectValue } from "@/components/ProjectCombobox";
import { useT } from "@/lib/i18n-context";

/**
 * The required "Project" field of every table-creation form (new table, CSV
 * import, Google Docs import): label, searchable dropdown, and an error state
 * once the user tried to submit without picking one.
 */
export function ProjectField({
  value,
  onChange,
  showError,
}: {
  value: ProjectValue | null;
  onChange: (p: ProjectValue) => void;
  /** Set after a submit attempt with no project picked. */
  showError?: boolean;
}) {
  const { t } = useT();
  const missing = !!showError && !value;
  return (
    <div className="block text-sm font-medium text-neutral-700 dark:text-neutral-300">
      <span>
        {t("projects.field")} <span className="text-red-600 dark:text-red-400">*</span>
      </span>
      <div className="mt-1">
        <ProjectCombobox value={value} onChange={onChange} invalid={missing} testId="project-field" />
      </div>
      <span
        className={
          "mt-1 block text-xs font-normal " +
          (missing ? "text-red-600 dark:text-red-400" : "text-neutral-500 dark:text-neutral-400")
        }
      >
        {missing ? t("projects.required") : t("projects.fieldHint")}
      </span>
    </div>
  );
}
