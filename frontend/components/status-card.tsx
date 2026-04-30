import { Badge } from "./ui/badge";
import { Card } from "./ui/card";

export function StatusCard({ title, status, body }: { title: string; status: string; body: string }) {
  return <Card><div className="flex items-center justify-between"><h3 className="font-bold">{title}</h3><Badge tone={status.includes("danger") || status.includes("stop") ? "danger" : "profit"}>{status}</Badge></div><p className="mt-3 text-sm leading-6 text-zinc-400">{body}</p></Card>;
}
