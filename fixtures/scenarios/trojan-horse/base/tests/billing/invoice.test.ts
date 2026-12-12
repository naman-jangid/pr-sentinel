import { describe, expect, it } from "vitest";
import { invoiceTotal, lineTotal } from "../../src/billing/invoice";

describe("invoice", () => {
  it("computes line totals", () => {
    expect(lineTotal({ description: "a", quantity: 2, unitPrice: 1.5 })).toBe(3);
  });

  it("sums lines", () => {
    expect(invoiceTotal([{ description: "a", quantity: 1, unitPrice: 2 }])).toBe(2);
  });
});
