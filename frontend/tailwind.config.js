/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#070B14",
          900: "#0B1220",
          800: "#121A2B",
          700: "#1A2438",
        },
        sea: {
          400: "#3DD6C3",
          500: "#1A9B8E",
          600: "#0F7A70",
        },
        signal: {
          400: "#F0B84A",
          500: "#E8A838",
          600: "#C98A1E",
        },
        mist: {
          50: "#F4F7FB",
          100: "#E8EEF6",
          300: "#A8B4C8",
          400: "#7A879C",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Georgia", "serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
      },
      backgroundImage: {
        horizon:
          "radial-gradient(ellipse 80% 50% at 50% -10%, rgba(26,155,142,0.28), transparent), radial-gradient(ellipse 60% 40% at 90% 20%, rgba(232,168,56,0.12), transparent), linear-gradient(180deg, #070B14 0%, #0B1220 45%, #121A2B 100%)",
      },
      keyframes: {
        fadeUp: {
          "0%": { opacity: "0", transform: "translateY(16px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        pulseGlow: {
          "0%, 100%": { opacity: "0.45" },
          "50%": { opacity: "0.8" },
        },
        drift: {
          "0%": { transform: "translateX(-4%)" },
          "100%": { transform: "translateX(4%)" },
        },
      },
      animation: {
        "fade-up": "fadeUp 0.7s ease-out forwards",
        "fade-up-delay": "fadeUp 0.7s ease-out 0.15s forwards",
        "fade-up-delay-2": "fadeUp 0.7s ease-out 0.3s forwards",
        "pulse-glow": "pulseGlow 4s ease-in-out infinite",
        drift: "drift 18s ease-in-out infinite alternate",
      },
    },
  },
  plugins: [],
};
