/**
 * Atelier palette scales. Tailwind's stock cool slate / primary colours are
 * remapped to the warm-paper studio palette so legacy utility markup (settings
 * panels, review tools, badges, dialogs) inherits the same visual language
 * without rewriting every template class.
 */
const warmStone = {
  50: '#F8FAFC', 100: '#F2F5F8', 200: '#E5EAF0', 300: '#CBD5E1', 400: '#94A3B8',
  500: '#64748B', 600: '#475569', 700: '#334155', 800: '#1E2530', 900: '#161B22', 950: '#0F1318',
}
// Warm terracotta is reserved for alerts and destructive actions.
const cinnabar = {
  50: '#FDEDEB', 100: '#FADAD6', 200: '#F5BDB6', 300: '#EB978D', 400: '#DC7266',
  500: '#C95447', 600: '#B44C43', 700: '#963C34', 800: '#7B322C', 900: '#662A25', 950: '#371411',
}
// Legacy violet utilities now inherit the primary cerulean harbor-blue scale.
const aubergine = {
  50: '#EFF8FC', 100: '#E0F1F8', 200: '#BCE2F0', 300: '#89CCE5', 400: '#58B5D8',
  500: '#2E93BA', 600: '#14668A', 700: '#0E4F6C', 800: '#0D4058', 900: '#0B3246', 950: '#071F2C',
}
const pine = {
  50: '#EFFAF7', 100: '#DDF4EE', 200: '#B9E9DD', 300: '#86D8C5', 400: '#4FC3AB',
  500: '#259F89', 600: '#16796B', 700: '#116257', 800: '#0F4F47', 900: '#0C4039', 950: '#072622',
}
const saffron = {
  50: '#FEF9EE', 100: '#FDF3DF', 200: '#F7E0B0', 300: '#F0C571', 400: '#E4A842',
  500: '#C7851F', 600: '#A66510', 700: '#834E0A', 800: '#6A3F0B', 900: '#56340C', 950: '#2E1B05',
}

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    './index.html',
    './src/**/*.{vue,js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // Pure alabaster white and deep ink replace tinted legacy extremes.
        white: '#FFFFFF',
        black: '#111822',
        // Palette-wide remap of the stock scales used by legacy views.
        slate: warmStone,
        gray: warmStone,
        stone: warmStone,
        zinc: warmStone,
        neutral: warmStone,
        rose: cinnabar,
        red: cinnabar,
        pink: cinnabar,
        violet: aubergine,
        purple: aubergine,
        fuchsia: aubergine,
        indigo: aubergine,
        teal: pine,
        cyan: pine,
        emerald: pine,
        green: pine,
        sky: pine,
        blue: pine,
        amber: saffron,
        orange: saffron,
        yellow: saffron,
        // Studio palette — backed by CSS RGB variables so utility classes
        // follow all 4 selectable color schemes in both light and dark themes.
        neon: {
          // Primary accent
          pink: 'rgba(var(--studio-accent-rgb), <alpha-value>)',
          pinkLight: 'rgba(var(--studio-accent-rgb), <alpha-value>)',
          pinkDark: 'var(--studio-accent-ink)',
          // Secondary accent — pine/jade
          cyan: 'rgba(var(--studio-pine-rgb), <alpha-value>)',
          cyanLight: 'rgba(var(--studio-pine-rgb), <alpha-value>)',
          cyanDark: 'var(--studio-pine-ink)',
          // Tertiary accent — clay / secondary
          purple: 'rgba(var(--studio-plum-rgb), <alpha-value>)',
          purpleLight: 'rgba(var(--studio-plum-rgb), <alpha-value>)',
          purpleDark: 'var(--studio-plum-ink)',
          // Warm accent — gold / amber
          peach: 'rgba(var(--studio-gold-rgb), <alpha-value>)',
          peachLight: 'rgba(var(--studio-gold-rgb), <alpha-value>)',
          peachDark: 'var(--studio-gold-ink)',
          // Supporting colors
          blue: '#3A72A0',
          blueLight: '#6B9CC4',
          green: '#1E8264',
          greenLight: '#58B598',
          yellow: '#C48A26',
          yellowLight: '#E5B863',
          red: '#C4453B',
          redLight: '#E67A70',
        },
        // Light mode backgrounds
        light: {
          bg: '#F7F8FA',
          bgAlt: '#EEF1F5',
          panel: '#FFFFFF',
          panelAlt: '#F2F5F8',
          card: '#FFFFFF',
          cardHover: '#F2F5F8',
          border: 'rgba(17,24,34,0.09)',
          borderLight: 'rgba(17,24,34,0.12)',
          borderStrong: 'rgba(17,24,34,0.17)',
        },
        // Text colors for light theme
        text: {
          primary: '#111822',
          secondary: '#344254',
          tertiary: '#556477',
          muted: '#657487',
          light: '#CBD5E1',
        },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Monaco', 'Consolas', 'Liberation Mono', 'monospace'],
        sans: ['Inter', 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['Noto Serif SC', 'Source Han Serif SC', 'Songti SC', 'STSong', 'SimSun', 'Georgia', 'serif'],
      },
      boxShadow: {
        // Soft studio elevation — neutral-tinted, never neon-glow heavy.
        'studio-sm': '0 1px 2px rgba(var(--studio-shadow-rgb),0.04), 0 8px 22px -14px rgba(var(--studio-shadow-rgb),0.12)',
        'studio-md': '0 2px 6px rgba(var(--studio-shadow-rgb),0.05), 0 20px 44px -24px rgba(var(--studio-shadow-rgb),0.2)',
        'studio-lg': '0 30px 64px -34px rgba(var(--studio-shadow-rgb),0.28)',
        // Legacy aliases driven by active palette RGB variables.
        'neon-pink': '0 0 8px rgba(var(--studio-accent-rgb),0.16)',
        'neon-pink-sm': '0 0 4px rgba(var(--studio-accent-rgb),0.2)',
        'neon-pink-lg': '0 0 12px rgba(var(--studio-accent-rgb),0.22)',
        'neon-cyan': '0 0 8px rgba(var(--studio-pine-rgb),0.16)',
        'neon-cyan-sm': '0 0 4px rgba(var(--studio-pine-rgb),0.2)',
        'neon-cyan-lg': '0 0 12px rgba(var(--studio-pine-rgb),0.22)',
        'neon-purple': '0 0 8px rgba(var(--studio-plum-rgb),0.16)',
        'neon-purple-sm': '0 0 4px rgba(var(--studio-plum-rgb),0.2)',
        'neon-purple-lg': '0 0 12px rgba(var(--studio-plum-rgb),0.22)',
        'neon-peach': '0 0 8px rgba(var(--studio-gold-rgb),0.16)',
      },
      // INF-07: semantic z-index layers — prefer these over z-[N] magic values.
      zIndex: {
        base: '0',
        sticky: '10',
        overlay: '20',
        dropdown: '40',
        modal: '50',
        toast: '60',
        chrome: '80',
        max: '100',
      },
      animation: {
        'pulse-glow': 'pulse-glow 3s ease-in-out infinite',
        'spin-slow': 'spin 3s linear infinite',
        'float-slow': 'float 6s ease-in-out infinite',
        'gradient-flow': 'gradient-flow 6s ease infinite',
      },
      keyframes: {
        'pulse-glow': {
          '0%, 100%': {
            boxShadow: '0 0 8px rgba(var(--studio-accent-rgb),0.18), 0 0 20px rgba(var(--studio-accent-rgb),0.08)',
            transform: 'scale(1)',
          },
          '50%': {
            boxShadow: '0 0 14px rgba(var(--studio-accent-rgb),0.26), 0 0 32px rgba(var(--studio-accent-rgb),0.12)',
            transform: 'scale(1.02)',
          },
        },
        'float': {
          '0%, 100%': { transform: 'translateY(0) rotate(0deg)' },
          '50%': { transform: 'translateY(-8px) rotate(2deg)' },
        },
        'gradient-flow': {
          '0%, 100%': { backgroundPosition: '0% 50%' },
          '50%': { backgroundPosition: '100% 50%' },
        },
      },
      transitionDuration: {
        '250': '250ms',
        '350': '350ms',
        '500': '500ms',
      },
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
        'gradient-conic': 'conic-gradient(from 180deg at 50% 50%, var(--tw-gradient-stops))',
        'shimmer-gradient': 'linear-gradient(90deg, transparent 0%, rgba(0,0,0,0.03) 50%, transparent 100%)',
      },
    },
  },
  plugins: [
    require('@tailwindcss/forms'),
  ],
}
