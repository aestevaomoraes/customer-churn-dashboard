// Controle mínimo do Chrome via DevTools Protocol, sem dependências (Node 22+).
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const DOCS = fileURLToPath(new URL("../docs/", import.meta.url));
const TYPES = { ".html": "text/html; charset=utf-8", ".json": "application/json" };
const CHROME = [
  process.env.CHROME_PATH,
  "/usr/bin/google-chrome",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
].find((path) => path && existsSync(path));

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function until(check, what, timeout = 15000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    if (await check()) return;
    await sleep(50);
  }
  throw new Error("Tempo esgotado: " + what);
}

function serveDocs() {
  const server = createServer((req, res) => {
    const path = normalize(new URL(req.url, "http://x").pathname).replace(/^[\\/]+/, "") || "index.html";
    const file = join(DOCS, path);
    if (!file.startsWith(DOCS) || !existsSync(file)) return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream" }).end(readFileSync(file));
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

export async function launch() {
  if (!CHROME) throw new Error("Chrome não encontrado. Informe o caminho em CHROME_PATH.");
  const server = await serveDocs();
  const url = `http://127.0.0.1:${server.address().port}/`;
  const profile = mkdtempSync(join(tmpdir(), "churn-chrome-"));
  const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", "--no-first-run",
    "--user-data-dir=" + profile, "about:blank"], { stdio: "ignore" });
  const exited = new Promise((resolve) => chrome.once("exit", resolve));

  const portFile = join(profile, "DevToolsActivePort");
  const endpoint = () => (existsSync(portFile) ? readFileSync(portFile, "utf8").trim().split("\n") : []);
  await until(() => endpoint().length === 2, "abrir o Chrome", 30000);
  const [port, path] = endpoint();
  const ws = new WebSocket(`ws://127.0.0.1:${port}${path}`);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });

  let lastId = 0;
  const pending = new Map();
  const listeners = new Map();   // sessionId -> função
  ws.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (!message.id) return listeners.get(message.sessionId)?.(message.method, message.params);
    const { resolve, reject } = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) reject(new Error(message.error.message));
    else resolve(message.result);
  };
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    pending.set(++lastId, { resolve, reject });
    ws.send(JSON.stringify({ id: lastId, method, params, sessionId }));
  });

  // Cada página usa um contexto próprio, para o localStorage não vazar entre os testes.
  async function open({ width = 1280, height = 900, dark = false, block = [] } = {}) {
    const { browserContextId } = await send("Target.createBrowserContext");
    const { targetId } = await send("Target.createTarget", { url: "about:blank", browserContextId });
    const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
    const call = (method, params) => send(method, params, sessionId);
    const problems = [];
    listeners.set(sessionId, (method, p) => {
      if (method === "Runtime.consoleAPICalled" && ["error", "warning", "assert"].includes(p.type)) {
        problems.push("console: " + p.args.map((a) => a.value ?? a.description).join(" "));
      }
      if (method === "Runtime.exceptionThrown") {
        problems.push("exceção: " + (p.exceptionDetails.exception?.description ?? p.exceptionDetails.text));
      }
      if (method === "Log.entryAdded" && ["error", "warning"].includes(p.entry.level)) {
        problems.push("log: " + p.entry.text);
      }
      if (method === "Network.loadingFailed") problems.push("rede: " + p.errorText);
    });
    for (const domain of ["Page", "Runtime", "Log", "Network"]) await call(domain + ".enable");
    if (block.length) await call("Network.setBlockedURLs", { urls: block });
    await call("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });

    const page = {
      problems,
      async evaluate(expression) {
        const { result, exceptionDetails } = await call("Runtime.evaluate",
          { expression, awaitPromise: true, returnByValue: true });
        if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
        return result.value;
      },
      setSystemTheme: (value) => call("Emulation.setEmulatedMedia",
        { features: [{ name: "prefers-color-scheme", value }] }),
      async goto() {
        await call("Page.navigate", { url });
        await until(() => page.evaluate(`location.href !== "about:blank" && document.readyState === "complete"
          && ["app", "error"].some((id) => document.getElementById(id)?.hidden === false)`), "carregar a página");
      },
      async click(x, y) {
        for (const type of ["mousePressed", "mouseReleased"]) {
          await call("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
        }
      },
      close: () => send("Target.disposeBrowserContext", { browserContextId }),
    };
    await page.setSystemTheme(dark ? "dark" : "light");
    await page.goto();
    return page;
  }

  async function close() {
    await send("Browser.close").catch(() => {});
    await exited;
    server.close();
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
  return { open, close };
}
