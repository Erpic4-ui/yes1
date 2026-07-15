# Deploying Thumbforge to the web (Render, free tier)

This puts the thumbnail generator online at a URL you can share with friends.
Your Gemini key stays a server secret; a password gates the site; a daily cap
protects your card.

You'll do the account/hosting steps yourself (I can't create accounts or enter
your key for you). It takes about 15 minutes.

## What you need first
- Your Gemini API key (starts with `AIza`) — the one already working locally.
- A free GitHub account (to hold the code).
- A free Render account (to run it).

## Step 1 — put the code on GitHub
1. Go to github.com, sign in, click the **+** (top right) → **New repository**.
2. Name it `thumbforge`, keep it **Private**, click **Create repository**.
3. On the next page, click **uploading an existing file**.
4. Drag in ALL the files from this folder: `app.py`, `ui.html`,
   `gemini_client.py`, `prompt_builder.py`, `requirements.txt`, `render.yaml`,
   `Procfile`, and the `references` folder. Click **Commit changes**.

## Step 2 — deploy on Render
1. Go to render.com, sign up (you can sign in with GitHub — easiest).
2. Click **New +** → **Web Service**.
3. Connect your GitHub and pick the `thumbforge` repo.
4. Render reads `render.yaml` automatically. Confirm:
   - Runtime: Python
   - Plan: **Free**
   - Start command: `gunicorn app:app ...` (already filled)
5. Before the first deploy, open the **Environment** section and add your
   secrets (this is where your key goes — never in the code):
   - `GEMINI_API_KEY` = your `AIza...` key
   - `SITE_PASSWORD` = a password you'll share with friends (e.g. `monke2026`)
   - `DAILY_IMAGE_CAP` = the max images/day you'll allow (start small, like `25`)
   - `SECRET_KEY` = click "Generate" or type any long random string
6. Click **Create Web Service**. Render builds and deploys (2–4 minutes).

## Step 3 — share it
When it's live, Render gives you a URL like `https://thumbforge.onrender.com`.
Send that link plus the `SITE_PASSWORD` to your friends. They open the link,
type the password, and generate — all on your key, all under your daily cap.

## Protecting your spend
- **DAILY_IMAGE_CAP** is your hard ceiling. At ~$0.04/image, a cap of 25 means
  at most ~$1/day. Raise it once you trust the usage.
- **Per-visitor rate limit**: each person is capped at 5 generations/minute, so
  no one can spam.
- **Watch your Google billing** at aistudio.google.com the first few days.
- To change the cap or password later: Render dashboard → your service →
  Environment → edit the value → save (it redeploys automatically).
- To shut it off instantly: Render dashboard → **Suspend** the service.

## Free tier note
Render's free tier sleeps the app after ~15 min of no traffic. The first visit
after that takes ~30–50 seconds to wake up — normal, not broken. Uploaded
reference images may also reset when it sleeps; for permanent references, commit
them into the `references/` folder on GitHub (they'll always be there).

## Changing the art style
The prompt style lives in `prompt_builder.py`. Edit it on GitHub, commit, and
Render redeploys automatically.

---

## Adding the database (for the library + registry that survives restarts)

The thumbnail library and concept registry need a database to persist. Add a
free Postgres on Render — about 10 minutes.

1. In Render, click **New +** → **Postgres**.
2. Name it `thumbforge-db`, pick the **Free** plan, click **Create Database**.
3. Wait for it to say "Available", then open it and copy the **Internal Database
   URL** (starts with `postgres://`).
4. Go to your `thumbforge` web service → **Environment** → add a variable:
   - `DATABASE_URL` = paste the Internal Database URL
5. Save. The service redeploys and the library/registry turn on automatically.

If you skip this step the app still runs — it just keeps the library in a
temporary file that resets when the server restarts. With `DATABASE_URL` set,
everything persists.

Note: Render's free Postgres expires after 90 days (they email you). For a
long-term setup, upgrade the database to a paid tier or export/reimport.

## New features in this version
- **Library tab** — every generated thumbnail is saved and browsable; click one
  to reload and refine it.
- **Refine** — after generating, type a small change ("make the eyes glow red")
  to edit that exact image instead of starting over. Costs one image from your
  daily cap.
- **Concept registry** — the app tracks the words you use most and shows them as
  tappable chips to speed up prompting.
- **More styles** — Reveal, Split-screen, Clean cartoon, Cinematic, Meme,
  Adventure, and Neon night, plus new shot types. To match a specific channel's
  look, upload thumbnails you own as references.
