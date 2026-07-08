import { Sidebar } from "@/components/sidebar"

export default function ModulesLayout({ children }: { children: React.ReactNode }) {
  return <Sidebar>{children}</Sidebar>
}
