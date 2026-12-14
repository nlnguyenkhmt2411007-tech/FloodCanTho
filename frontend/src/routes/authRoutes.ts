import { isValidAuthToken } from '../types/auth';

export const AUTH_ROUTES = [
  '/login',
  '/register',
  '/verify-email',
  '/forgot-password',
  '/reset-password',
] as const;

export type AuthRoute = typeof AUTH_ROUTES[number];

export function isAuthRoute(
  path: string,
): path is AuthRoute {
  return AUTH_ROUTES.some(route => route === path);
}

export function extractAuthToken(
  fragment: string,
): string | null {
  const params = new URLSearchParams(
    fragment.replace(/^#/, ''),
  );

  const tokens = params.getAll('token');

  return tokens.length === 1 &&
    isValidAuthToken(tokens[0])
      ? tokens[0]
      : null;
}
