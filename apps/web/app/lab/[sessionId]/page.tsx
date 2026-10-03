import Link from "next/link";
import { AlgorithmLab } from "@/components/AlgorithmLab";

export default async function LabPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return (
    <main className="lab-shell">
      <Link className="back" href="/">← 返回首页</Link>
      <AlgorithmLab sessionId={sessionId} />
    </main>
  );
}
