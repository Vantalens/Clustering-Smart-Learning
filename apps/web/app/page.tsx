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
        <p>Web、API、Worker、公共契约和内存模式 K-Means 后端运行时已建立。</p>
        <p className="muted">正式可视化工作台、账号和持久化仍在后续任务；页面不自行计算算法事实。</p>
      </section>
    </main>
  );
}
