import { api, getToken } from "@/lib/api";

export type CmsType = "wordpress" | "custom" | "films" | "films_v2";
export type AuthType =
  | "wp_app_password"
  | "bearer"
  | "api_key_header"
  | "basic_auth";
export type MultilingualPlugin = "none" | "polylang" | "wpml";

export interface CustomConfig {
  endpoint_path: string;
  body_template: Record<string, unknown>;
  response_id_path: string | null;
  response_url_path: string | null;
  test_endpoint_path: string | null;
}

export type WpFieldType = "text" | "textarea" | "select" | "taxonomy_ids" | "media_url";

export interface WpField {
  key: string;
  label: string;
  type: WpFieldType;
  required?: boolean;
  options?: string[] | null;
  is_meta?: boolean;
  meta_key?: string | null;
  taxonomy?: string | null;
}

export interface PublishProfile {
  name: string;
  post_type: string;
  fields: WpField[];
}

export interface PublishConfig {
  profiles: PublishProfile[];
}

export const DEFAULT_WP_FIELDS: WpField[] = [
  { key: "title", label: "Title", type: "text", required: true },
  { key: "content", label: "Content", type: "textarea", required: true },
  { key: "slug", label: "Slug", type: "text" },
  { key: "status", label: "Status", type: "select", options: ["publish", "draft", "private"], required: true },
  { key: "categories", label: "Categories (IDs)", type: "taxonomy_ids", taxonomy: "categories" },
  { key: "tags", label: "Tags (IDs)", type: "taxonomy_ids", taxonomy: "tags" },
  { key: "featured_media", label: "Featured media", type: "media_url" },
];

export interface Domain {
  id: number;
  name: string;
  base_url: string;
  cms_type: CmsType;
  auth_type: AuthType;
  has_credentials: boolean;
  languages: string[];
  multilingual_plugin: MultilingualPlugin;
  custom_config: CustomConfig | null;
  publish_config: PublishConfig | null;
  // Rate-limit overrides — null means "use global default"
  requests_per_minute: number | null;
  max_concurrency: number | null;
  inter_request_delay_ms: number | null;
  retry_max_attempts: number | null;
  backoff_base_ms: number | null;
  backoff_jitter_ms: number | null;
  respect_retry_after: boolean | null;
  /** Drive-style folder placement (migration 0027). Null = implicit root. */
  folder_id: number | null;
  created_by_id: number | null;
  created_at: string;
  updated_at: string;
  /** Non-null only on rows returned from /domains/trash. */
  deleted_at?: string | null;
}

export interface DomainCreatePayload {
  name: string;
  base_url: string;
  cms_type: CmsType;
  auth_type: AuthType;
  credentials?: string | null;
  languages: string[];
  multilingual_plugin: MultilingualPlugin;
  custom_config?: CustomConfig | null;
  publish_config?: PublishConfig | null;
  requests_per_minute?: number | null;
  max_concurrency?: number | null;
  inter_request_delay_ms?: number | null;
  retry_max_attempts?: number | null;
  backoff_base_ms?: number | null;
  backoff_jitter_ms?: number | null;
  respect_retry_after?: boolean | null;
  /** Folder placement. Omit to leave unchanged; null = implicit root. */
  folder_id?: number | null;
}

export interface DomainUpdatePayload extends Partial<DomainCreatePayload> {}

export interface TestConnectionResult {
  ok: boolean;
  status_code: number | null;
  detail: string;
  elapsed_ms: number | null;
}

export interface CsvImportResult {
  inserted: number;
  skipped: number;
  /** Rows that refreshed an existing domain (update_existing only). */
  updated: number;
  errors: { row: number; detail: string }[];
}

/**
 * Folder-scoping for the list endpoint (migration 0027). Send a folder
 * id to list domains in that folder, the literal "root" to list
 * domains with no folder (implicit root), or omit to ignore folder
 * placement (status quo, every active domain).
 */
export type FolderScope = number | "root" | "all";

export function listDomains(scope: FolderScope = "all") {
  const qs =
    scope === "all"
      ? ""
      : scope === "root"
      ? "?folder_id=root"
      : `?folder_id=${scope}`;
  return api<Domain[]>(`/domains${qs}`);
}

export function getDomain(id: number) {
  return api<Domain>(`/domains/${id}`);
}

// ---- Lite picker (paginated, searchable) for modal comboboxes ----

export interface DomainPickerItem {
  id: number;
  name: string;
  base_url: string;
  cms_type: CmsType;
  auth_type: AuthType;
  has_credentials: boolean;
  languages: string[];
  multilingual_plugin: MultilingualPlugin;
  /** Folder placement (null = implicit root). Lets the list page show
   *  "in <folder>" badges when the user is in "All domains" mode. */
  folder_id: number | null;
}

