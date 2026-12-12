import { ShieldCheck } from "lucide-react";
import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-6 py-3">
        <Link href="/" className="group flex items-center gap-2">
          <ShieldCheck aria-hidden className="size-5" />
          <span>
            <span className="block text-sm font-semibold tracking-tight">PR Sentinel</span>
            <span className="block text-xs text-muted-foreground">
              Don&apos;t just scan code. Understand the risk.
            </span>
          </span>
        </Link>
        <nav aria-label="Main" className="flex items-center gap-1 text-sm">
          <Link
            href="/"
            className="rounded-md px-2 py-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            Analyze
          </Link>
          <Link
            href="/settings"
            className="rounded-md px-2 py-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            Policy
          </Link>
        </nav>
      </div>
    </header>
  );
}
