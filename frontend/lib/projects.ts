import { api } from "@/lib/api";

/** A project a bulk table belongs to (Settings → Projects). */
export interface Project {
  id: number;
  name: string;
  /** Meant only for test tables — shown with a "only for tests" label. */
  is_test: boolean;
  /** Active tables in the project. */
  table_count: number;
  created_at: string;
}

export interface ProjectListResponse {
  items: Project[];
  total: number;
  page: number;
  page_size: number;
}

export const PROJECTS_PAGE_SIZE = 20;

export function listProjects(
  opts: { q?: string; page?: number; pageSize?: number } = {},
): Promise<ProjectListResponse> {
  const qs = new URLSearchParams();
  if (opts.q?.trim()) qs.set("q", opts.q.trim());
  qs.set("page", String(opts.page ?? 1));
  qs.set("page_size", String(opts.pageSize ?? PROJECTS_PAGE_SIZE));
  return api<ProjectListResponse>(`/projects?${qs.toString()}`);
}

export function createProject(name: string): Promise<Project> {
  return api<Project>("/projects", { method: "POST", body: { name } });
}

export function renameProject(id: number, name: string): Promise<Project> {
  return api<Project>(`/projects/${id}`, { method: "PATCH", body: { name } });
}

export function deleteProject(id: number): Promise<void> {
  return api<void>(`/projects/${id}`, { method: "DELETE" });
}

export interface ProjectBulkResult {
  created: number;
  /** Lines not added: reason "exists" | "repeated" | "too_long". */
  skipped: { line: number; name: string; reason: "exists" | "repeated" | "too_long" }[];
}

/** Create projects from a pasted list, one name per line. */
export function bulkCreateProjects(text: string): Promise<ProjectBulkResult> {
  return api<ProjectBulkResult>("/projects/bulk", { method: "POST", body: { text } });
}
