/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0f172a",
        slate: "#475569",
        line: "#e2e8f0",
        accent: "#0ea5e9"
      }
    }
  },
  plugins: []
};
