import { Badge } from "./ui/badge";

export function SessionModeBadge({ mode }: { mode?: string }) {
  const tone = mode === "profit_hunt" ? "profit" : mode === "lock_gains" ? "caution" : "danger";
  return <Badge tone={tone}>{mode ?? "starting"}</Badge>;
}
