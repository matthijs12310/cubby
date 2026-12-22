import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

// Makes one file, web/dashboard.js. dashboard/pages.py gives it a "?v=" mark, so it needs no other name after a change.
export default defineConfig({
  plugins: [svelte({ compilerOptions: { css: "injected" } })],
  build: {
    outDir: "../web",
    emptyOutDir: false,
    rollupOptions: {
      input: "src/main.js",
      output: { format: "iife", entryFileNames: "dashboard.js" },
    },
  },
});
