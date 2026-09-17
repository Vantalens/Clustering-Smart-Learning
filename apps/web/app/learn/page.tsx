import Link from "next/link";

export default function LearnPage() {
  return (
    <main className="shell">
      <Link className="back" href="/">← 返回首页</Link>
      <p className="eyebrow">学习空间</p>
      <h1>知识地图准备中</h1>
      <p className="lead">课程内容和掌握度投影将在公共 Schema 与学习闭环完成后接入。</p>
      <section className="panel">
        <h2>当前可做什么</h2>
        <p>你可以先从实验占位入口确认页面和 API 就绪状态。</p>
        <Link className="button primary" href="/lab/demo">前往实验占位页</Link>
      </section>
    </main>
  );
}
