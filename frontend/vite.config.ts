/**
 * FloodCanTho - Frontend Build Configuration
 *
 * React + TypeScript + Vite + Tailwind CSS
 *
 * Development frontend: http://localhost:3000
 * Development backend:  http://127.0.0.1:8000
 */

import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';

import { fileURLToPath } from 'node:url';

import { defineConfig } from 'vite';


// ==================================================
// 01. APPLICATION CONFIGURATION
// ==================================================

const ROOT_DIR = fileURLToPath(
  new URL('.', import.meta.url),
);

const FRONTEND_HOST = 'localhost';

const FRONTEND_PORT = 3000;

const BACKEND_TARGET = 'http://127.0.0.1:8000';


// ==================================================
// 02. VITE CONFIGURATION
// ==================================================

export default defineConfig({

  plugins: [
    react(),
    tailwindcss(),
  ],

  // ------------------------------------------------
  // MODULE RESOLUTION
  // ------------------------------------------------

  resolve: {

    alias: {
      '@': ROOT_DIR,
    },

  },

  // ------------------------------------------------
  // DEVELOPMENT SERVER
  // ------------------------------------------------

  server: {

    host: FRONTEND_HOST,

    port: FRONTEND_PORT,

    strictPort: true,

    proxy: {

      '/api': {

        target: BACKEND_TARGET,

        changeOrigin: true,

      },

    },

  },

  // ------------------------------------------------
  // PRODUCTION BUILD PREVIEW
  // ------------------------------------------------

  preview: {

    host: FRONTEND_HOST,

    port: 4173,

    strictPort: true,

    proxy: {

      '/api': {

        target: BACKEND_TARGET,

        changeOrigin: true,

      },

    },

  },

  // ------------------------------------------------
  // BUILD OUTPUT
  // ------------------------------------------------

  build: {

    outDir: 'dist',

    emptyOutDir: true,

    sourcemap: false,

  },

});
