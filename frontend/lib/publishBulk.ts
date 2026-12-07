import { api } from "@/lib/api";

export type BulkRunStatus =
  | "queued"
  | "running"
  | "paused"
  | "cancelled"
  | "done"
  | "failed";

export type RowFilter = "all" | "selected" | "range";
export type CellFilter = "all" | "unpublished" | "failed";
export type PublishMode = "single" | "multi";
export type PublishOperation = "create" | "update" | "upsert";
export type PublishLookupKind = "id" | "slug";
/** What to do in Create mode when a row's slug already exists on the target. */
export type OnSlugConflict = "create" | "skip" | "update";

/** Built-in Custom CMS page type. 'ordinary' uses the domain's own endpoint +
 *  body_template; 'match' pins the hardcoded /add-sport-page endpoint + the
 *  sport field set. WordPress runs ignore this. */
export type CustomPageType = "ordinary" | "match" | FilmsPageType;

/** «Фильмы V2» — a Films page type (app/cms/films_v2.py). No field mapping:
 *  table columns whose names are in FILMS_V2_COLUMNS are sent under that
 *  header, any other column is left out. Films and serials are one record
 *  type — the site reads the «Тип» column. Keep in sync with the backend. */
export const FILMS_V2_PAGE_TYPE = "films_v2" as const;
export const FILMS_V2_COLUMNS: readonly string[] = [
  "№",
  "kinopoisk_id",
  "Название",
  "Оригинальное название",
  "Год",
  "Рейтинг КП",
  "Рейтинг IMDb",
  "Тип",
  "Жанры",
  "Подборки",
  "Страны",
  "Премьера",
  "IMDb ID",
  "Возраст",
  "Длительность, мин",
  "Описание",
  "Постер (малый)",
  "Постер",
  "Режиссер",
  "Актеры",
];
// «Тип» too: film and serial genres share names, and without it the site may
// file a film under «Сериалы» (its URL moves to /serial/…).
export const FILMS_V2_REQUIRED: readonly string[] = ["kinopoisk_id", "Название", "Тип"];
const FILMS_V2_ALIASES: Record<string, string> = {
  "kinopoisk id": "kinopoisk_id",
  "kp id": "kinopoisk_id",
};
// Case, extra spaces and ё/е don't matter (mirrors _norm in films_v2.py).
const normV2 = (n: string) => n.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase().replace(/ё/g, "е");
const FILMS_V2_CANON = new Map<string, string>([
  ...FILMS_V2_COLUMNS.map((c) => [normV2(c), c] as [string, string]),
  ...Object.entries(FILMS_V2_ALIASES).map(([k, v]) => [normV2(k), v] as [string, string]),
]);

export function filmsV2Canonical(name: string): string | null {
  return FILMS_V2_CANON.get(normV2(name ?? "")) ?? null;
}

/** Which table columns a «Фильмы V2» run sends. Mirrors auto_field_map in
 *  app/cms/films_v2.py: first column per header wins, the site column is
 *  never sent, kinopoisk_id + Название are required. */
export function filmsV2AutoMap(
  columns: readonly { id: number; name: string }[],
  siteColumnId: number | null,
): {
  map: Record<string, number>;
  sent: { name: string; header: string }[];
  dropped: string[];
  missing: string[];
} {
  const map: Record<string, number> = {};
  const sent: { name: string; header: string }[] = [];
  const dropped: string[] = [];
  for (const c of columns) {
    if (c.id === siteColumnId) continue;
    const header = filmsV2Canonical(c.name);
    if (!header || header in map) {
      dropped.push(c.name);
      continue;
    }
    map[header] = c.id;
    sent.push({ name: c.name, header });
  }
  const missing = FILMS_V2_REQUIRED.filter((h) => !(h in map));
  return { map, sent, dropped, missing };
}

/** Films CMS record types — what a Films run publishes. Stored in the same
 *  ``custom_page_type`` field as Custom CMS page types (a run targets one kind
 *  of page whichever CMS it is). Mirrors app/cms/films.py. */
