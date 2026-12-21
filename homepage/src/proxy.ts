import { NextRequest, NextResponse } from "next/server";

/**
 * Per-request CSP nonce (F-14 follow-up).
 *
 * The old policy allowed `script-src 'self' 'unsafe-inline'` because the root
 * layout ships two small inline boot scripts (theme + extension-attribute
 * strip) and Next injects its own hydration bootstrap. This proxy mints a fresh
 * nonce for every page request, puts it in the policy, and passes it to the
 * renderer via `x-nonce`; Next reads the policy from the request headers and
 * stamps the same nonce onto its own scripts, and the root layout stamps it on
 * the two boot scripts. With `'strict-dynamic'`, only scripts trusted by a
 * nonced script may load — an injected inline `<script>` no longer runs.
 *
 * `style-src` keeps `'unsafe-inline'` on purpose: the UI sets inline style
 * attributes in JSX (React `style={{...}}`), which nonces cannot cover.
 * `connect-src 'self'` keeps requests on this origin (/api/desk rewrite, SSE).
 */
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const isDev = process.env.NODE_ENV === "development";
  const csp = [
    "default-src 'self'",
    // Turnstile (optional bot check) loads one script and renders an iframe from
    // challenges.cloudflare.com; both origins are allowed only for that.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' https://challenges.cloudflare.com${isDev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "frame-src https://challenges.cloudflare.com",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    "connect-src 'self' ws: wss:",
    "media-src 'self' blob:",
    "manifest-src 'self'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
    ...(isDev ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      // Pages only: API rewrites, static chunks and metadata files do not need
      // a nonce and must not be slowed down by the proxy.
      source:
        "/((?!api|_next/static|_next/image|favicon.ico|icon.png|apple-icon.png|manifest.webmanifest|robots.txt|sitemap.xml).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
