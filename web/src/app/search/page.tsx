import { Suspense } from "react";
import { RequireAuth } from "@/components/auth";
import { Page, Skeleton } from "@/components/ui";
import { SearchView } from "./view";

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
        <SearchView />
      </RequireAuth>
    </Suspense>
  );
}
