import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "@oc-brand/design/styles/tokens.css";
import "@oc-brand/design/styles/global.css";
import "./home.css";
import { HomeApplication } from "./HomeApplication";
import { queryClient } from "./api";

const root = document.getElementById("root");
if (!root) throw new Error("Account root element is missing");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <HomeApplication />
    </QueryClientProvider>
  </StrictMode>,
);
