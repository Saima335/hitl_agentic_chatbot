import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HITL Chatbot",
  description: "LangGraph chatbot with Human-in-the-Loop tool approval",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-gray-950 text-gray-100 antialiased">{children}</body>
    </html>
  );
}