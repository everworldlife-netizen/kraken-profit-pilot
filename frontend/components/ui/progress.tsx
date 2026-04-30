export function Progress({ value }: { value: number }) {
  return <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800"><div className="h-full rounded-full bg-profit transition-all" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>;
}
