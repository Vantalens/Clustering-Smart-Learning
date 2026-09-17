import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "聚类智学",
  description: "认知驱动的聚类算法智能教学与可视化实验平台",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
