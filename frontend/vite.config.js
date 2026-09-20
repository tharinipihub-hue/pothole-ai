import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The development server is the single HTTPS-tunnel surface.  Browser requests
// to /api and /uploads stay same-origin and Vite forwards them to FastAPI.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5175,
    // A leading dot permits this controlled domain and all its Quick Tunnel subdomains.
    allowedHosts: [
      'eval-gaps-hometown-ships.trycloudflare.com',
      'bits-confidentiality-sapphire-female.trycloudflare.com',
      '.trycloudflare.com',
    ],
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
});
