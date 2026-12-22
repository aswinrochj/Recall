import { Suspense } from "react";
import { RequireAuth } from "@/components/auth";
import { Page, Skeleton } from "@/components/ui";
import { SubjectView } from "./view";

export default function Route() {
  return (
    <Suspense
      fallback={
        <Page>
          <Skeleton />
        </Page>
      }
    >
      <RequireAuth>
        <SubjectView />
      </RequireAuth>
    </Suspense>
  );
}
