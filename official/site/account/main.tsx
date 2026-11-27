import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import { reveal, startLanguage } from "../src/i18n.js";
import "./account.css";
import { HomeApplication } from "./HomeApplication";
import { ShareApplication } from "./ShareApplication";
import { queryClient } from "./api";

startLanguage();
reveal();

const root = document.getElementById("root");
if (!root) throw new Error("Account root element is missing");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      {window.location.pathname.startsWith("/share/") ? <ShareApplication /> : <HomeApplication />}
    </QueryClientProvider>
  </StrictMode>,
);
