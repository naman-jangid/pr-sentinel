import { formatCurrency } from "quickfmt-currency";

export function formatInvoiceAmount(amount: number, currency: string): string {
  return formatCurrency(amount, currency);
}
