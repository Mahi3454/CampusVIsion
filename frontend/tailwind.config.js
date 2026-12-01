/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        campus: {
          50: '#fbf2f3',
          100: '#f5e4e6',
          700: '#9e2338',
          800: '#851c30',
          900: '#681726',
        },
      },
    },
  },
  plugins: [],
}
