import { z } from "zod";

/** Must stay identical to the backend PR URL pattern. Applied after trim. */
export const PR_URL_REGEX =
  /^https:\/\/github\.com\/[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\/[A-Za-z0-9._-]{1,100}\/pull\/[1-9][0-9]{0,6}(?:\/(?:files|commits|checks))?\/?$/;

export const prUrlSchema = z.object({
  prUrl: z
    .string()
    .trim()
    .min(1, "Enter a pull request URL.")
    .max(300, "URL is too long.")
    .regex(PR_URL_REGEX, "Enter a public GitHub pull request URL, e.g. https://github.com/owner/repo/pull/123"),
});

export type PrUrlValues = z.infer<typeof prUrlSchema>;
