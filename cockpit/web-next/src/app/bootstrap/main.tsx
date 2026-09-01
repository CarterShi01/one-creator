import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "@/design/styles/framework.css";
import "@/design/styles/tokens.css";
import "@/design/styles/patternfly-theme.css";
import "@/design/styles/global.css";
import "@/floorplans/floorplans.css";
import "@/ui/patterns/patterns.css";
import "@/app/shell/cockpit-next-application.css";
import { App } from "@/app/App";
import { queryClient } from "@/query";

const root = document.getElementById("root");

if (!root) throw new Error("Cockpit Next root element is missing");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
