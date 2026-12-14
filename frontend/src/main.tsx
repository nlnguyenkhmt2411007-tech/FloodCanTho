import { AuthProvider } from './contexts/AuthProvider';

/**
 * FloodCanTho UI 2.2
 * Application Entry Point
 */

import { createRoot } from 'react-dom/client';

import AppRouter from './routes/AppRouter';

import 'leaflet/dist/leaflet.css';
import './index.css';

const rootElement = document.getElementById('root');

if (!rootElement) {
  throw new Error('Application root element not found');
}

const root = createRoot(rootElement);

// Development-only component showcase.
// Vite removes this development branch from
// the production build.

if (
  import.meta.env.DEV &&
  window.location.pathname === '/__dev/design-system'
) {

  void import(
    './features/development/DesignSystemPage'
  )
    .then(({ default: DesignSystemPage }) => {

      root.render(<DesignSystemPage />);

    })
    .catch((error: unknown) => {

      console.error(
        'Design System failed to load:',
        error,
      );

      root.render(
        <p>Không thể tải trang Design System.</p>
      );

    });

} else {

  root.render(
    <AuthProvider>
      <AppRouter />
    </AuthProvider>
  );

}
