// 本地开发入口：同时启动 API（内存模式）与 Web dev server。
// 用法：pnpm dev [-- --port <port> --hostname <host>]
// host/port 参数会原样转发给 next dev；API 固定使用 8000 端口。
import { spawn, spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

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
  console.error("[dev] 本机参考路径：");
  console.error("  Node.js 26: C:\\Users\\Administrator\\AppData\\Local\\Programs\\nodejs");
  console.error("  uv:         D:\\KimiData\\daimon-bundle\\runtime\\uv");
  console.error("[dev] 修改 PATH 后需要重新打开终端再运行 pnpm dev。");
  process.exit(1);
}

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

console.log("[dev] starting API on :8000 and web on :3000 (memory mode)");
console.log("[dev] 停止：在本窗口按 Ctrl+C");
const options = { cwd: root, stdio: "inherit", shell: isWindows };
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
