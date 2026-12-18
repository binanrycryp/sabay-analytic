"use client";

import { useEffect } from "react";

/**
 * Registers the pass-through service worker in production builds only, so
 * Android Chrome offers "Install app" (the installed app gets its own icon and
 * a standalone window). Development is left unregistered to keep hot reloads
 * simple.
 */
export function PwaRegister() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production") return;
    if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;

    const register = () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        /* registration is an enhancement; the site works without it */
      });
    };

    if (document.readyState === "complete") register();
    else window.addEventListener("load", register, { once: true });

    return () => window.removeEventListener("load", register);
  }, []);

  return null;
}
