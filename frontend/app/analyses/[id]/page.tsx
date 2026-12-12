import { Suspense } from "react";
import { AnalysisPage } from "@/components/analysis/analysis-page";
import { Skeleton } from "@/components/ui/skeleton";

async function Resolved({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AnalysisPage id={id} />;
}

export default function Page(props: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="mx-auto mt-12 h-40 w-full max-w-5xl" />}>
      <Resolved {...props} />
    </Suspense>
  );
}
