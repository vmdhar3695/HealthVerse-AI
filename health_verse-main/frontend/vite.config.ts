import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv } from 'vite';

const frontendDirectory = fileURLToPath(new URL('.', import.meta.url));
const rootDirectory = fileURLToPath(new URL('..', import.meta.url));
const publicWebFields = [
  'VITE_FIREBASE_API_KEY',
  'VITE_FIREBASE_AUTH_DOMAIN',
  'VITE_FIREBASE_PROJECT_ID',
  'VITE_FIREBASE_APP_ID',
  'VITE_GOOGLE_MAPS_API_KEY',
];

export default defineConfig(({ mode }) => {
  const root = loadEnv(mode, rootDirectory, 'VITE_');
  const frontend = loadEnv(mode, frontendDirectory, 'VITE_');
  const devTarget = loadEnv(mode, frontendDirectory, 'HEALTHVERSE_DEV_API_TARGET').HEALTHVERSE_DEV_API_TARGET;
  return {
    define: Object.fromEntries(publicWebFields.map((field): [string, string] => [
      'import.meta.env.' + field,
      JSON.stringify(frontend[field] || root[field] || ''),
    ])),
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        '/api': {
          target: devTarget || 'http://127.0.0.1:8000',
          ws: true,
          configure(proxy) {
            proxy.on('error', (_error, _request, response) => {
              if (!response || !('writeHead' in response) || response.headersSent || response.writableEnded) return;
              response.writeHead(503, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
              response.end(JSON.stringify({ code: 'workspace_service_unavailable' }));
            });
          },
        },
      },
    },
  };
});
