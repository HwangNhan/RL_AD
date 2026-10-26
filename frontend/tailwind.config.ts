import type { Config } from 'tailwindcss'

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        background: 'var(--surface-bg)',
        panel: 'var(--surface-panel)',
        hover: 'var(--surface-hover)',
        border: 'var(--surface-border)',
        primary: {
          DEFAULT: 'var(--action)',
          foreground: 'var(--ink)',
        },
        accent: {
          DEFAULT: 'var(--accent)',
          foreground: 'var(--on-action)',
        },
        success: 'var(--good)',
        warning: 'var(--warning)',
        critical: '#E11D48', // rose
        modeled: '#8B5CF6', // violet
        neutral: 'var(--muted)',
      }
    },
  },
  plugins: [],
} satisfies Config
