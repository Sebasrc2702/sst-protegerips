import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0F1A",
        sidebar: "#0E1422",
        panel: "#12192A",
        elevated: "#172036",
        field: "#090D16",
        border: "rgba(148, 163, 184, 0.14)",
        fieldborder: "#243049",
        ink: "#E6EDF7",
        muted: "#94A3B8",
        brand: {
          DEFAULT: "#0F766E",
          hover: "#0D9488",
          accent: "#2DD4BF",
          soft: "rgba(20, 184, 166, 0.12)",
          border: "rgba(45, 212, 191, 0.28)",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "-apple-system", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(0, 0, 0, 0.35)",
      },
    },
  },
  plugins: [],
};

export default config;
