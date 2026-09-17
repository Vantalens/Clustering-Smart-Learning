import Link from "next/link";

export default async function LabPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return (
    <main className="shell">
      <Link className="back" href="/">← 返回首页</Link>
      <p className="eyebrow">实验工作台</p>
      <h1>实验入口已建立</h1>
      <p className="lead">会话标识：<code>{sessionId}</code></p>
      <section className="panel">
        <h2>运行时尚未接入</h2>
        <p>后续 TASK-004 和 TASK-006 将补充公共 Schema 与确定性 K-Means 运行时。</p>
        <p className="muted">这里不会生成虚假的聚类标签、中心或指标。</p>
      </section>
    </main>
  );
}
