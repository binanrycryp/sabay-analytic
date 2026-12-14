"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { deskApi } from "@/lib/desk-api";

export type Lang = "en" | "km";

const STORAGE_KEY = "spt-lang";

/**
 * Text translated once per session, keyed by target+source.
 *
 * The same headline is polled every minute, so a translation that has already
 * been paid for is never requested twice — neither here nor on the server, which
 * keeps its own cache for other tabs and other accounts.
 */
const memo = new Map<string, string>();

function key(target: Lang, text: string): string {
  return `${target}:${text}`;
}

/**
 * Khmer rendering for headlines and calendar labels.
 *
 * The original is always returned alongside, and the hook never returns a
 * fabricated string: an item the model could not translate stays in English and
 * `failed` says how many. That keeps a mistranslation from becoming the only copy
 * of a headline a trader reads.
 */
export function useTranslate(initial: Lang = "en") {
  const [lang, setLangState] = useState<Lang>(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [provider, setProvider] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const inflight = useRef<Set<string>>(new Set());

  useEffect(() => {
    const stored = typeof window === "undefined" ? null : window.localStorage.getItem(STORAGE_KEY);
    if (stored === "km" || stored === "en") setLangState(stored);
  }, []);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    if (typeof window !== "undefined") window.localStorage.setItem(STORAGE_KEY, next);
  }, []);

  /** Ask for anything in `texts` that is not already translated. */
  const ensure = useCallback(
    async (texts: string[]) => {
      if (lang === "en") return;
      const missing = Array.from(
        new Set(
          texts
            .map((text) => (text ?? "").trim())
            .filter((text) => text.length > 1)
            .filter((text) => !memo.has(key(lang, text)) && !inflight.current.has(key(lang, text))),
        ),
      ).slice(0, 24);
      if (!missing.length) return;

      missing.forEach((text) => inflight.current.add(key(lang, text)));
      setBusy(true);
      setError(null);
      try {
        const result = await deskApi.translate(missing, lang);
        missing.forEach((text, index) => {
          const value = result.items[index];
          if (typeof value === "string" && value.trim()) memo.set(key(lang, text), value);
        });
        // "cache" is not a translator: it means every string was already known, so
        // the label keeps naming the model that produced them.
        if (result.provider && result.provider !== "cache") setProvider(result.provider);
        if (result.failed) {
          setError(
            result.reason
              ? `${result.failed} item(s) stayed in English — ${result.reason}`
              : `${result.failed} item(s) stayed in English.`,
          );
        }
        setTick((value) => value + 1);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "translation unavailable");
      } finally {
        missing.forEach((text) => inflight.current.delete(key(lang, text)));
        setBusy(false);
      }
    },
    [lang],
  );

  /** The Khmer text for one string, or null while it is missing. */
  const tr = useCallback(
    (text: string | null | undefined): string | null => {
      if (!text) return null;
      if (lang === "en") return null;
      return memo.get(key(lang, text)) ?? null;
    },
    // `tick` is in the dependency list so a finished batch re-renders the page.
    [lang, tick],
  );

  return { lang, setLang, tr, ensure, busy, error, provider };
}
