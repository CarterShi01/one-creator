import React from "react";
import { createRoot } from "react-dom/client";
import "@ui5/webcomponents-react/dist/css/index.css";
import "../shared/base.css";
import "./ui5.css";
import { ThemeProvider } from "@ui5/webcomponents-react";
import { Ui5Poc } from "./Ui5Poc";

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider staticCssInjected>
      <Ui5Poc />
    </ThemeProvider>
  </React.StrictMode>,
);
