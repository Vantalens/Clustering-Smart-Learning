// 本地开发入口：同时启动 API（内存模式）与 Web dev server。
// 用法：pnpm dev [-- --port <port> --hostname <host>]
// host/port 参数会原样转发给 next dev；API 固定使用 8000 端口。
import { spawn, spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { terminateProcessTree } from "./dev-process-tree.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const isWindows = process.platform === "win32";
const shell = isWindows ? "cmd" : "sh";
const shellFlag = isWindows ? "/c" : "-c";

function available(command) {
  const result = spawnSync(shell, [shellFlag, `${command} --version`], { stdio: "ignore" });
  return result.status === 0;
}

const missing = ["uv", "pnpm"].filter((command) => !available(command));
if (missing.length > 0) {
  console.error(`[dev] 找不到 ${missing.join(" 和 ")}，请确认它们已安装且在 PATH 中。`);
  console.error("[dev] 请将 Node.js、uv 和 pnpm 的安装目录加入 PATH。");
  console.error("[dev] 修改 PATH 后需要重新打开终端再运行 pnpm dev。");
  process.exit(1);
}

const args = process.argv.slice(2);
const forward = [];
function addOption(flag, value) {
  const valid = flag === "--port" || flag === "-p"
    ? /^[0-9]{1,5}$/.test(value ?? "") && Number(value) >= 1 && Number(value) <= 65535
    : /^[A-Za-z0-9.:[\]-]+$/.test(value ?? "");
  if (!valid) {
    console.error(`[dev] ${flag} 参数无效。`);
    process.exit(2);
  }
  forward.push(flag, value);
}
for (let i = 0; i < args.length; i += 1) {
  const arg = args[i];
  if (arg === "--") continue;
  if (arg === "--port" || arg === "-p" || arg === "--hostname" || arg === "-H") {
    addOption(arg, args[i + 1]);
    i += 1;
  } else if (arg.startsWith("--port=")) {
    addOption("--port", arg.slice("--port=".length));
  } else if (arg.startsWith("--hostname=")) {
    addOption("--hostname", arg.slice("--hostname=".length));
  } else {
    console.error(`[dev] 不支持的参数：${arg}`);
    process.exit(2);
  }
}

console.log("[dev] starting API on :8000 and web dev server (memory mode)");
console.log("[dev] 停止：在本窗口按 Ctrl+C");
const options = { cwd: root, stdio: "inherit", detached: !isWindows };
const api = isWindows
  ? spawn("cmd.exe", ["/d", "/s", "/c", "uv run uvicorn app.main:app --app-dir apps/api --port 8000"], options)
  : spawn("uv", ["run", "uvicorn", "app.main:app", "--app-dir", "apps/api", "--port", "8000"], options);
const web = isWindows
  ? spawn("cmd.exe", ["/d", "/s", "/c", `pnpm --filter @clustering/web dev ${forward.join(" ")}`], options)
  : spawn("pnpm", ["--filter", "@clustering/web", "dev", ...forward], options);
const children = [api, web];

let shuttingDown = false;
function shutdown(code) {
  if (shuttingDown) return;
  shuttingDown = true;
  process.exitCode = code;

  const active = new Set(children.filter((child) =>
    child.pid != null && child.exitCode == null && child.signalCode == null,
  ));
  if (active.size === 0) return;

  let killTimer;
  const onClose = (child) => {
    active.delete(child);
    if (active.size === 0) clearTimeout(killTimer);
  };
  for (const child of active) child.once("close", () => onClose(child));

  killTimer = setTimeout(() => {
    for (const child of active) terminateProcessTree(child, { signal: "SIGKILL" });
  }, 5_000);
  killTimer.unref();

  for (const child of active) terminateProcessTree(child);
}
process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));
api.on("exit", (code) => shutdown(code ?? 0));
web.on("exit", (code) => shutdown(code ?? 0));
api.on("error", (error) => {
  console.error(`[dev] API 启动失败：${error.message}`);
  shutdown(1);
});
web.on("error", (error) => {
  console.error(`[dev] Web 启动失败：${error.message}`);
  shutdown(1);
});
