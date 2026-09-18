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
        <h2>后端运行时已接入</h2>
        <p>确定性 K-Means 可通过内存模式 API 初始化、单步运行、运行至终止并重置。</p>
        <p className="muted">正式 SVG 工作台尚未接入；页面不会自行生成聚类标签、中心或指标。</p>
      </section>
    </main>
  );
}
