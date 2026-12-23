// Builds harbor/ui/app.js: one IIFE, components' CSS injected, no other files. harbor/page.py inlines it
// into the page at the shell's @parts:app slot, after the hand-written script. See docs/plan-frontend.md.
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [svelte({ compilerOptions: { css: "injected" } })],
  logLevel: "warn",
  build: {
    outDir: "../harbor/ui",
    emptyOutDir: false, // the tab files live there too
    copyPublicDir: false,
    target: "es2022",
    lib: {
      entry: "src/main.js",
      formats: ["iife"],
      name: "harborApp",
      fileName: () => "app.js",
    },
  },
});
