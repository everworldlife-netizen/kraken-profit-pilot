import { Badge } from "./ui/badge";

export function ModeBadge({ mode }: { mode?: string }) {
  return <Badge tone={mode === "live" ? "danger" : "profit"}>{mode === "live" ? "LIVE MODE" : "PAPER MODE"}</Badge>;
}
