/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./templates/**/*.html", "./*/forms.py", "./config/*.py", "./orders/models.py"],
  theme: {
    extend: {
      colors: {
        primary: { DEFAULT: "#111827", dark: "#000000", light: "#F1F5F9" },
      },
      fontFamily: {
        sans: ['"Noto Sans Thai"', "Sarabun", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
