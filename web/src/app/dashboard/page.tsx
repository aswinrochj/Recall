import { Suspense } from "react";
import { RequireAuth } from "@/components/auth";
import { Page, Skeleton } from "@/components/ui";
import { Dashboard } from "./view";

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
        <Dashboard />
      </RequireAuth>
    </Suspense>
  );
}
