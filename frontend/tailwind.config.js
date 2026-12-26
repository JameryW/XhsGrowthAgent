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
          bg: '#F8FAFC',      // Slate 50 - main background
          bgAlt: '#F1F5F9',   // Slate 100 - alternate
          panel: '#FFFFFF',   // White panels
          panelAlt: '#F8FAFC',
          card: '#FFFFFF',    // White cards
          cardHover: '#F1F5F9',
          border: 'rgba(0,0,0,0.06)',
          borderLight: 'rgba(0,0,0,0.1)',
          borderStrong: 'rgba(0,0,0,0.15)',
        },
        // Text colors for light theme
        text: {
          primary: '#1E293B',   // Slate 800
          secondary: '#475569', // Slate 600
          tertiary: '#64748B',  // Slate 500
          muted: '#94A3B8',     // Slate 400
          light: '#CBD5E1',     // Slate 300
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
