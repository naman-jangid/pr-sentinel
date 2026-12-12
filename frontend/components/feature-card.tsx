import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function FeatureCard({ title, children }: { title: string; children: string }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">{children}</CardContent>
    </Card>
  );
}
