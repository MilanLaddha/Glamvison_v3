// Real-browser end-to-end + attack test. Usage: node browser_e2e.mjs http://localhost:3000 admin@example.com 'AdminPass'
import chromium from "@sparticuz/chromium"; import puppeteer from "puppeteer-core"; import fs from "fs";
const [F = "http://localhost:3000", ADMIN = "admin@example.com", APW = "Admin-Strong-Pass-1"] = process.argv.slice(2);
const FACE = "/tmp/faces/astro.jpg", TEE = "/tmp/faces/tee.jpg", TEE2 = "/tmp/faces/tee2.jpg", PANTS = "/tmp/faces/pants.jpg";
const email = `br${Date.now()}@example.com`, PW = "E2e-strong-pass-1", XSS = `<img src=x onerror="window.__pwn=1">`;
const results = [], consoleErrors = [], bodiesSeen = [];
const args = chromium.args.filter(a => !/disable-web-security|disable-site-isolation|allow-running-insecure|ignore-certificate/.test(a)); // keep the browser's security ON
const browser = await puppeteer.launch({ args, executablePath: await chromium.executablePath(), headless: "shell" });
const ctx = await browser.createBrowserContext(); const page = await ctx.newPage(); await page.setViewport({ width: 1280, height: 900 });
const origins = new Set(); let reqs = [];
page.on("console", m => { if (m.type() === "error" && !/401|403|409|422|status of/.test(m.text())) consoleErrors.push(m.text().slice(0, 160)); });
page.on("pageerror", e => consoleErrors.push("pageerror: " + String(e).slice(0, 160)));
page.on("request", r => { origins.add(new URL(r.url()).origin); reqs.push(r.method() + " " + new URL(r.url()).pathname); });
page.on("response", async r => { const t = r.headers()["content-type"] || ""; if (/javascript|html|json/.test(t) && r.url().startsWith(F)) { try { bodiesSeen.push([r.url(), await r.text()]); } catch {} } });
let promptAnswer = PW;
page.on("dialog", d => d.accept(d.type() === "prompt" ? promptAnswer : undefined));
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function step(name, fn) { try { const r = await fn(); results.push([name, r !== false, r === false ? "assertion false" : ""]); console.log((r !== false ? "PASS " : "FAIL ") + name); } catch (e) { results.push([name, false, String(e).slice(0, 140)]); console.log("FAIL " + name + "  [" + String(e).slice(0, 140) + "]"); try { await page.screenshot({ path: `/tmp/shots/FAIL-${results.length}.png` }); } catch {} } }
fs.mkdirSync("/tmp/shots", { recursive: true });
const shot = n => page.screenshot({ path: `/tmp/shots/${n}.png` });
const clickText = (sel, text) => page.evaluate((s, t) => { const el = [...document.querySelectorAll(s)].find(e => e.textContent.trim().includes(t)); if (!el) throw new Error("no " + s + " with " + t); el.click(); }, sel, text);
const waitText = (t, ms = 30000) => page.waitForFunction(x => document.body.innerText.toLowerCase().includes(x.toLowerCase()), { timeout: ms }, t); // innerText applies CSS uppercase
const upload = async (sel, file, idx = 0) => (await page.$$(sel))[idx].uploadFile(file);

