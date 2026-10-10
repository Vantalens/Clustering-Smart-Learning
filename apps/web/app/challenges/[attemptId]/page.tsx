import { ChallengeWorkspace } from "@/components/ChallengeWorkspace";

export default async function AttemptPage({ params }: { params: Promise<{ attemptId: string }> }) {
  const { attemptId } = await params;
  return <ChallengeWorkspace attemptId={attemptId} />;
}
