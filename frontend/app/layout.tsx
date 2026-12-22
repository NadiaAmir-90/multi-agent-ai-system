import "./globals.css";
export const metadata = {
  title: "Loom Studio · Website builder",
  description: "Plan, review and preview your website in one conversation.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