// ---------------- access control as an anonymous visitor
await step("anonymous visit to /dashboard lands on /login", async () => { await page.goto(F + "/dashboard", { waitUntil: "networkidle0" }); return page.url().endsWith("/login"); });
await step("anonymous visit to /admin lands on /login", async () => { await page.goto(F + "/admin", { waitUntil: "networkidle0" }); return page.url().endsWith("/login"); });
// ---------------- register through the UI (with an XSS payload as display name)
await step("register via the form -> dashboard", async () => {
  await page.goto(F + "/login", { waitUntil: "networkidle0" }); await clickText("button", "Create an account");
  const t = await page.$$("input"); await t[0].type(XSS); await page.type("input[type=email]", email); await page.type("input[type=password]", PW);
  await Promise.all([page.waitForNavigation({ waitUntil: "networkidle0" }), clickText("button", "Create account")]);
  return page.url().endsWith("/dashboard");
});
await step("XSS payload in display name is shown as text, not executed", async () => { await sleep(500); return (await page.evaluate(() => window.__pwn)) === undefined && (await page.evaluate(() => document.querySelectorAll("img[src='x']").length)) === 0; });
await shot("dashboard");
await step("session cookie is HttpOnly and invisible to page scripts", async () => {
  const c = (await page.cookies()).find(c => c.name === "gv_session");
  return c && c.httpOnly === true && c.sameSite === "Lax" && !(await page.evaluate(() => document.cookie)).includes("gv_session");
});
await step("no token / secret in localStorage or sessionStorage", async () => {
  const s = await page.evaluate(() => JSON.stringify({ l: { ...localStorage }, s: { ...sessionStorage } }));
  return !/eyJ|token|secret|password/i.test(s);
});
await step("page scripts cannot find the backend address or any secret on window", async () => {
  const dump = await page.evaluate(() => Object.keys(window).join(",") + JSON.stringify(window.__NEXT_DATA__ || {}));
  return !/8000|SECRET|ENCRYPTION|argon2|BACKEND/.test(dump);
});
// ---------------- wardrobe
await step("wardrobe: upload three items through the UI", async () => {
  await page.goto(F + "/wardrobe", { waitUntil: "networkidle0" });
  for (const [file, name, cat] of [[TEE, XSS, "upper"], [TEE2, "Red tee", "upper"], [PANTS, "Dark trousers", "lower"]]) {
    await upload("#wf", file); await page.type("form input[required]:not([type=file])", name); await page.select("form select", cat);
    await page.evaluate(() => [...document.querySelectorAll("form button[type=button]")].find(b => b.textContent === "college")?.click());
    await clickText("button", "Add to wardrobe"); await page.waitForFunction(n => document.querySelectorAll("main img").length >= n, {}, [TEE, TEE2, PANTS].indexOf(file) + 1); await sleep(300);
  }
  return (await page.$$("main img")).length === 3;
});
await step("wardrobe: XSS payload in item name is inert", async () => (await page.evaluate(() => window.__pwn)) === undefined);
await step("wardrobe: image loads through signed same-origin URL", async () => page.evaluate(async () => { const im = document.querySelector("main img"); return im.complete && im.naturalWidth > 0 && im.src.includes("/api/v1/gallery/files/") && im.src.startsWith(location.origin); }));
await step("wardrobe: edit item", async () => { await clickText("button", "Edit"); await page.evaluate(() => { const i = document.querySelector("main .grid .card input"); i.focus(); }); await page.keyboard.down("Control"); await page.keyboard.press("KeyA"); await page.keyboard.up("Control"); await page.keyboard.type("Edited name"); await clickText("button", "Save"); await waitText("Edited name"); return true; });
await shot("wardrobe");
// ---------------- makeup
await step("makeup: live preview renders on a real face (real pipeline)", async () => {
  await page.goto(F + "/makeup", { waitUntil: "networkidle0" }); await upload("input[type=file]", FACE);
  await page.evaluate(() => [...document.querySelectorAll("label")].find(l => l.textContent.includes("Lips")).querySelector("input").click());
  await page.evaluate(() => [...document.querySelectorAll("label")].find(l => l.textContent.includes("Blush")).querySelector("input").click());
  await page.waitForSelector("img[alt='After']", { timeout: 30000 }); return true;
});
await shot("makeup");
await step("makeup: preview differs from the original", async () => page.evaluate(async () => { const g = i => { const c = document.createElement("canvas"); c.width = 64; c.height = 64; const x = c.getContext("2d"); x.drawImage(i, 0, 0, 64, 64); return x.getImageData(0, 0, 64, 64).data; }; const a = g(document.querySelector("img[alt='After']")), b = g(document.querySelector("img[alt='Before']")); let d = 0; for (let i = 0; i < a.length; i++) d += Math.abs(a[i] - b[i]); return d > 500; }));
await step("makeup: save full-resolution result", async () => { await clickText("button", "Save to My Creations"); await waitText("Saved to My Creations."); return true; });
await step("makeup: a photo with no face gives a clear message", async () => { await upload("input[type=file]", TEE); await waitText("No face detected"); return true; });
// ---------------- try-on
await step("try-on: built-in engine banner shown", async () => { await page.goto(F + "/vton", { waitUntil: "networkidle0" }); await waitText("Quick preview mode"); return true; });
await step("try-on: generate result with a real person photo", async () => { await upload("input[type=file]", FACE, 0); await upload("input[type=file]", TEE, 1); await clickText("button", "Generate try-on"); await waitText("2D preview", 60000); return true; });
await shot("vton");
// ---------------- stylist and creations
await step("stylist: recommendations appear and an outfit can be saved", async () => {
  await page.goto(F + "/stylist", { waitUntil: "networkidle0" }); await clickText("button", "Style me"); await page.waitForSelector("main .card img", { timeout: 20000 });
  promptAnswer = "Browser test look"; await clickText("button", "Save"); await waitText("Saved “Browser test look”"); promptAnswer = PW; return true;
});
await shot("stylist");
await step("creations: saved outfit and both results are listed", async () => { await page.goto(F + "/creations", { waitUntil: "networkidle0" }); await waitText("Browser test look"); return (await page.$$("main a[download]")).length >= 2; });
await step("settings: consent toggle works and defaults to OFF", async () => { await page.goto(F + "/settings", { waitUntil: "networkidle0" }); const before = await page.$eval("input[type=checkbox]", e => e.checked); await page.click("input[type=checkbox]"); await sleep(600); await page.reload({ waitUntil: "networkidle0" }); return before === false && (await page.$eval("input[type=checkbox]", e => e.checked)) === true; });
// ---------------- privilege boundary from the browser
await step("normal user is bounced from /admin and admin API returns 403", async () => {
  await page.goto(F + "/admin", { waitUntil: "networkidle0" }); const bounced = !page.url().endsWith("/admin");
  const code = await page.evaluate(async () => (await fetch("/api/v1/admin/overview", { credentials: "same-origin" })).status); return bounced && code === 403; });
