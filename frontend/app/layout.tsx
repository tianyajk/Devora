import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Devora · 协作工作台",
  description: "查看本地开发环境的 API 与数据库连接状态",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
