import assert from "node:assert/strict";
import test from "node:test";
import { terminateProcessTree } from "./dev-process-tree.mjs";

function fakeChild(pid, exitCode = null, signalCode = null) {
  const signals = [];
  return { child: { pid, exitCode, signalCode, kill: (signal) => signals.push(signal) }, signals };
}

test("Windows shutdown requests termination for the command shell and its descendants", () => {
  const { child } = fakeChild(321);
  const calls = [];

  terminateProcessTree(child, {
    platform: "win32",
    spawnSyncProcess: (...args) => {
      calls.push(args);
      return { status: 0 };
    },
  });

  assert.deepEqual(calls, [[
    "taskkill",
    ["/PID", "321", "/T"],
    { stdio: "ignore", windowsHide: true },
  ]]);
});

test("Windows forced shutdown adds the force flag", () => {
  const { child } = fakeChild(322);
  const calls = [];

  terminateProcessTree(child, {
    platform: "win32",
    signal: "SIGKILL",
    spawnSyncProcess: (...args) => {
      calls.push(args);
      return { status: 0 };
    },
  });

  assert.deepEqual(calls[0][1], ["/PID", "322", "/T", "/F"]);
});

test("Windows falls back to the direct child if taskkill fails", () => {
  const { child, signals } = fakeChild(323);

  terminateProcessTree(child, {
    platform: "win32",
    spawnSyncProcess: () => ({ status: 1 }),
  });

  assert.deepEqual(signals, ["SIGTERM"]);
});

test("POSIX shutdown signals the detached process group", () => {
  const { child } = fakeChild(654);
  const calls = [];

  terminateProcessTree(child, {
    platform: "linux",
    killProcess: (...args) => calls.push(args),
  });

  assert.deepEqual(calls, [[-654, "SIGTERM"]]);
});

test("a missing POSIX process group falls back to the direct child", () => {
  const { child, signals } = fakeChild(987);

  terminateProcessTree(child, {
    platform: "linux",
    killProcess: () => { throw new Error("process group already exited"); },
  });

  assert.deepEqual(signals, ["SIGTERM"]);
});

test("already stopped children are left alone", () => {
  const { child, signals } = fakeChild(123, 0);
  const calls = [];

  terminateProcessTree(child, {
    platform: "win32",
    spawnSyncProcess: (...args) => calls.push(args),
  });

  assert.deepEqual(calls, []);
  assert.deepEqual(signals, []);
});