export type FilmsPageType =
  | "films_news"
  | "films_category"
  | "films_homepage"
  | "films_comment"
  | "films_v2";
export const FILMS_PAGE_TYPES: readonly FilmsPageType[] = [
  "films_news",
  "films_category",
  "films_homepage",
  "films_comment",
  "films_v2",
];
export function isFilmsPageType(v: string | null | undefined): v is FilmsPageType {
  return (FILMS_PAGE_TYPES as readonly string[]).includes(v ?? "");
}

/** What each Films record type offers in the UI. Categories are update-only
 *  and comments create-only by the import API. Films are update-only by
 *  choice: the API (and backend SUPPORTED_OPERATIONS) also accepts create /
 *  upsert, but new films aren't added from here. */
export const FILMS_OPERATIONS: Record<FilmsPageType, readonly PublishOperation[]> = {
  films_news: ["update"],
  films_category: ["update"],
  // The homepage can only be updated (there is exactly one per site).
  films_homepage: ["update"],
  films_comment: ["create"],
  // Films + serials (V2): the import supports all three.
  films_v2: ["create", "update", "upsert"],
};

/** Author/Comment pairs the comment mapping offers (COMMENT_PAIRS backend). */
export const FILMS_COMMENT_PAIRS = 5;

/** Mapping slots per Films record type. ``key`` is what the backend expects
 *  (the API's own ``fields[]`` name where one exists); ``label`` is the CSV
 *  column name from the site developer's spec, so the mapping reads the same
 *  as their docs. */
export const FILMS_FIELDS: Record<
  FilmsPageType,
  readonly { key: string; label: string; required?: boolean }[]
> = {
  films_news: [
    { key: "kp_id_movie", label: "Kinopoisk ID" },
    { key: "title", label: "Title", required: true },
    { key: "metatitle", label: "Meta Title" },
    { key: "descr", label: "Meta Description" },
    { key: "short_story", label: "Краткое описание" },
    { key: "full_story", label: "Полное описание" },
    { key: "h1_title", label: "H1" },
    { key: "poster", label: "Poster URL" },
  ],
  films_category: [
    { key: "id", label: "Category ID" },
    { key: "slug", label: "Category Slug" },
    { key: "name", label: "Category Name" },
    { key: "description", label: "Category Description" },
    { key: "metatitle", label: "Category Meta Title" },
    { key: "metadescription", label: "Category Meta Description" },
    { key: "bottom_description", label: "Category Bottom Description" },
  ],
  // No identifier: there is one homepage per site.
  films_homepage: [
    { key: "metatitle", label: "Meta Title" },
    { key: "metadescription", label: "Meta Description" },
    { key: "bottom_description", label: "Bottom Description" },
  ],
  films_comment: [
    { key: "film_url", label: "Film URL" },
    { key: "film_name", label: "Film Name" },
    ...Array.from({ length: FILMS_COMMENT_PAIRS }, (_, i) => [
      { key: `author_${i + 1}`, label: `Author ${i + 1}` },
      { key: `comment_${i + 1}`, label: `Comment ${i + 1}` },
    ]).flat(),
  ],
  // No mapping slots: the table's own columns are sent (filmsV2AutoMap).
  films_v2: [],
};

/** The endpoints a 'match' run posts to — Create and Update hit different
 *  URLs. Mirrors the backend constant in app/cms/custom_page_types.py; kept
 *  here only for display (the request is built server-side). */
export const MATCH_PAGE_ENDPOINT = "/add-sport-page"; // create
export const MATCH_UPDATE_ENDPOINT = "/update-sport-page"; // update

