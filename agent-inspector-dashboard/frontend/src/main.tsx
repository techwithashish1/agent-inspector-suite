import React from "react";
import ReactDOM from "react-dom/client";
import { HashRouter } from "react-router-dom";
import App from "./App";
import "./styles/theme.css";
import "./styles/app.css";

// HashRouter (not BrowserRouter) on purpose: this app is deployed as plain
// static files on S3. A path-based router needs the bucket/CloudFront
// configured to fall back to index.html for every route (S3 website hosting
// error document, or a CloudFront custom error response) - HashRouter needs
// none of that, so deep links and refreshes work with zero extra hosting
// config. Switch to BrowserRouter if you do set up that fallback.
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <HashRouter>
      <App />
    </HashRouter>
  </React.StrictMode>
);
