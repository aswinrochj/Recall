import { Suspense } from "react";
import { RequireAuth } from "@/components/auth";
import { Page, Skeleton } from "@/components/ui";
import { ModelView } from "./view";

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
        <ModelView />
      </RequireAuth>
    </Suspense>
  );
}
