"use client";

import { createContext, useContext, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface FindingNav {
  /** Display ids ("F3") that exist in this report. */
  known: ReadonlySet<string>;
  open: (displayId: string) => void;
}

const FindingNavContext = createContext<FindingNav>({ known: new Set(), open: () => {} });

export function FindingNavProvider({ value, children }: { value: FindingNav; children: ReactNode }) {
  return <FindingNavContext.Provider value={value}>{children}</FindingNavContext.Provider>;
}

export function useFindingNav(): FindingNav {
  return useContext(FindingNavContext);
}

/** A finding id that opens the finding detail sheet (plain text if the id is unknown). */
export function FindingLink({ id, className }: { id: string; className?: string }) {
  const nav = useFindingNav();
  if (!nav.known.has(id)) {
    return <span className={cn("font-mono text-xs", className)}>{id}</span>;
  }
  return (
    <button
      type="button"
      onClick={() => nav.open(id)}
      className={cn(
        "rounded border px-1 font-mono text-xs underline-offset-2 hover:bg-muted hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
        className,
      )}
      aria-label={`Open finding ${id}`}
    >
      {id}
    </button>
  );
}

export function FindingLinks({ ids }: { ids: string[] }) {
  if (ids.length === 0) return null;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {ids.map((id) => (
        <FindingLink key={id} id={id} />
      ))}
    </span>
  );
}
