/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Relative base: the same build works on Vercel, from `vite preview`, and offline from a laptop.
export default defineConfig({
  base: "./",
  define: {
    __BUILD_SHA__: JSON.stringify(process.env.GIT_SHA || process.env.VERCEL_GIT_COMMIT_SHA?.slice(0, 7) || "local"),
  },
  plugins: [react()],
  build: { target: "es2022" },
  test: { include: ["tests/unit/**/*.test.ts"], environment: "node" },
});
