/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        arena: {
          bg: "#070b14",
          surface: "#0f172a",
          border: "#1e293b",
          accent: "#22d3ee",
          violet: "#8b5cf6",
        },
      },
    },
  },
  plugins: [],
};
