import { defineConfig } from 'vite';

// in dev, room sockets go to `wrangler dev` on :8787
export default defineConfig({ server: { proxy: { '/ws': { target: 'ws://localhost:8787', ws: true } } } });
