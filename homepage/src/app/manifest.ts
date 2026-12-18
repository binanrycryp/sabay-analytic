import type { MetadataRoute } from "next";

/**
 * Web app manifest — makes the desk installable on Android and desktop
 * ("Install app" / "Add to Home screen"): its own icon, standalone window and
 * the dark shell colour. Next serves this at /manifest.webmanifest.
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "SABAY Analytics",
    short_name: "SABAY",
    description:
      "Market analysis workspace for forex, bitcoin, gold and energy. Fixed rules, live candles and lifecycle-tracked signals.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#0b0e13",
    theme_color: "#0b0e13",
    categories: ["finance", "productivity"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
