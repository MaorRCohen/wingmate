import "@fontsource/rubik/500.css";
import "@fontsource/rubik/700.css";
import "@fontsource/assistant/400.css";
import "@fontsource/assistant/600.css";
import "./index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("The page has no #root element");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
