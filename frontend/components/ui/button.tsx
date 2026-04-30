import { cn } from "@/components/ui/utils";

export function Button({ className, variant = "default", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "default" | "danger" | "ghost" }) {
  return <button className={cn("inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-profit disabled:opacity-50", variant === "danger" ? "bg-danger text-white hover:bg-red-500" : variant === "ghost" ? "bg-transparent text-zinc-300 hover:bg-zinc-800" : "bg-profit text-black hover:bg-emerald-300", className)} {...props} />;
}
