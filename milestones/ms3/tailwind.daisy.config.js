/* DaisyUI components (btn, input, select, toggle, modal, table, ...) -> static/build/daisy.css
   Built the way DaisyUI's CDN file was: DaisyUI's own colours, its default light/dark
   themes as fallbacks under our magym themes (static/style.css), and no Tailwind reset.
   base.html loads it before style.css, which restyles some components; tailwind.css
   loads last. Rebuild with: npm run build:css (see the README). */
module.exports = {
    // Component classes are only written in templates and scripts (not in Python).
    content: ['./templates/**/*.html', './static/*.js'],
    corePlugins: { preflight: false },
    plugins: [require('daisyui')],
    daisyui: { themes: ['light', 'dark'], logs: false },
};
