import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-nunito)",
          "var(--font-devanagari)",
          "var(--font-urdu)",
          "system-ui",
          "sans-serif",
        ],
        display: [
          "var(--font-nunito)",
          "system-ui",
          "sans-serif",
        ],
        mono: ["var(--font-mono)", "monospace"],
      },
      colors: {
        surface: {
          950: "#07090e",
          900: "#0c1018",
          800: "#131926",
          700: "#1c2538",
        },
      },
      boxShadow: {
        glow: "0 0 60px -15px rgba(245, 158, 11, 0.28)",
        "glow-indigo": "0 0 60px -15px rgba(99, 102, 241, 0.28)",
      },
    },
  },
  plugins: [],
};

export default config;
