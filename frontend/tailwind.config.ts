import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        profit: "#35f59d",
        danger: "#ff4d5e",
        caution: "#facc15"
      }
    }
  },
  plugins: []
};
export default config;
