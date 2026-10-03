import Link from "next/link";
import { ResearchSettings } from "@/components/ResearchSettings";

export default function ResearchSettingsPage() {
  return <main className="lab-shell">
    <Link className="back" href="/learn">← 返回学习首页</Link>
    <ResearchSettings />
  </main>;
}
