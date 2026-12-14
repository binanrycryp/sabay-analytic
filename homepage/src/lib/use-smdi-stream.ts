"use client";

/**
 * Optional live stream from the SMDI gateway.
 *
 * The chart works from the HTTP candles endpoint alone. This hook adds per-bar
 * pushes when a WebSocket endpoint is actually reachable, and reports that fact
 * instead of assuming it:
 *
 *   state "off"         → streaming not configured, the chart polls
 *   state "connecting"  → socket opened, subscribe not acknowledged yet
 *   state "live"        → gateway acknowledged the subscription
 *   state "blocked"     → the socket could not carry a subscription (no retry)
 *
 * Why a URL constant: Next.js rewrites proxy HTTP, not WebSocket upgrades. Point
 * `NEXT_PUBLIC_SPT_MD_WS` at a WS-capable proxy (or at the API directly when the
 * gateway allows anonymous reads in development) and the chart upgrades itself.
 */

import { useEffect, useRef, useState } from "react";
import type { SmdiCandle } from "@/lib/smdi";

export type StreamState = "off" | "connecting" | "live" | "blocked";

type WireCandle = {
  type: "candle_update" | "candle_closed";
  symbol: string;
  timeframe: string;
  open_time: number;
  open: string;
  high: string;
  low: string;
  close: string;
  volume?: string | null;
  is_closed: boolean;
};

function socketUrl(): string | null {
  const configured = process.env.NEXT_PUBLIC_SPT_MD_WS;
  if (configured) return configured;
  if (typeof window === "undefined") return null;
  // Same-origin default: correct when a WS-capable proxy sits in front.
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/api/desk/market-data/ws`;
}

function toCandle(message: WireCandle): SmdiCandle | null {
  const o = Number(message.open);
  const h = Number(message.high);
  const l = Number(message.low);
  const c = Number(message.close);
  if (![o, h, l, c].every(Number.isFinite)) return null;
  const volume = message.volume === null || message.volume === undefined ? null : Number(message.volume);
  return {
    t: Number(message.open_time),
    o,
    h,
    l,
    c,
    v: Number.isFinite(volume) ? volume : null,
  };
}

export function useSmdiStream(options: {
  symbol: string;
  timeframe: string;
  enabled?: boolean;
  onCandle: (candle: SmdiCandle, closed: boolean) => void;
}): { state: StreamState; lastEventAt: number | null } {
  const { symbol, timeframe, enabled = true, onCandle } = options;
  const [state, setState] = useState<StreamState>("off");
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);
  const handler = useRef(onCandle);
  handler.current = onCandle;

  useEffect(() => {
    if (!enabled) return;
    const url = socketUrl();
    if (!url) return;

    let disposed = false;
    let socket: WebSocket | null = null;
    let ping: number | null = null;
    let ackTimer: number | null = null;
    let gaveUp = false;

    const stop = () => {
      if (ping !== null) window.clearInterval(ping);
      if (ackTimer !== null) window.clearTimeout(ackTimer);
      ping = null;
      ackTimer = null;
      if (socket) {
        socket.onopen = null;
        socket.onmessage = null;
        socket.onerror = null;
        socket.onclose = null;
        try {
          socket.close();
        } catch {
          /* already closed */
        }
        socket = null;
      }
    };

    const block = () => {
      if (disposed || gaveUp) return;
      gaveUp = true;
      setState("blocked");
      stop();
    };

    const connect = () => {
      if (disposed) return;
      setState("connecting");
      try {
        socket = new WebSocket(url);
      } catch {
        block();
        return;
      }

      socket.onopen = () => {
        socket?.send(JSON.stringify({ action: "subscribe", symbol, timeframe }));
        // An open socket that never acknowledges is not streaming; do not leave
        // the UI claiming it is "connecting" forever.
        ackTimer = window.setTimeout(() => {
          if (!gaveUp) block();
        }, 3_000);
        ping = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ action: "ping" }));
        }, 20_000);
      };

      socket.onmessage = (event) => {
        let message: Record<string, unknown>;
        try {
          message = JSON.parse(String(event.data)) as Record<string, unknown>;
        } catch {
          return;
        }
        if (message.type === "feed_status" && message.status === "SUBSCRIBED") {
          if (ackTimer !== null) window.clearTimeout(ackTimer);
          ackTimer = null;
          setState("live");
          return;
        }
        if (message.type === "error") {
          block();
          return;
        }
        if (message.type === "candle_update" || message.type === "candle_closed") {
          const wire = message as unknown as WireCandle;
          if (wire.symbol !== symbol || wire.timeframe !== timeframe) return;
          const candle = toCandle(wire);
          if (candle) {
            setLastEventAt(Date.now());
            handler.current(candle, Boolean(wire.is_closed));
          }
        }
      };

      socket.onerror = () => {
        /* a close event follows; handled there */
      };

      socket.onclose = () => {
        // Any close before an acknowledged subscription means this endpoint
        // cannot carry the stream (a plain HTTP proxy, a 4401 on auth, …).
        block();
      };
    };

    connect();
    return () => {
      disposed = true;
      stop();
    };
  }, [symbol, timeframe, enabled]);

  return { state, lastEventAt };
}
