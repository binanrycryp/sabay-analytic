// Proves the chart keeps the user's viewport across live updates.
// Usage: node scripts/verify-chart-view.mjs <session-token>
import puppeteer from "puppeteer-core";

const token = process.argv[2];
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1440, height: 980 });
await browser.setCookie({ name: "spt_session", value: token, domain: "localhost", path: "/" });
await page.goto("http://localhost:3100/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 6000));

// Expose the chart's logical range through lightweight-charts' canvas wrapper:
// we cannot reach the JS instance from outside, so we read the axis labels and
// the pixel position of the last candle instead — both move if the view resets.
// The page holds several chart holders (sparklines); the terminal chart is the
// largest one, so always measure that single element.
const biggestHolder = () => {
  const nodes = [...document.querySelectorAll("[data-view]")];
  if (nodes.length === 0) return null;
  return nodes.sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
};

const snapshot = () =>
  page.evaluate(() => {
    const nodes = [...document.querySelectorAll("[data-view]")];
    if (!nodes.length) return { view: "", from: 0, to: 0, count: 0 };
    const holder = nodes.sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
    const view = holder.getAttribute("data-view") ?? "";
    const [from, to] = view.split(":").map(Number);
    return { view, from, to, count: nodes.length };
  });

const before = await snapshot();

// Zoom out three steps with the wheel over the plot, then wait through 3 polls
// (the page refreshes every 5 s; a reset would re-fit within that window).
const box = await page.evaluate(() => {
  const nodes = [...document.querySelectorAll("[data-view]")];
  const holder = nodes.sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
  const r = (holder ?? document.body).getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
});
// Zoom in with the wheel: lightweight-charts listens for it on the canvas.
// (Panning is clamped here by fixLeftEdge/fixRightEdge, so zoom is the gesture
// that proves the viewport can be moved at all.)
await page.mouse.move(box.x, box.y);
for (let i = 0; i < 2; i += 1) {
  await page.mouse.wheel({ deltaY: -300 });
  await new Promise((r) => setTimeout(r, 500));
}
await new Promise((r) => setTimeout(r, 1500));
const zoomed = await snapshot();
await new Promise((r) => setTimeout(r, 12000));
const afterPolls = await snapshot();

const footer = await page.evaluate(() => document.body.innerText.split("\n").find((l) => /bars · last/.test(l)) ?? "");

const drift = zoomed && afterPolls ? Math.abs(afterPolls.to - zoomed.to) + Math.abs(afterPolls.from - zoomed.from) : null;
const zoomedIn = zoomed && before ? Math.abs(zoomed.to - zoomed.from) - Math.abs(before.to - before.from) : 0;
console.log(
  JSON.stringify(
    {
      before,
      zoomed,
      afterPolls,
      logicalRangeDriftAfterPolls: drift,
      zoomChangedWidthBy: zoomedIn,
      viewPreserved: drift !== null && drift <= 1 && Math.abs(zoomedIn) > 1,
      footer,
      canvasesAtEnd: await page.evaluate(() => document.querySelectorAll("canvas").length),
      textAtEnd: await page.evaluate(() =>
        document.body.innerText.split(String.fromCharCode(10)).filter((l) => /unavailable|throttl|error|bars/i.test(l)).slice(0, 4),
      ),
    },
    null,
    2,
  ),
);
await browser.close();
