import { formatInvoiceAmount } from "./invoiceFormat";

export interface InvoiceLine {
  description: string;
  quantity: number;
  unitPrice: number;
}

export function lineTotal(line: InvoiceLine): number {
  return Math.round(line.quantity * line.unitPrice * 100) / 100;
}

export function invoiceTotal(lines: InvoiceLine[]): number {
  return lines.reduce((sum, line) => sum + lineTotal(line), 0);
}

export function renderInvoice(lines: InvoiceLine[], currency: string): string {
  const rows = lines.map(
    (line) => `${line.description} x${line.quantity}: ${formatInvoiceAmount(lineTotal(line), currency)}`,
  );
  rows.push(`Total: ${formatInvoiceAmount(invoiceTotal(lines), currency)}`);
  return rows.join("\n");
}
