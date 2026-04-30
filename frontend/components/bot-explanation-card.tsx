import { Card } from "./ui/card";

export function BotExplanationCard({ reason }: { reason?: string }) {
  return <Card className="border-profit/30"><div className="text-sm font-semibold text-profit">Current Decision</div><p className="mt-3 text-lg leading-7 text-zinc-100">{reason ?? "The bot is starting and waiting for the first market snapshot."}</p></Card>;
}
