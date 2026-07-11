import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Project Hope",
  description:
    "一个陪伴你理解自己、慢慢成长的AI伙伴。人生没有标准答案，但你不用独自寻找。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN" className="h-full">
      <body className="min-h-full flex flex-col bg-[#fafaf8] text-[#2d2d2a] antialiased">
        {children}
      </body>
    </html>
  );
}
