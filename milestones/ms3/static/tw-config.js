/* Tailwind (CDN build) settings for MAGYM Logistics.
   Loaded right after cdn.tailwindcss.com so utility classes such as
   bg-primary/10, text-base-content/60 and font-display work with the
   DaisyUI theme colours defined in style.css. */
window.tailwind = window.tailwind || {};
tailwind.config = {
    theme: {
        extend: {
            fontFamily: {
                sans: ['"Plus Jakarta Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                display: ['"Bricolage Grotesque"', '"Plus Jakarta Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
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
};
