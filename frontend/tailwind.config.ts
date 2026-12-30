import type { Config } from "tailwindcss";
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: { extend: { colors: { paper: "#F8F6F1", ink: "#252525", clay: "#A65E47", line: "#D8D1C6", sand: "#EAE4DA", taupe: "#706A62", olive: "#626B53", brown: "#936C54", rose: "#C9A49B", champagne: "#E9D8BD" },
    fontFamily: { serif: ["Georgia", "Cambria", "Times New Roman", "serif"] } } },
  plugins: [],
} satisfies Config;
