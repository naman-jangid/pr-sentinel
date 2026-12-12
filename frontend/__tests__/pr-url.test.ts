import { describe, expect, it } from "vitest";
import { prUrlSchema } from "@/lib/pr-url";

const ok = (u: string) => prUrlSchema.safeParse({ prUrl: u }).success;

describe("prUrlSchema", () => {
  it.each([
    "https://github.com/owner/repo/pull/123",
    "  https://github.com/owner/repo/pull/123  ",
    "https://github.com/o/my.repo_x-y/pull/1/files",
    "https://github.com/owner/repo/pull/9999999/",
    "https://github.com/owner/repo/pull/5/checks",
    "https://github.com/owner/repo/pull/5/commits/",
  ])("accepts %s", (u) => expect(ok(u)).toBe(true));

  it.each([
    "",
    "http://github.com/owner/repo/pull/1",
    "https://gitlab.com/owner/repo/pull/1",
    "https://github.com/owner/repo/pull/0",
    "https://github.com/owner/repo/pull/12345678",
    "https://github.com/owner/repo/pull/1/other",
    "https://github.com/-owner/repo/pull/1",
    "https://github.com/owner/repo/issues/1",
    "https://github.com/owner/repo/pull/1?x=1",
    "https://github.com.evil.com/owner/repo/pull/1",
  ])("rejects %s", (u) => expect(ok(u)).toBe(false));
});
