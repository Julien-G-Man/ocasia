import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { readFileSync, writeFileSync } from 'node:fs';

// Link previews are read without running JavaScript, so Clash pages need their own HTML.
const clashPreview = (html) => html
  .replace(/(property="og:image" content="[^"]*?)ocasia-blue-white-bg\.jpeg/, '$1clash-fist.jpg')
  .replace(/(name="twitter:image" content="[^"]*?)ocasia-blue-white-bg\.jpeg/, '$1clash-fist.jpg')
  .replace(/((?:property="og|name="twitter):title" content=")[^"]*/g, '$1Join a Clash on Ocasia!')
  .replace(/(property="og:image:alt" content=")[^"]*/, '$1Ocasia Clash, a live quiz battle');

// Served for /clash paths by the dev server here, and by the rewrite in vercel.json once built.
const clashPages = {
  name: 'clash-link-preview',
  transformIndexHtml: (html, ctx) => (ctx.originalUrl?.startsWith('/clash') ? clashPreview(html) : html),
  closeBundle() {
    writeFileSync('dist/clash.html', clashPreview(readFileSync('dist/index.html', 'utf8')));
  },
};

export default defineConfig({
  plugins: [react(), clashPages],
  server: {
    port: 3000,
    open: true,
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
  // Only VITE_ prefixed env vars are exposed to client code
  envPrefix: 'VITE_',
});
