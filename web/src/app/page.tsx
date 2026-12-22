import { Suspense } from "react";
import { Landing } from "./landing";

export default function Page() {
  return (
    <Suspense fallback={<main id="main" className="min-h-screen" />}>
      <Landing />
    </Suspense>
  );
}