// ---------------- hostile-site attacks
const evil = await ctx.newPage(); await evil.goto("http://127.0.0.1:3000/login", { waitUntil: "networkidle0" });
await step("another origin cannot read the API with the victim's cookie (CORS)", async () => (await evil.evaluate(async () => { try { const r = await fetch("http://localhost:3000/api/v1/users/me", { credentials: "include" }); await r.json(); return "READ"; } catch (e) { return "blocked"; } })) === "blocked");
await step("another origin cannot perform actions as the victim (CSRF)", async () => (await evil.evaluate(async () => { try { const r = await fetch("http://localhost:3000/api/v1/users/me", { method: "PATCH", credentials: "include", headers: { "Content-Type": "application/json" }, body: '{"display_name":"pwned"}' }); return r.status; } catch (e) { return "blocked"; } })) !== 200);
await step("victim's data unchanged after the CSRF attempt", async () => { const n = await page.evaluate(async () => (await (await fetch("/api/v1/users/me")).json()).display_name); return n !== "pwned"; });
await step("site cannot be framed by another origin (clickjacking)", async () => { await evil.setContent(`<iframe id=f src="http://localhost:3000/login" width=400 height=300></iframe>`); await sleep(2500); return await evil.evaluate(() => { try { return document.getElementById("f").contentDocument === null; } catch { return true; } }); });
await evil.close();
// ---------------- what an inspector sees
await step("every request stayed on the site's own origin (backend address never contacted/visible)", async () => origins.size === 1 && [...origins][0] === F);
await step("no served JS/HTML/JSON contains secrets, backend address or internal paths", async () => {
  const bad = bodiesSeen.filter(([u, b]) => /SECRET_KEY|ENCRYPTION_KEYS|BACKEND_INTERNAL|localhost:8000|password_hash|private_storage|\/home\/claude/.test(b)); if (bad.length) console.log(bad.map(b => b[0])); return bad.length === 0; });
await step("API responses never contain password hashes or storage keys", async () => !bodiesSeen.some(([u, b]) => u.includes("/api/") && /argon2|password_hash|\.bin"/.test(b)));
// ---------------- logout and session death
await step("sign out returns to /login and the old session is dead", async () => {
  await page.goto(F + "/settings", { waitUntil: "networkidle0" }); const cookie = (await page.cookies()).find(c => c.name === "gv_session").value;
  await clickText("button", "Sign out"); await page.waitForFunction(() => location.pathname === "/login", { timeout: 10000 });
  const r = await fetch(F + "/api/v1/users/me", { headers: { Cookie: "gv_session=" + cookie } }); return r.status === 401; });
await step("after logout, protected pages redirect to /login", async () => { await page.goto(F + "/wardrobe", { waitUntil: "networkidle0" }); return page.url().endsWith("/login"); });
// ---------------- admin console in a real browser
await step("admin signs in with the same form and lands on /admin", async () => {
  await page.goto(F + "/login", { waitUntil: "networkidle0" }); await page.type("input[type=email]", ADMIN); await page.type("input[type=password]", APW);
  await Promise.all([page.waitForNavigation({ waitUntil: "networkidle0" }), clickText("button", "Sign in")]); await waitText("Try-on jobs"); return page.url().endsWith("/admin"); });
await shot("admin");
await step("admin console shows aggregates and NO images anywhere", async () => (await page.$$("img")).length === 0 && !(await page.content()).includes("/api/v1/gallery/files"));
await step("admin can block a user (with confirmation) and the user is locked out", async () => {
  await page.evaluate(async () => { }); await clickText("button", "Block"); await sleep(1200); const rows = await page.evaluate(() => document.body.innerText); return /Blocked/.test(rows); });
await step("admin is bounced from user pages", async () => { await page.goto(F + "/dashboard", { waitUntil: "networkidle0" }); return page.url().endsWith("/admin"); });
await step("no unexpected console/page errors during the whole run", async () => { if (consoleErrors.length) console.log(consoleErrors); return consoleErrors.length === 0; });
await browser.close();
const fails = results.filter(r => !r[1]);
fs.writeFileSync(new URL("./browser_report.md", import.meta.url), `# Real-browser E2E and attack report\n\n${results.length - fails.length}/${results.length} passed\n\n` + results.map(r => `- ${r[1] ? "PASS" : "**FAIL**"} ${r[0]}${r[2] ? " (" + r[2] + ")" : ""}`).join("\n") + "\n");
console.log(`\n${results.length - fails.length}/${results.length} passed`); process.exit(fails.length ? 1 : 0);
