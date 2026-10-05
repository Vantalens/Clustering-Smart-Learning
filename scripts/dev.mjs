// 本地开发入口：同时启动 API（内存模式）与 Web dev server。
// 用法：pnpm dev [-- --port <port> --hostname <host>]
// host/port 参数会原样转发给 next dev；API 固定使用 8000 端口。
import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);
const forward = [];
for (let i = 0; i < args.length; i += 1) {
  const arg = args[i];
  if (arg === "--port" || arg === "-p" || arg === "--hostname" || arg === "-H") {
    forward.push(arg, args[i + 1]);
    i += 1;
  } else if (arg.startsWith("--port=") || arg.startsWith("--hostname=")) {
    forward.push(arg);
  }
}

const isWindows = process.platform === "win32";
const options = { cwd: root, stdio: "inherit", shell: isWindows };

console.log("[dev] starting API on :8000 and web on :3000 (memory mode)");
const api = spawn("uv", ["run", "uvicorn", "app.main:app", "--app-dir", "apps/api", "--port", "8000"], options);
const web = spawn("pnpm", ["--filter", "@clustering/web", "dev", "--", ...forward], options);

let shuttingDown = false;
function shutdown(code) {
  if (shuttingDown) return;
  shuttingDown = true;
  api.kill("SIGTERM");
  web.kill("SIGTERM");
  process.exit(code);
}
process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));
api.on("exit", (code) => shutdown(code ?? 0));
web.on("exit", (code) => shutdown(code ?? 0));
