import { Sidebar } from "./sidebar";
import { Topbar } from "./topbar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return <div className="grid-bg flex min-h-screen bg-black"><Sidebar /><main className="min-w-0 flex-1"><Topbar />{children}</main></div>;
}
