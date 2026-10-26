// Tailwind for the shadcn/ui components (src/components/ui). Preflight (Tailwind's global reset) is off: the rest of the
// app is styled inline and must look exactly as before. shadcn's colour names map to Atlas's palette (styles/theme.js),
// dark only.
module.exports = {
  content: ["./src/**/*.{js,jsx}"],
  corePlugins: { preflight: false },
  theme: {
    extend: {
      colors: {
        background: "#121821",
        foreground: "#e8edf3",
        card: { DEFAULT: "#171f2b", foreground: "#e8edf3" },
        popover: { DEFAULT: "#1d2838", foreground: "#e8edf3" },
        primary: { DEFAULT: "#FFD757", foreground: "#121821" },      // Atlas gold
        secondary: { DEFAULT: "#1d2838", foreground: "#e8edf3" },
        muted: { DEFAULT: "#1d2838", foreground: "#8a98aa" },
        accent: { DEFAULT: "#48b8c8", foreground: "#121821" },       // Atlas cyan
        destructive: { DEFAULT: "#ff9a8f", foreground: "#121821" },
        success: { DEFAULT: "#7fd99b", foreground: "#121821" },
        border: "#243041",
        input: "#243041",
        ring: "#48b8c8"
      },
      borderRadius: { lg: "12px", md: "8px", sm: "6px" },
      fontFamily: { sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
                    display: ['"Roboto Condensed"', '"IBM Plex Sans"', "sans-serif"] }
    }
  },
  plugins: []
};
