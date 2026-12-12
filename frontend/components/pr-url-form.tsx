import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** Placeholder form: submission is intentionally not wired up yet. */
export function PrUrlForm() {
  return (
    <div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          type="url"
          disabled
          aria-label="Pull request URL"
          placeholder="https://github.com/owner/repo/pull/123"
          className="h-10 sm:flex-1"
        />
        <Button disabled className="h-10">
          Analyze PR
        </Button>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">
        Analysis submission is being wired up — available in the next build.
      </p>
    </div>
  );
}
