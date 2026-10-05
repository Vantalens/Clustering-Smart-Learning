import { spawnSync } from "node:child_process";

export function terminateProcessTree(child, {
  platform = process.platform,
  signal = "SIGTERM",
  killProcess = (pid, processSignal) => process.kill(pid, processSignal),
  spawnSyncProcess = spawnSync,
} = {}) {
  if (child.pid == null || child.exitCode != null || child.signalCode != null) return;

  if (platform === "win32") {
    const args = ["/PID", String(child.pid), "/T"];
    if (signal === "SIGKILL") args.push("/F");
    const result = spawnSyncProcess(
      "taskkill",
      args,
      { stdio: "ignore", windowsHide: true },
    );
    if (result.error || (result.status !== 0 && result.status !== null)) child.kill(signal);
    return;
  }

  try {
    killProcess(-child.pid, signal);
  } catch {
    child.kill(signal);
  }
}
