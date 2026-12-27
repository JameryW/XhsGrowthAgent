/**
 * Atelier palette scales. Tailwind's stock cool slate / primary colours are
 * remapped to the warm-paper studio palette so legacy utility markup (settings
 * panels, review tools, badges, dialogs) inherits the same visual language
 * without rewriting every template class.
 */
const warmStone = {
  50: '#F8FBFC', 100: '#EFF5F6', 200: '#DFEBEE', 300: '#C7DBE1', 400: '#9EBEC9',
  500: '#627782', 600: '#4F6875', 700: '#405E6B', 800: '#2E4855', 900: '#203642', 950: '#13242E',
}
// Warm terracotta is reserved for alerts and destructive actions.
const cinnabar = {
  50: '#FDF2EF', 100: '#FBE3DD', 200: '#F7C9C0', 300: '#F0A99B', 400: '#E58272',
  500: '#D56452', 600: '#B94D3D', 700: '#993C30', 800: '#7D3229', 900: '#672B24', 950: '#37130F',
}
// Legacy violet utilities now inherit the primary harbor-blue scale.
const aubergine = {
  50: '#F0F9FC', 100: '#DFF2F8', 200: '#BEE5F1', 300: '#91D1E5', 400: '#5FB7D4',
  500: '#3899BB', 600: '#267D9F', 700: '#1D6581', 800: '#18516A', 900: '#123E53', 950: '#0C2838',
}
const pine = {
  50: '#EFFAF6', 100: '#DCF5ED', 200: '#BDEBDD', 300: '#8ADCC8', 400: '#55C4AD',
  500: '#2FA58F', 600: '#1F8876', 700: '#1A6E61', 800: '#18594F', 900: '#154A42', 950: '#0B2925',
}
const saffron = {
  50: '#FDF9EE', 100: '#FBF1D8', 200: '#F6E1AA', 300: '#EDC96E', 400: '#E4B04A',
  500: '#CC8F27', 600: '#AE711C', 700: '#8C581A', 800: '#70461D', 900: '#5A391A', 950: '#301E0B',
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
        // Paper-white and warm-black replace pure #fff/#000 across legacy UI.
        white: '#FFFEFC',
        black: '#17272F',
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
        // Studio palette — cinnabar, pine and amber on warm paper.
        // Legacy `neon-*` names are kept so existing components inherit the
        // refreshed palette without a risky class-by-class migration.
        neon: {
          // Primary accent — cinnabar
          pink: '#1D6A8A',
          pinkLight: '#2B86A8',
          pinkDark: '#15526E',
          // Secondary accent — pine teal
          cyan: '#247A6D',
          cyanLight: '#3FA391',
          cyanDark: '#155C51',
          // Tertiary accent — smoke aubergine
          purple: '#AD5B4E',
          purpleLight: '#CE8172',
          purpleDark: '#873E34',
          // Warm accent — saffron
          peach: '#A66F1F',
          peachLight: '#D3A14E',
          peachDark: '#7A500F',
          // Supporting colors
          blue: '#4C78A8',
          blueLight: '#7A9EC6',
          green: '#2E8B67',
          greenLight: '#64B393',
          yellow: '#C99A35',
          yellowLight: '#E4BC67',
          red: '#D63E36',
          redLight: '#EE766D',
        },
        // Light mode backgrounds
        light: {
          bg: '#F5F7F4',
          bgAlt: '#EAF0EC',
          panel: '#FFFEFC',
          panelAlt: '#F4F8F6',
          card: '#FFFEFC',
          cardHover: '#F4F8F6',
          border: 'rgba(23,50,62,0.13)',
          borderLight: 'rgba(23,50,62,0.15)',
          borderStrong: 'rgba(23,50,62,0.24)',
        },
        // Text colors for light theme
        text: {
          primary: '#17272F',
          secondary: '#40565F',
          tertiary: '#5F747C',
          muted: '#7F9299',
          light: '#C7DBE1',
        },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Monaco', 'Consolas', 'Liberation Mono', 'monospace'],
        sans: ['Inter', 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['Noto Serif SC', 'Source Han Serif SC', 'Songti SC', 'STSong', 'SimSun', 'Georgia', 'serif'],
      },
      boxShadow: {
        // Soft studio elevation — warm-tinted, never neon-glow heavy.
        'studio-sm': '0 1px 2px rgba(47,35,20,0.04), 0 8px 24px -14px rgba(47,35,20,0.18)',
        'studio-md': '0 2px 4px rgba(47,35,20,0.04), 0 20px 48px -24px rgba(47,35,20,0.28)',
        'studio-lg': '0 30px 70px -32px rgba(47,35,20,0.42)',
        // Legacy aliases kept for older components.
        'neon-pink': '0 0 8px rgba(244,63,94,0.15)',
        'neon-pink-sm': '0 0 4px rgba(244,63,94,0.2)',
        'neon-pink-lg': '0 0 12px rgba(244,63,94,0.2)',
        'neon-cyan': '0 0 8px rgba(20,184,166,0.15)',
        'neon-cyan-sm': '0 0 4px rgba(20,184,166,0.2)',
        'neon-cyan-lg': '0 0 12px rgba(20,184,166,0.2)',
        'neon-purple': '0 0 8px rgba(139,92,246,0.15)',
        'neon-purple-sm': '0 0 4px rgba(139,92,246,0.2)',
        'neon-purple-lg': '0 0 12px rgba(139,92,246,0.2)',
        'neon-peach': '0 0 8px rgba(245,158,11,0.15)',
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
            boxShadow: '0 0 8px rgba(244,63,94,0.2), 0 0 20px rgba(244,63,94,0.1)',
            transform: 'scale(1)',
          },
          '50%': {
            boxShadow: '0 0 15px rgba(244,63,94,0.3), 0 0 35px rgba(244,63,94,0.15)',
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
