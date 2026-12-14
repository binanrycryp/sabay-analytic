import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
const probe = async (label) => {
  await new Promise((r) => setTimeout(r, 1200));
  return p.evaluate((tag) => {
    const rail = [...document.querySelectorAll("aside")].find((a) => /LLM reasoning/i.test(a.innerText));
    const txt = rail?.innerText ?? "";
    const scanning = /scanning \d\/5/i.test(txt);
    const active = [...(rail?.querySelectorAll("li") ?? [])].filter((li) => /working|sending/i.test(li.innerText)).length;
    const status = (txt.match(/IDLE|READY|SCANNING [0-9]\/5/i) ?? ["-"])[0];
    return { tag, scanning, activeDesks: active, status };
  }, label);
};
const seq = [];
seq.push(await probe("on-open+1.2s"));
await new Promise((r) => setTimeout(r, 6000));
seq.push(await probe("on-open+7s"));
await p.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
seq.push(await probe("click+1.2s"));
await new Promise((r) => setTimeout(r, 1600));
seq.push(await probe("click+2.8s"));
await new Promise((r) => setTimeout(r, 16000));
seq.push(await probe("click+19s"));
console.log(JSON.stringify(seq));
await b.close();
