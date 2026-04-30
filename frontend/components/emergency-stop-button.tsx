"use client";
import { ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { emergencyStop } from "@/lib/api";
import { Button } from "./ui/button";

export function EmergencyStopButton() {
  return <Button variant="danger" onClick={() => emergencyStop().then(() => toast.error("Emergency stop activated"))}><ShieldAlert size={16} /> Emergency Stop</Button>;
}
