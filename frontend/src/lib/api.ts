const base =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";
let csrf = "";
let bootstrap: Promise<void> | undefined;
export async function api(path: string, method = "GET", body?: unknown) {
  if (!csrf) {
    bootstrap ??= fetch(base + "/auth/csrf", { credentials: "include" })
      .then(async (r) => {
        if (!r.ok) throw new Error("Cannot connect to the API");
        csrf = (await r.json()).csrf_token;
      })
      .finally(() => {
        bootstrap = undefined;
      });
    await bootstrap;
  }
  const form = body instanceof FormData;
  const r = await fetch(base + path, {
    method,
    credentials: "include",
    headers: {
      ...(form ? {} : { "Content-Type": "application/json" }),
      "X-CSRF-Token": csrf,
    },
    body: body ? (form ? body : JSON.stringify(body)) : undefined,
  });
  const data = await r.json();
  if (!r.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed. Check your input.",
    );
  return data;
}
