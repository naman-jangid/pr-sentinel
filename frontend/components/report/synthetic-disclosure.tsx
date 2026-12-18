import { FlaskConical } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export function SyntheticDisclosure({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <Alert
      role="note"
      className="border-indigo-300 bg-indigo-50 text-indigo-950 dark:bg-indigo-950 dark:text-indigo-100"
    >
      <FlaskConical aria-hidden />
      <AlertTitle>Synthetic demo scenario: not a real pull request</AlertTitle>
      <AlertDescription className="text-indigo-950 dark:text-indigo-100">
        <p>The scanners and risk engine ran for real. These parts are simulated:</p>
        <ul className="mt-1 list-disc pl-5">
          {items.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
