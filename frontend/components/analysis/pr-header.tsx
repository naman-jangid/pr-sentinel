import { Badge } from "@/components/ui/badge";
import { isSafeGithubUrl } from "@/lib/format";
import type { PRView } from "@/types/api";

export function PrHeader({ pr }: { pr: PRView }) {
  const isFixture = pr.source_type === "fixture";
  const ref =
    pr.owner && pr.repo && pr.number !== null ? `${pr.owner}/${pr.repo} #${pr.number}` : null;

  return (
    <header className="space-y-1">
      <h1 className="text-2xl font-semibold tracking-tight">{pr.title ?? "Pull request"}</h1>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
        {isFixture ? (
          <>
            <span>Demo scenario · {pr.scenario_key}</span>
            <Badge variant="outline">Synthetic</Badge>
          </>
        ) : ref ? (
          isSafeGithubUrl(pr.url) ? (
            <a
              href={pr.url}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-4 hover:text-foreground"
            >
              {ref}
            </a>
          ) : (
            <span>{ref}</span>
          )
        ) : null}
        {pr.author ? <span>by {pr.author}</span> : null}
        {pr.head_sha ? (
          <span className="font-mono text-xs">{pr.head_sha.slice(0, 7)}</span>
        ) : null}
      </div>
    </header>
  );
}