/** Mappable field slots for a 'match' run. Mirrors the match body_template
 *  placeholders in app/cms/custom_page_types.py. ``lang`` IS included (same as
 *  ordinary Custom pages) so a per-row language column maps straight to it —
 *  without it, every row falls back to the run-level language. The run-level
 *  language picker / "Language column" control still work as a fallback when
 *  ``lang`` is left unmapped. (``action``/``id`` are driven by the operation
 *  toggle + lookup panel, not field slots.)
 *
 *  The bulk modal renders these as mapping slots regardless of which domain a
 *  row resolves to — so 'match' isn't subject to the "multi mode reads one
 *  canonical domain's template" behavior that 'ordinary' has. */
export const MATCH_PAGE_FIELDS = [
  "lang",
  "slug",
  "title",
  "seo_title",
  "seo_description",
  "date",
  "time",
  "venue",
  "group",
  "stage",
  "odds_home",
  "odds_draw",
  "odds_away",
  "content",
  // 'top' holds "true"/"false" text in the table; the backend sends it as a
  // real JSON boolean (see boolean_fields in app/cms/custom_page_types.py).
  "top",
] as const;

export interface BulkRunSummary {
  id: number;
  name: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  table_id: number;
  mode: PublishMode;
  domain_id: number | null;
  domain_name: string | null;
  table_name: string | null;
  profile_name: string | null;
  language: string | null;
  status: BulkRunStatus;
  total: number;
  done: number;
  failed: number;
  skipped: number;
  error: string | null;
  created_by_id: number | null;
  operation: PublishOperation;
  lookup_kind: PublishLookupKind | null;
  lookup_column_id: number | null;
  language_column_id: number | null;
  on_slug_conflict: OnSlugConflict;
  custom_page_type: CustomPageType;
  /** Custom CMS: each request body also carried "alias": "<site host>". */
  alias_domains?: boolean;
  /** Custom CMS: null = "noindex" not sent; false/true = sent as is. */
  noindex?: boolean | null;
}

export interface ByDomainStat {
  domain_id: number | null;
  domain_name: string | null;
  total: number;
  posted: number;
  failed: number;
}

export interface BulkRunDetail extends BulkRunSummary {
  row_filter: RowFilter;
  selection: Record<string, unknown> | null;
  cell_filter: CellFilter;
  field_to_column: Record<string, number>;
  back_fill: Record<string, number>;
  domain_column_id: number | null;
  profile_column_id: number | null;
  by_domain: ByDomainStat[];
}

export interface BulkPublishPayload {
  table_id: number;
  mode: PublishMode;

  // single mode
  domain_id?: number | null;
  profile_name?: string | null;

  // multi mode
  domain_column_id?: number | null;
  profile_column_id?: number | null;
  /** Multi mode only: per-row language. When set, each row's cell must
   *  hold a value that matches the resolved domain's `languages[]`.
   *  Empty cells fail the row. */
  language_column_id?: number | null;

  language?: string | null;
  row_filter: RowFilter;
  selection?: Record<string, unknown> | null;
  cell_filter: CellFilter;
  field_to_column: Record<string, number>;
  back_fill: Record<string, number>;
  save_mapping?: boolean;

  /** "create" (POST new posts) or "update" (PATCH existing posts). Default "create".
   *  Update is WP-only. */
  operation?: PublishOperation;
  /** Required when operation="update". "id" treats the cell as a numeric post id;
   *  "slug" looks up the post via /wp-json/wp/v2/{type}?slug=… */
  lookup_kind?: PublishLookupKind | null;
  /** Required when operation="update". Column whose cells hold the lookup value. */
  lookup_column_id?: number | null;
  /** Create-mode only. "create" (default) = always POST and let WP auto-suffix.
   *  "skip" = if a post with the same slug exists in the row's language, log
   *  the row as skipped. "update" = PATCH the existing post instead.
   *  Requires `slug` to be in field_to_column. */
  on_slug_conflict?: OnSlugConflict;
  /** Custom CMS built-in page type. 'match' pins /add-sport-page + the sport
   *  field set; 'ordinary' (default) uses the domain's own config. */
  custom_page_type?: CustomPageType;
  /** Custom CMS only: add "alias": "<target site host>" to every request
   *  body. Ignored server-side for WordPress / Films rows. */
  alias_domains?: boolean;
  /** Custom CMS only. null/omitted = don't send "noindex" (pages keep their
   *  setting); false = open for indexing; true = close. */
  noindex?: boolean | null;
}

