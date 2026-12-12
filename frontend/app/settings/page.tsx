import type { Metadata } from "next";
import { PolicyView } from "@/components/policy-view";

export const metadata: Metadata = { title: "Policy · PR Sentinel" };

export default function SettingsPage() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 px-6 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Active risk policy</h1>
        <p className="text-sm text-muted-foreground">
          Read-only. The policy is configured on the server and snapshotted, with its hash, into
          every analysis. Values are initial experimental settings, not industry standards.
        </p>
      </header>
      <PolicyView />
    </main>
  );
}
