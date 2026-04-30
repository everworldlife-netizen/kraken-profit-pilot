import { AppShell } from "@/components/app-shell";
import { Card } from "@/components/ui/card";

export default function SettingsPage() {
  return <AppShell><section className="space-y-5 p-5"><Card><h1 className="text-2xl font-black">Settings</h1><p className="mt-2 text-zinc-400">Store Kraken keys only in backend/.env. Never paste keys into the frontend. Use IP restrictions if available.</p></Card><Card><h2 className="mb-3 font-bold">Kraken API permissions</h2><ul className="space-y-2 text-sm text-zinc-300"><li>Query funds</li><li>Query open orders/trades</li><li>Create & modify orders</li><li>Cancel & close orders</li><li className="text-danger">Never enable withdrawals</li></ul></Card></section></AppShell>;
}
