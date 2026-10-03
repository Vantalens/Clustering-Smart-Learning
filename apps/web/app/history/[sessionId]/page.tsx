import { HistoryView } from "@/components/HistoryView";

export default async function HistoryPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return <HistoryView sessionId={sessionId} />;
}
