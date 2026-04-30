import { AppShell } from "@/components/app-shell";
import { ConfirmLiveDialog } from "@/components/confirm-live-dialog";
import { RiskControlPanel } from "@/components/risk-control-panel";

export default function SafetyPage() {
  return <AppShell><section className="grid gap-5 p-5 lg:grid-cols-[1fr_.8fr]"><RiskControlPanel /><ConfirmLiveDialog /></section></AppShell>;
}
