import type { AlgorithmId, TeachingAction } from "@clustering/contracts";

export interface TutorContext {
  algorithm: AlgorithmId;
  experimentId: string;
  experimentVersion: number;
  frameId: string;
  draft: boolean;
}

export function actionMatchesContext(action: TeachingAction, context: TutorContext | null): boolean {
  return !!context && !context.draft && action.experimentId === context.experimentId &&
    action.experimentVersion === context.experimentVersion && action.frameId === context.frameId;
}
