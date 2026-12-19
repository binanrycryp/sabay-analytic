import { ImageResponse } from "next/og";

/**
 * Site-wide social card (/opengraph-image). Next wires it into the metadata of
 * every route that does not declare its own image, so a shared link shows the
 * brand mark, the promise and the coverage instead of a bare URL.
 */

export const alt = "SABAY Analytics — market analysis you can check";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const DESKS = [
  { name: "Technical", tone: "#38bdf8" },
  { name: "Fundamental", tone: "#a78bfa" },
  { name: "Sentiment", tone: "#f472b6" },
  { name: "News", tone: "#fb923c" },
  { name: "Risk", tone: "#f43f5e" },
  { name: "Signal", tone: "#f0b90b" },
];

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px 72px",
          background:
            "radial-gradient(90% 90% at 88% 0%, rgba(240,185,11,0.20), rgba(11,14,19,0) 58%), radial-gradient(70% 70% at 0% 100%, rgba(46,124,246,0.16), rgba(11,14,19,0) 62%), #0b0e13",
          color: "#f2f5f9",
          fontFamily: "sans-serif",
        }}
      >
        {/* brand row */}
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <div
            style={{
              width: 64,
              height: 64,
              borderRadius: 18,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              background: "linear-gradient(145deg, #17263f, #070c15)",
              border: "1px solid rgba(255,255,255,0.18)",
              color: "#f6c430",
              fontSize: 44,
              fontWeight: 800,
              letterSpacing: -2,
            }}
          >
            S
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span style={{ fontSize: 34, fontWeight: 800, letterSpacing: -0.5 }}>SABAY</span>
            <span style={{ width: 1, height: 26, background: "rgba(255,224,102,0.4)", transform: "rotate(14deg)" }} />
            <span
              style={{
                fontSize: 19,
                letterSpacing: 5,
                textTransform: "uppercase",
                color: "#ffe066",
                fontWeight: 600,
              }}
            >
              Analytics
            </span>
          </div>
        </div>

        {/* headline */}
        <div style={{ display: "flex", flexDirection: "column", gap: 20, maxWidth: 840 }}>
          <span
            style={{
              fontSize: 16,
              letterSpacing: 4,
              textTransform: "uppercase",
              color: "#98a3b0",
            }}
          >
            01 — Market analysis desk
          </span>
          <span style={{ fontSize: 68, fontWeight: 800, lineHeight: 1.06, letterSpacing: -2.4 }}>
            Market analysis
            <br />
            <span style={{ color: "#f6c430" }}>you can check.</span>
          </span>
          <span style={{ fontSize: 23, lineHeight: 1.5, color: "#b3bccb", maxWidth: 720 }}>
            Forex, bitcoin, gold and energy in one workspace. Licensed data, fixed rules,
            six desks — and no order execution.
          </span>
        </div>

        {/* desk chips + footer */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 24 }}>
          <div style={{ display: "flex", gap: 10 }}>
            {DESKS.map((desk) => (
              <div
                key={desk.name}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  padding: "9px 14px",
                  borderRadius: 999,
                  border: `1px solid ${desk.tone}55`,
                  background: `${desk.tone}1a`,
                  fontSize: 15,
                  letterSpacing: 1.5,
                  textTransform: "uppercase",
                  color: "#e4e9ef",
                }}
              >
                <span style={{ width: 8, height: 8, borderRadius: 8, background: desk.tone }} />
                {desk.name}
              </div>
            ))}
          </div>
          <span style={{ fontSize: 17, letterSpacing: 2, color: "#98a3b0", textTransform: "uppercase" }}>
            sabay analytics
          </span>
        </div>
      </div>
    ),
    size,
  );
}
