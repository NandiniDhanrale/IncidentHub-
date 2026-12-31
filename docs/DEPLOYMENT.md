# Deploy the working demo

This describes configuration, not a verified live deployment. Confirm the current free-plan terms for Vercel, Render and Neon before creating resources. The repository and assignment-specific materials must remain private.

1. Create a Neon PostgreSQL project on an eligible plan. Copy the direct SSL connection string (keep it secret). No PostGIS extension is required; geographic shapes are stored as GeoJSON.
2. In Render, create a Docker web service from the repository root, using the included Dockerfile or reviewed render.yaml blueprint. Select a verified free plan. Set DATABASE_URL to the Neon connection string and ALLOWED_ORIGINS to the exact frontend origin (no path). The process binds PORT, starts one Uvicorn worker and initializes tables; /ready verifies database connectivity.
3. In Vercel import the repo, configure root directory frontend, framework Vite, build npm run build, output dist. Set VITE_API_BASE_URL=https://YOUR-RENDER-HOST/api/v1 and VITE_WS_BASE_URL=wss://YOUR-RENDER-HOST. Use the generated vercel.app URL. Reconfigure Render allowed origins to that exact URL and redeploy if necessary.
4. Invite links derive from the actual frontend origin. Vercel rewrite supports direct join paths. No database or storage keys go in the frontend.
5. Confirm /health and /ready respond. From Vercel, create an exercise incident, join on a different browser and phone, start drones, draw annotation, send and acknowledge message, test offline recovery and close. Repeat after backend restart to establish durability.
6. Do not publish the assignment PDF or share real incident data. Include the verified URL and deployment limitations in the submission. Keep demo access appropriately restricted.

The backend must not be hosted as an ordinary Vercel serverless function because its connection manager and simulator require a persistent process. Render may idle, restart or have bandwidth/resource quotas. Neon may idle and limit storage. Attachments are capped at 5 MiB and stored inside PostgreSQL for durable basic demos; avoid large media uploads. Do not artificially keep a free service awake. Cold start can affect onboarding; record actual test conditions. This configuration is not a guarantee of zero charges: verify plan and billing settings before activating services.
