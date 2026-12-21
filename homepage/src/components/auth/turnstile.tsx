"use client";

import { useEffect, useRef } from "react";

/**
 * Cloudflare Turnstile widget (optional, free bot check).
 *
 * Rendered only when the API reports Turnstile configured (both site key and
 * secret set on the backend). The script is loaded once from
 * challenges.cloudflare.com (allowed by the CSP) and rendered explicitly into a
 * container; tokens are single-use, so the parent bumps `resetKey` after a
 * failed request to fetch a fresh one.
 */

type TurnstileApi = {
  render: (element: HTMLElement, options: Record<string, unknown>) => string;
  reset: (widgetId?: string) => void;
  remove: (widgetId?: string) => void;
};

const SCRIPT_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

function api(): TurnstileApi | undefined {
  return (window as unknown as { turnstile?: TurnstileApi }).turnstile;
}

function loadScript(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (api()) {
      resolve();
      return;
    }
    const existing = document.querySelector<HTMLScriptElement>("script[data-turnstile]");
    if (existing) {
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener("error", () => reject(new Error("turnstile load failed")), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = SCRIPT_SRC;
    script.async = true;
    script.defer = true;
    script.dataset.turnstile = "1";
    script.addEventListener("load", () => resolve(), { once: true });
    script.addEventListener("error", () => reject(new Error("turnstile load failed")), { once: true });
    document.head.appendChild(script);
  });
}

export function Turnstile({
  siteKey,
  onToken,
  resetKey = 0,
}: {
  siteKey: string;
  onToken: (token: string) => void;
  resetKey?: number;
}) {
  const container = useRef<HTMLDivElement>(null);
  const widgetId = useRef<string | null>(null);
  const onTokenRef = useRef(onToken);
  onTokenRef.current = onToken;

  useEffect(() => {
    let live = true;
    loadScript()
      .then(() => {
        if (!live || !container.current) return;
        const turnstile = api();
        if (!turnstile) return;
        if (widgetId.current) {
          turnstile.remove(widgetId.current);
          widgetId.current = null;
        }
        widgetId.current = turnstile.render(container.current, {
          sitekey: siteKey,
          theme: "dark",
          callback: (token: string) => onTokenRef.current(token),
          "expired-callback": () => onTokenRef.current(""),
          "error-callback": () => onTokenRef.current(""),
        });
      })
      .catch(() => onTokenRef.current(""));
    return () => {
      live = false;
      const turnstile = api();
      if (widgetId.current && turnstile) {
        try {
          turnstile.remove(widgetId.current);
        } catch {
          /* the widget is already gone (navigation) */
        }
      }
      widgetId.current = null;
    };
  }, [siteKey]);

  useEffect(() => {
    if (resetKey === 0) return;
    const turnstile = api();
    if (turnstile && widgetId.current) {
      turnstile.reset(widgetId.current);
      onTokenRef.current("");
    }
  }, [resetKey]);

  return (
    <div
      ref={container}
      role="group"
      aria-label="Human verification"
      className="flex min-h-[65px] justify-center"
    />
  );
}
