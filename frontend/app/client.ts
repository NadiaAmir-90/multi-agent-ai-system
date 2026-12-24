export type Pages = Record<string, string>;
export type Session = { mode: "live" | "demo"; pages: Pages };
export type Edit = {
  request_id: string;
  revision: number;
  outcome: "answer" | "applied" | "unchanged" | "failed" | "pending" | "clarification";
  targets: string[];
  evidence: string[];
  agents: string[];
  changed_files: string[];
  retrieval: string;
  latency_ms: number;
  page_id?: string;
};
export type Brand = {
  brand_name: string;
  tagline: string;
  color_palette: { name: string; hex_code: string }[];
  typography: { heading_font: string; body_font: string };
  brand_positioning: string;
};
export type Job = {
  edit?: Edit;
  plan?: {
    agent: string;
    label: string;
    status: string;
    depends_on: string[];
  }[];
  id: string;
  revision: number;
  phase: string;
  status: "running" | "review" | "ready" | "error" | "clarify";
  messages: { role: string; text: string }[];
  brief?: { name: string; niche: string; description: string };
  brand?: Brand;
  pages?: Pages;
  qa?: { warnings: string[]; errors: string[] };
};
export async function api<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Could not complete this step. Check the API and your message.",
    );
  }
  return response.json();
}
