import Link from "next/link";

import { HealthStatus } from "@/components/HealthStatus";

export default function HomePage() {
  return (
    <main className="shell">
      <p className="eyebrow">S0 · 工程基线</p>
      <h1>聚类智学</h1>
      <p className="lead">用可复现的实验过程，帮助学习者理解聚类算法如何做出判断。</p>
      <HealthStatus />
      <nav className="actions" aria-label="主要页面">
        <Link className="button primary" href="/learn">进入学习空间</Link>
        <Link className="button" href="/lab/demo">打开实验占位页</Link>
      </nav>
      <section className="panel">
        <h2>当前工程状态</h2>
        <p>Web、API、Worker 和公共契约入口已建立。K-Means 实验运行时将在后续任务中接入。</p>
        <p className="muted">本阶段不伪造学习数据、掌握度或算法结果。</p>
      </section>
    </main>
  );
}
