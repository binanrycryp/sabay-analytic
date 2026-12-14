/**
 * Chart analysis proxy with a long budget.
 *
 * A screenshot read is two slow steps: a vision model transcribes the candles
 * (10–40 s on a free tier) and then the six agents analyse them (another 10–40 s).
 * The `/api/desk/:path*` rewrite cuts a request off around the 30 s mark, so a
 * read that was working on the server came back as a 500 in the browser.
 *
 * This handler forwards the request untouched and lets it finish. It is a pipe:
 * the backend still owns the vision model, the engines and the risk gate, and the
 * session cookie is passed through so the analyzer's own permission checks apply.
 */

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
/** Generous, but finite: a read that hangs must still release the browser. */
export const maxDuration = 180;

const API = (process.env.SPT_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export async function POST(request: Request): Promise<Response> {
  const body = await request.text();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 170_000);

  try {
    const upstream = await fetch(`${API}/api/v1/chart-analyzer/analyze`, {
      method: "POST",
      headers: {
        "content-type": request.headers.get("content-type") ?? "application/json",
        cookie: request.headers.get("cookie") ?? "",
      },
      body,
      cache: "no-store",
      signal: controller.signal,
    });
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/json",
        "cache-control": "no-store",
      },
    });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "AbortError";
    return new Response(
      JSON.stringify({
        ok: false,
        error: {
          code: timedOut ? "analyzer_timeout" : "analyzer_unreachable",
          message: timedOut
            ? "The read took longer than three minutes. Try again with a smaller screenshot."
            : "The analysis service is unreachable.",
        },
      }),
      { status: timedOut ? 504 : 502, headers: { "content-type": "application/json" } },
    );
  } finally {
    clearTimeout(timer);
  }
}
