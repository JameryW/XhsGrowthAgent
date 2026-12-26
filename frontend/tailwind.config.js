/**
 * Atelier palette scales. Tailwind's stock cool slate / primary colours are
 * remapped to the warm-paper studio palette so legacy utility markup (settings
 * panels, review tools, badges, dialogs) inherits the same visual language
 * without rewriting every template class.
 */
const warmStone = {
  50: '#FEFCF9', 100: '#F7F5F0', 200: '#EFECE4', 300: '#DDD7CC', 400: '#BDB6A9',
  500: '#938C7F', 600: '#746E63', 700: '#595349', 800: '#423D35', 900: '#2D2A25', 950: '#1D1B18',
}
const cinnabar = {
  50: '#FDF1ED', 100: '#FCE2DC', 200: '#F8C7BD', 300: '#F2A498', 400: '#EA7E70',
  500: '#DF463D', 600: '#C73B33', 700: '#A7302A', 800: '#872A25', 900: '#6D2520', 950: '#3C100D',
}
const aubergine = {
  50: '#F7F3F8', 100: '#EDE6F0', 200: '#DBCEE2', 300: '#C2AED0', 400: '#A78EBD',
  500: '#8D73A6', 600: '#7D6492', 700: '#665177', 800: '#523F61', 900: '#43344E', 950: '#241A2B',
}
const pine = {
  50: '#EEF7F4', 100: '#DFF0EA', 200: '#C1E2D7', 300: '#95CDBD', 400: '#67B5A2',
  500: '#3F9985', 600: '#1F8876', 700: '#176B60', 800: '#17574F', 900: '#154942', 950: '#0A2925',
}
const saffron = {
  50: '#FDF8EC', 100: '#FAEFD6', 200: '#F4DCAA', 300: '#ECC577', 400: '#E2A84A',
  500: '#C08A35', 600: '#A7712B', 700: '#875722', 800: '#6C451F', 900: '#57381C', 950: '#301C0B',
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
        white: '#FFFEFB',
        black: '#24211D',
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
          pink: '#DE463D',
          pinkLight: '#F06A5E',
          pinkDark: '#B5342D',
          // Secondary accent — pine teal
          cyan: '#1F8876',
          cyanLight: '#53AD99',
          cyanDark: '#176557',
          // Tertiary accent — smoke aubergine
          purple: '#7D6492',
          purpleLight: '#A28AB5',
          purpleDark: '#5E4A6E',
          // Warm accent — saffron
          peach: '#C08A35',
          peachLight: '#DDAE61',
          peachDark: '#95671F',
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
          bg: '#F7F5F0',
          bgAlt: '#EEEBE4',
          panel: '#FFFEFB',
          panelAlt: '#FAF8F3',
          card: '#FFFEFB',
          cardHover: '#FAF8F3',
          border: 'rgba(48,43,35,0.11)',
          borderLight: 'rgba(48,43,35,0.13)',
          borderStrong: 'rgba(48,43,35,0.21)',
        },
        // Text colors for light theme
        text: {
          primary: '#24211D',
          secondary: '#504A42',
          tertiary: '#726B61',
          muted: '#8E877C',
          light: '#DDD7CC',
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
