import { SiteHeader } from "../../components/site-shell";
export default function DatabaseLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      <SiteHeader />
      <main className="site-width classic-pages pb-8">{children}</main>
    </>
  );
}
