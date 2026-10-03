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
        <Link className="button" href="/lab/demo">打开 K-Means 实验</Link>
      </nav>
      <section className="panel">
        <h2>当前工程状态</h2>
        <p>可在 K-Means 工作台编辑二维点并查看服务端生成的逐步帧。</p>
        <p className="muted">当前为本地内存演示。账号、历史恢复与其他算法仍在后续阶段。</p>
      </section>
    </main>
  );
}
