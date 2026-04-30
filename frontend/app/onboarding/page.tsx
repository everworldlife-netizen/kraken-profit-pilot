import { AppShell } from "@/components/app-shell";
import { SetupWizard } from "@/components/setup-wizard";

export default function OnboardingPage() {
  return <AppShell><section className="p-5"><SetupWizard /></section></AppShell>;
}
