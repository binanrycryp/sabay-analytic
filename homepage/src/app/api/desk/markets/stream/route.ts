/**
 * Streaming proxy for the desk market feed.
 *
 * Why this exists as a route handler instead of the `/api/desk/:path*` rewrite:
 * the rewrite path runs the body through Next's compression middleware, and a
 * gzipped server-sent-event stream is buffered until the connection closes —
 * the browser opens the stream but never receives an event. This handler
 * forwards the upstream body untouched and forbids transformation, so ticks
 * arrive as they happen.
 *
 * The backend still owns the only upstream provider connection (Biquote
 * SignalR); this is a pipe, not a second feed.
 */

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const API = (process.env.SPT_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export async function GET(request: Request): Promise<Response> {
  const incoming = new URL(request.url);
  const upstreamUrl = `${API}/api/v1/markets/stream${incoming.search}`;

  // Preserve the client address the Next server resolved, so the API's
  // per-client limits can tell viewers apart when it is configured to trust
  // proxy headers.
  const forwarded = request.headers.get("x-forwarded-for") ?? request.headers.get("x-real-ip") ?? "";
  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, {
      headers: {
        Accept: "text/event-stream",
        "Cache-Control": "no-cache",
        ...(forwarded ? { "X-Forwarded-For": forwarded } : {}),
      },
      cache: "no-store",
      signal: request.signal,
    });
  } catch {
    return new Response('event: error\ndata: {"message":"market feed unreachable"}\n\n', {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  }

  if (!upstream.ok || !upstream.body) {
    return new Response('event: error\ndata: {"message":"market feed unavailable"}\n\n', {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-store, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
      "Content-Encoding": "identity",
    },
  });
}
