/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        basin: '#0a0a0c',
        depth: '#030304',
        silver: '#b8b8bd',
        moonlight: '#f3f8f6',
        ember: '#f0a58f',
      },
      fontFamily: {
        display: ['Marcellus', 'Georgia', 'serif'],
        sans: ['"Alegreya Sans"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
