/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#3D2930",
          900: "#4A323A",
          800: "#5A4048",
          700: "#6C5059",
        },
        sea: {
          400: "#CF7898",
          500: "#B9577C",
          600: "#98405F",
        },
        signal: {
          400: "#E3A78D",
          500: "#CF876B",
          600: "#B56B52",
        },
        mist: {
          50: "#38262D",
          100: "#4B353D",
          300: "#6F565E",
          400: "#91757D",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Georgia", "serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
      },
      backgroundImage: {
        horizon:
          "radial-gradient(ellipse 80% 50% at 12% -10%, rgba(224,170,187,0.32), transparent), radial-gradient(ellipse 60% 40% at 92% 12%, rgba(222,190,163,0.26), transparent), linear-gradient(180deg, #FFFDFC 0%, #FFF8F5 48%, #F8EEE9 100%)",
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