export interface DomainPickerResponse {
  items: DomainPickerItem[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
}

/**
 * Search-friendly paginated list used by the publish modals' combobox.
 * Returns a lite shape (no publish_config / custom_config) so a user
 * with thousands of domains doesn't pay for blobs they don't render.
 * The full Domain is fetched on demand via `getDomain(id)` after the
 * user picks one.
 */
export function listDomainsPicker(params: {
  q?: string;
  cms_type?: CmsType;
  /** Folder scope. Number = that folder. "root" = no-folder. Omit = no
   *  folder filter (every folder). Same semantics as listDomains(). */
  folder_id?: number | "root";
  page?: number;
  page_size?: number;
} = {}) {
  const qs = new URLSearchParams();
  if (params.q && params.q.trim()) qs.set("q", params.q.trim());
  if (params.cms_type) qs.set("cms_type", params.cms_type);
  if (params.folder_id !== undefined)
    qs.set("folder_id", String(params.folder_id));
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const query = qs.toString();
  return api<DomainPickerResponse>(
    `/domains/picker${query ? `?${query}` : ""}`,
  );
}

export function createDomain(payload: DomainCreatePayload) {
  return api<Domain>("/domains", { method: "POST", body: payload });
}

export function updateDomain(id: number, payload: DomainUpdatePayload) {
  return api<Domain>(`/domains/${id}`, { method: "PATCH", body: payload });
}

/** Soft-delete (move to trash). 409 if an in-flight bulk publish run targets this domain. */
export function deleteDomain(id: number) {
  return api<void>(`/domains/${id}`, { method: "DELETE" });
}

export function testDomain(id: number) {
  return api<TestConnectionResult>(`/domains/${id}/test`, { method: "POST" });
}

// ----- Trash -----

export function listDomainTrash() {
  return api<Domain[]>("/domains/trash");
}

export function getDomainTrashCount() {
  return api<{ count: number }>("/domains/trash/count");
}

export function previewTrashedDomain(id: number) {
  return api<Domain>(`/domains/trash/${id}`);
}

export function restoreDomain(id: number) {
  return api<Domain>(`/domains/${id}/restore`, { method: "POST" });
}

export function permanentlyDeleteDomain(id: number) {
  return api<void>(`/domains/${id}/permanent`, { method: "DELETE" });
}

export function emptyDomainTrash() {
  return api<{ deleted: number }>("/domains/trash", { method: "DELETE" });
}

export function bulkRestoreDomains(ids: number[]) {
  return api<{ restored: number }>("/domains/trash/bulk-restore", {
    method: "POST",
    body: { ids },
  });
}

export function bulkPermanentlyDeleteDomains(ids: number[]) {
  return api<{ deleted: number }>("/domains/trash/bulk", {
    method: "DELETE",
    body: { ids },
  });
}

export interface TrashRetention {
  days: number;
  default: number;
  max: number;
}

export function getDomainTrashRetention() {
  return api<TrashRetention>("/domains/trash/retention");
}

export function setDomainTrashRetention(days: number) {
  return api<TrashRetention>("/domains/trash/retention", {
    method: "PUT",
    body: { days },
  });
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface WpTypeInfo {
  slug: string;
  name: string;
}

export function listWpTypes(domainId: number) {
  return api<WpTypeInfo[]>(`/domains/${domainId}/wp-types`);
}

export function listWpTaxonomies(domainId: number) {
  return api<WpTypeInfo[]>(`/domains/${domainId}/wp-taxonomies`);
}

export function clearMediaCache(domainId: number) {
  return api<{ deleted: number }>(`/domains/${domainId}/media-cache`, {
    method: "DELETE",
  });
}

export function getMediaCacheCount(domainId: number) {
  return api<{ count: number }>(`/domains/${domainId}/media-cache/count`);
}

export async function importDomainsCsv(
  file: File,
  updateExisting = false,
  folderId: number | null = null,
): Promise<CsvImportResult> {
  const fd = new FormData();
  fd.append("file", file);
  const token = getToken();
  const params = new URLSearchParams();
  if (updateExisting) params.set("update_existing", "true");
  if (folderId != null) params.set("folder_id", String(folderId));
  const qs = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(`${API_URL}/domains/import-csv${qs}`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    body: fd,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Import failed (${res.status})`);
  }
  return (await res.json()) as CsvImportResult;
}

/** Bulk-create domains from a JSON array. Same payload shape as POST /domains
 *  per element. Unlike the CSV path this carries the full nested
 *  `publish_config` (profiles + their fields[]) and `custom_config`. */
export function importDomainsJson(
  payloads: DomainCreatePayload[],
): Promise<CsvImportResult> {
  return api<CsvImportResult>("/domains/import-json", {
    method: "POST",
    body: payloads,
  });
}

// ---- Simplified Custom-CMS bulk add ---------------------------------------

export interface SimpleDomainImportResult {
  created: number;
  updated: number;
  skipped: number;
  errors: { line?: number; detail: string }[];
}

/** Add Custom CMS domains from `domain.com - en, es, ru` lines (first language
 *  is the default). Endpoint, body template and the shared password come from
 *  the workspace Custom-CMS defaults. `updateExisting` refreshes domains that
 *  already exist instead of skipping them. */
export function bulkAddSimpleDomains(
  text: string,
  updateExisting = false,
  folderId: number | null = null,
  cmsType: "custom" | "films" | "films_v2" = "custom",
): Promise<SimpleDomainImportResult> {
  return api<SimpleDomainImportResult>("/domains/bulk-simple", {
    method: "POST",
    body: {
      text,
      update_existing: updateExisting,
      folder_id: folderId,
      cms_type: cmsType,
    },
  });
}

// ---- Shared Films connection settings (Settings → Publishing) --------------

export interface FilmsDefaults {
  /** The password is never returned — only whether one is set. */
  credentials_configured: boolean;
  login: string;
  endpoint_path: string;
  /** Live Films domains that a new password will be applied to. */
  domain_count: number;
}

export function getFilmsDefaults(): Promise<FilmsDefaults> {
  return api<FilmsDefaults>("/publish/films-defaults");
}

/** Saving a new password re-stamps it onto every live Films domain. */
export function saveFilmsDefaults(payload: {
  login?: string;
  /** "" clears; omitted keeps the stored one. */
  password?: string;
}): Promise<FilmsDefaults> {
  return api<FilmsDefaults>("/publish/films-defaults", {
    method: "PUT",
    body: payload,
  });
}

// ---- Shared Custom-CMS connection defaults (Settings → Publishing) ---------

export interface CustomCmsDefaults {
  endpoint_path: string;
  body_template: Record<string, unknown>;
  response_id_path: string | null;
  response_url_path: string | null;
  /** The shared password is never returned — only whether one is set. */
  credentials_configured: boolean;
}

export interface CustomCmsDefaultsUpdate {
  endpoint_path?: string;
  body_template?: Record<string, unknown>;
  response_id_path?: string | null;
  response_url_path?: string | null;
  /** "" clears, non-empty replaces, omitted keeps. */
  credentials?: string;
}

export function getCustomCmsDefaults(): Promise<CustomCmsDefaults> {
  return api<CustomCmsDefaults>("/publish/custom-cms-defaults");
}

export function saveCustomCmsDefaults(
  payload: CustomCmsDefaultsUpdate,
): Promise<CustomCmsDefaults> {
  return api<CustomCmsDefaults>("/publish/custom-cms-defaults", {
    method: "PUT",
    body: payload,
  });
}

/** Push the current config onto every live Custom CMS domain. Overwrites their
 *  connection config — the caller must confirm first. */
export function reapplyCustomCmsDefaults(): Promise<{ updated: number }> {
  return api<{ updated: number }>("/publish/custom-cms-defaults/reapply", {
    method: "POST",
  });
}

// ---- Folder tree (migration 0027) -----------------------------------------

export interface DomainFolder {
  id: number;
  name: string;
  parent_id: number | null;
  created_by_id: number | null;
  created_at: string;
  updated_at: string;
  /** Populated only when listFolders is called with {with_counts: true}. */
  domain_count: number | null;
  /** Populated only when listFolders is called with {with_counts: true}. */
  subfolder_count: number | null;
}

export function listDomainFolders(opts: { with_counts?: boolean } = {}) {
  const qs = opts.with_counts ? "?with_counts=true" : "";
  return api<DomainFolder[]>(`/domain-folders${qs}`);
}

export function createDomainFolder(payload: { name: string; parent_id?: number | null }) {
  return api<DomainFolder>("/domain-folders", { method: "POST", body: payload });
}

export function updateDomainFolder(
  id: number,
  payload: { name?: string; parent_id?: number | null },
) {
  return api<DomainFolder>(`/domain-folders/${id}`, {
    method: "PATCH",
    body: payload,
  });
}

export function deleteDomainFolder(id: number) {
  return api<void>(`/domain-folders/${id}`, { method: "DELETE" });
}

export function bulkMoveDomains(payload: {
  domain_ids: number[];
  folder_id: number | null;
}) {
  return api<{ moved: number }>("/domains/bulk-move", {
    method: "POST",
    body: payload,
  });
}

/** Per-id reason for a row that couldn't be trashed (active bulk run,
 *  not found, etc). The UI shows these in a partial-success toast. */
export interface DomainBulkTrashBlocked {
  id: number;
  name: string | null;
  reason: string;
}

export interface DomainBulkTrashResult {
  trashed: number;
  blocked: DomainBulkTrashBlocked[];
}

export function bulkTrashDomains(payload: { domain_ids: number[] }) {
  return api<DomainBulkTrashResult>("/domains/bulk-trash", {
    method: "POST",
    body: payload,
  });
}

/**
 * Fetch every id matching the current filter — no rows, no pagination.
 * Used by the "Select all N matching" affordance on the /publish/domains
 * list page. The server caps the result at 50,000 ids and 400s otherwise.
 */
export function listDomainsPickerIds(params: {
  q?: string;
  cms_type?: CmsType;
  folder_id?: number | "root";
} = {}) {
  const qs = new URLSearchParams();
  if (params.q && params.q.trim()) qs.set("q", params.q.trim());
  if (params.cms_type) qs.set("cms_type", params.cms_type);
  if (params.folder_id !== undefined)
    qs.set("folder_id", String(params.folder_id));
  const query = qs.toString();
  return api<{ ids: number[] }>(
    `/domains/picker/ids${query ? `?${query}` : ""}`,
  );
}
