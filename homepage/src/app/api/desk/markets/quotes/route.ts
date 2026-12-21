/**
 * Shared quote cache in front of the desk API.
 *
 * Every open tab polls the quotes endpoint every 3 seconds. Passing each poll
 * straight through means N viewers → N requests to the Python API (and a wake-up
 * for every single one), which is the first thing to fall over when a lot of
 * people are online at once. This handler keeps one tiny in-memory cache with a
 * short TTL and a single-flight fetch, so a burst of viewers collapses into one
 * upstream request per ~1.5 s while every browser still gets a fresh answer.
 *
 * The payload is public market data (no cookies involved), and the browser is
 * told not to cache it — freshness is managed here, not in the HTTP cache.
 */

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const API = (process.env.SPT_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const UPSTREAM = `${API}/api/v1/markets/quotes`;
const TTL_MS = 1500;

type Cached = { at: number; status: number; body: string };
let cache: Cached | null = null;
let inflight: Promise<Cached> | null = null;

async function fetchUpstream(): Promise<Cached> {
  const response = await fetch(UPSTREAM, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  const body = await response.text();
  return { at: Date.now(), status: response.status, body };
}

function jsonResponse(entry: Cached): Response {
  return new Response(entry.body, {
    status: entry.status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store, max-age=0",
    },
  });
}

export async function GET(): Promise<Response> {
  const now = Date.now();
  if (cache && now - cache.at < TTL_MS) {
    return jsonResponse(cache);
  }

  if (!inflight) {
    inflight = fetchUpstream()
      .then((entry) => {
        if (entry.status === 200) cache = entry;
        return entry;
      })
      .finally(() => {
        inflight = null;
      });
  }

  try {
    return jsonResponse(await inflight);
  } catch {
    // Upstream unreachable: serve the last good snapshot briefly rather than
    // failing every open tab at once; the client keeps its honest `live: false`
    // handling when the payload itself says the feed is down.
    if (cache && Date.now() - cache.at < 15_000) {
      return jsonResponse(cache);
    }
    return new Response(
      JSON.stringify({
        ok: false,
        error: { code: "upstream_unreachable", message: "Market feed unreachable." },
      }),
      {
        status: 502,
        headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
      },
    );
  }
}
