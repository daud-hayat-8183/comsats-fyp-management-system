import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Light-first SaaS Design Tokens
        surface: {
          app: "#F5F7FB",
          card: "#FFFFFF",
          border: "#E8ECF3",
        },
        ink: {
          primary: "#172033",
          secondary: "#718096",
          muted: "#94A3B8",
        },
        brand: {
          indigo: "#4F46E5",
          purple: "#8065E8",
          lavender: "#EDE9FE",
          mint: "#DDF7EE",
          softBlue: "#E8F0FF",
        },
        // Remapped neutral-ink scale preserving existing semantic references cleanly
        navy: {
          50: "#F5F7FB",
          100: "#EDE9FE",
          200: "#E8ECF3",
          300: "#CBD5E1",
          400: "#94A3B8",
          500: "#718096",
          600: "#4F46E5",
          700: "#4338CA",
          800: "#1E293B",
          900: "#172033",
          950: "#0B1120",
        },
      },
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "Inter",
          "Segoe UI",
          "system-ui",
          "-apple-system",
          "sans-serif",
        ],
      },
      borderRadius: {
        card: "16px",
      },
      boxShadow: {
        card: "0 2px 8px rgba(15, 23, 42, 0.035)",
        "card-hover": "0 8px 24px rgba(15, 23, 42, 0.065)",
        popover: "0 12px 32px rgba(15, 23, 42, 0.09)",
      },
      transitionDuration: {
        180: "180ms",
      },
    },
  },
  plugins: [],
};

export default config;
