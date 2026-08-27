import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Base "./" so the built assets work when the app is served from an S3
// bucket/CloudFront path rather than a domain root.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "dist",
  },
});