export interface PublishMapping {
  field_to_column: Record<string, number>;
  back_fill: Record<string, number>;
  language: string | null;
  domain_column_id?: number | null;
  profile_column_id?: number | null;
  language_column_id?: number | null;
  operation?: PublishOperation;
  lookup_kind?: PublishLookupKind | null;
  lookup_column_id?: number | null;
  on_slug_conflict?: OnSlugConflict;
  custom_page_type?: CustomPageType;
  alias_domains?: boolean;
  noindex?: boolean | null;
}

export interface BulkRunListResponse {
  items: BulkRunSummary[];
  total: number;
  page: number;
  page_size: number;
}

export function createBulkRun(payload: BulkPublishPayload) {
  return api<BulkRunDetail>("/publish/bulk", { method: "POST", body: payload });
}

export function listBulkRuns(opts: {
  page?: number;
  page_size?: number;
  status?: BulkRunStatus;
  table_id?: number;
  domain_id?: number;
} = {}) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(opts)) {
    if (v === undefined || v === null) continue;
    const s = String(v);
    if (!s) continue;
    p.set(k, s);
  }
  const qs = p.toString();
  return api<BulkRunListResponse>(`/publish/runs${qs ? `?${qs}` : ""}`);
}

export function getBulkRun(id: number) {
  return api<BulkRunDetail>(`/publish/runs/${id}`);
}

export function pauseBulkRun(id: number) {
  return api<BulkRunDetail>(`/publish/runs/${id}/pause`, { method: "POST" });
}

export function resumeBulkRun(id: number) {
  return api<BulkRunDetail>(`/publish/runs/${id}/resume`, { method: "POST" });
}

export function cancelBulkRun(id: number) {
  return api<BulkRunDetail>(`/publish/runs/${id}/cancel`, { method: "POST" });
}

export function rerunFailedRows(id: number) {
  return api<BulkRunDetail>(`/publish/runs/${id}/rerun-failed`, {
    method: "POST",
  });
}

/** Every published post URL for a run (posted jobs with a URL), in row order —
 *  backs the run page's one-click "copy all URLs". */
export function getPublishedUrls(id: number) {
  return api<{ urls: string[] }>(`/publish/runs/${id}/published-urls`);
}

export function deleteBulkRun(id: number) {
  return api<void>(`/publish/runs/${id}`, { method: "DELETE" });
}

export function renameBulkRun(id: number, name: string | null) {
  return api<BulkRunDetail>(`/publish/runs/${id}`, {
    method: "PATCH",
    body: { name },
  });
}

export function clearCompletedBulkRuns() {
  return api<{ deleted: number }>("/publish/runs/completed", {
    method: "DELETE",
  });
}

function profileSegment(name: string | null | undefined): string {
  return !name ? "-" : encodeURIComponent(name);
}

export function getMappingSingle(
  tableId: number,
  domainId: number,
  profileName: string | null,
) {
  return api<PublishMapping>(
    `/publish/mappings/${tableId}/single/${domainId}/${profileSegment(profileName)}`,
  );
}

export function clearMappingSingle(
  tableId: number,
  domainId: number,
  profileName: string | null,
) {
  return api<void>(
    `/publish/mappings/${tableId}/single/${domainId}/${profileSegment(profileName)}`,
    { method: "DELETE" },
  );
}

export function getMappingMulti(tableId: number) {
  return api<PublishMapping>(`/publish/mappings/${tableId}/multi`);
}

export function clearMappingMulti(tableId: number) {
  return api<void>(`/publish/mappings/${tableId}/multi`, { method: "DELETE" });
}
