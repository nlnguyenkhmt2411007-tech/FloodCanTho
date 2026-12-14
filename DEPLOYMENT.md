# FloodCanTho 2.2 - Deployment candidate

This is a separate deployment candidate, not a copy of the live accounts/database. Do not deploy before reviewing the candidate inventory, dependencies, media rights, and all browser/API workflows. No remote repository or hosting service was created by the preparation script.

## Render manual configuration (paid service required for this design)
- New Web Service, Docker runtime, repository root as Root Directory, Dockerfile `./Dockerfile`.
- Disable automatic deploy until review is complete. Use a new service to avoid breaking the existing science demo.
- Health check `/healthz`; this checks app startup and asset presence, not model prediction correctness.
- Persistent Disk mount path `/app/data/community`, initial size 2 GB (adjust for uploads); one instance/worker. Do not mount over `/app/data` because it contains raster assets.
- APP_ENV=production; FRONTEND_BASE_URL and BACKEND_BASE_URL both the exact HTTPS origin of the new service, no path.
- Configure GEOAPIFY_API_KEY and existing SMTP settings directly in Render Environment. Never commit actual values. SMTP 465/587 as appropriate for the provider; do not use port 25.
- GOOGLE_AUTH_ENABLED and GOOGLE_CLIENT_ID for backend; VITE_GOOGLE_CLIENT_ID (same public OAuth client ID) must be available at Docker build time. Configure Google authorized JavaScript origin for the new HTTPS domain. Redeploy after setting build-time variable.
- Initialize an empty production database and establish a super admin using the existing bootstrap tool only after reviewing its CLI. Do not copy local account data or uploaded photos unless authorized and migrated securely.
- Choose compute plan after checking actual memory consumption; do not assume 512 MB is sufficient for sklearn + raster workloads.

## Validation required
- Build Linux container, check pip compatibility, startup, six raster files, three model prediction endpoints and map/route analysis.
- Test root, account/auth routes, API 404 (must not return SPA), Google sign-in, SMTP verification, logout/reset, RBAC, report upload/moderation, comments and avatar.
- Verify database and uploads survive service restart. Configure backups and test restore. Review any test posts before public registration.
- DATA_SOURCE.md contains attribution; review rights for all frontend photos, audio and videos before publication.

## Local Docker build (optional, if installed)
`docker build --build-arg VITE_GOOGLE_CLIENT_ID=YOUR_PUBLIC_CLIENT_ID -t floodcantho:2.2 .`
This builds but does not run a production instance or upload anything. Keep real credentials outside the build context. No Docker build was performed by the preparation script.
