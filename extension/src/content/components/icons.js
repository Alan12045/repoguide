// Inline SVG icons. Colors come from CSS variables so they follow the theme.
RepoGuide.icons = Object.freeze({
  logo: (cls = "rg-logo") => `<svg class="${cls}" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <rect width="32" height="32" rx="9" fill="var(--rg-accent)"/>
    <path d="M9.5 11.5 6.5 16l3 4.5M22.5 11.5l3 4.5-3 4.5" stroke="var(--rg-on-accent)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="16" cy="16" r="4.2" stroke="var(--rg-on-accent)" stroke-width="2"/><path d="m19.2 19.2 2.6 2.6" stroke="var(--rg-on-accent)" stroke-width="2.2" stroke-linecap="round"/></svg>`,
  close: `<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3.72 3.72a.75.75 0 0 1 1.06 0L8 6.94l3.22-3.22a.749.749 0 0 1 1.06 1.06L9.06 8l3.22 3.22a.749.749 0 0 1-1.06 1.06L8 9.06l-3.22 3.22a.749.749 0 0 1-1.06-1.06L6.94 8 3.72 4.78a.75.75 0 0 1 0-1.06Z"/></svg>`,
  chat: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/><path d="M9 11h6M9 14h3.5"/></svg>`,
});
