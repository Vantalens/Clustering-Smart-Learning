"use client";

import { useEffect, useState } from "react";

import type { HealthResponse } from "@clustering/contracts";

import { healthLabel } from "@/lib/health";

type HealthState = "loading" | "ready" | "error";

export function HealthStatus() {
  const [state, setState] = useState<HealthState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
    fetch(`${baseUrl}/health/ready`)
      .then(async (response) => {
        if (!response.ok) throw new Error("health request failed");
        return (await response.json()) as HealthResponse;
      })
      .then((payload) => {
        setHealth(payload);
        setState("ready");
      })
      .catch(() => setState("error"));
  }, []);

  return (
    <div className={`health health-${state}`} role="status" aria-live="polite">
      <span className="status-dot" aria-hidden="true" />
      <span>{healthLabel(state)}</span>
      {health && <small>模式：{health.mode} · trace_id：{health.trace_id}</small>}
    </div>
  );
}
