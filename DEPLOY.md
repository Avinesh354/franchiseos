# Put the demo online (free)

Netlify hosts the React app. Django runs on Render and the data lives in Neon
(PostgreSQL). Local development still uses MySQL.

Free plan terms change, so check each one when you sign up.

1. **GitHub**: create a repository and push this folder.
2. **Neon** (neon.com): create a project and copy the connection string.
3. **Render** (render.com): New, then Blueprint, then pick your repository.
   Paste the Neon string as `DATABASE_URL`. When it finishes, open
   `https://<your-service>.onrender.com/api/health/`. It should say `ok`.
4. **netlify.toml**: replace `YOUR-BACKEND.onrender.com` with your Render host,
   then commit and push.
5. **Netlify** (netlify.com): import the same repository. The settings come
   from `netlify.toml`, so just deploy.
6. Open your Netlify address and use the demo buttons. Put that link on your resume.

## Good to know
- A free Render service sleeps when idle. The first visit can take about a
  minute and may show a "not responding" message; reload after a short wait.
  Open the site yourself shortly before an interview.
- Demo logins are public. Visitors can add sample records but cannot change the
  demo accounts. Never enter real business data.
- To move old demo sales up to today, redeploy the Render service.
