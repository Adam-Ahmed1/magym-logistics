/* Tailwind utilities for MAGYM Logistics -> static/build/tailwind.css
   (these settings used to live in static/tw-config.js for the CDN build).
   The utilities use the DaisyUI theme colours defined in static/style.css,
   e.g. bg-primary/10 or text-base-content/60.
   Rebuild after adding classes: npm run build:css (see the README). */
module.exports = {
    // Every file that can contain a class name. A class that only appears
    // somewhere else (or is glued together from pieces) will not be built.
    content: ['./templates/**/*.html', './static/*.js', './*.py', './blueprints/**/*.py'],
    theme: {
        extend: {
            // The font lists live in static/style.css (--font-sans, --font-display),
            // which adds the Arabic fonts after the Latin ones.
            fontFamily: {
                sans: ['var(--font-sans)'],
                display: ['var(--font-display)'],
            },
            colors: {
                primary: 'oklch(var(--p) / <alpha-value>)',
                'primary-content': 'oklch(var(--pc) / <alpha-value>)',
                secondary: 'oklch(var(--s) / <alpha-value>)',
                'secondary-content': 'oklch(var(--sc) / <alpha-value>)',
                accent: 'oklch(var(--a) / <alpha-value>)',
                'accent-content': 'oklch(var(--ac) / <alpha-value>)',
                neutral: 'oklch(var(--n) / <alpha-value>)',
                'neutral-content': 'oklch(var(--nc) / <alpha-value>)',
                'base-100': 'oklch(var(--b1) / <alpha-value>)',
                'base-200': 'oklch(var(--b2) / <alpha-value>)',
                'base-300': 'oklch(var(--b3) / <alpha-value>)',
                'base-content': 'oklch(var(--bc) / <alpha-value>)',
                info: 'oklch(var(--in) / <alpha-value>)',
                success: 'oklch(var(--su) / <alpha-value>)',
                warning: 'oklch(var(--wa) / <alpha-value>)',
                error: 'oklch(var(--er) / <alpha-value>)',
            },
            borderRadius: {
                panel: '1.75rem',
            },
        },
    },
    plugins: [],
};
