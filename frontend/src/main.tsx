import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";

import "./main.css";
import { makeClient } from "./app/queryClient";
import { MENDEL_KINDS_KEY, readMendelKinds } from "./kinds";
import { KINDS_KEY, readKinds } from "./wiener/kinds";
import { routes } from "./app/router";

const client = makeClient();
// Wiener's words for its phases, read once before any screen needs them (audit 4, X7).
void client.prefetchQuery({ queryKey: KINDS_KEY, queryFn: readKinds, staleTime: Infinity });
void client.prefetchQuery({ queryKey: MENDEL_KINDS_KEY, queryFn: readMendelKinds, staleTime: Infinity });
const router = createBrowserRouter(routes);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
