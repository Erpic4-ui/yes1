# Thumbforge (web) — shared Gorilla Tag thumbnail generator

A hostable version of the thumbnail generator that you deploy once and share
with friends via a link + password. Your Gemini key is a server secret; a daily
cap and per-visitor rate limit protect your spending.

## To put it online
See **DEPLOY.md** for step-by-step Render instructions (~15 min, free tier).

## To run it locally first (optional test)
```bash
pip install -r requirements.txt
set GEMINI_API_KEY=your_AIza_key      (Windows:  set ...   Mac/Linux:  export ...)
set SITE_PASSWORD=test123
python app.py
```
Open http://127.0.0.1:5000, enter the password, generate.

## Environment variables
- `GEMINI_API_KEY` — your Gemini key (starts with AIza). Required.
- `SITE_PASSWORD` — password you share with friends. Required.
- `DAILY_IMAGE_CAP` — max images/day across everyone. Default 50.
- `SECRET_KEY` — random string for session cookies. Recommended.

## Files
- `app.py` — server with login gate, daily cap, rate limiting.
- `ui.html` — the interface (login screen + generator).
- `gemini_client.py` — SDK-free Gemini REST client.
- `prompt_builder.py` — the Gorilla Tag style prompt (edit to tune the look).
- `render.yaml`, `Procfile` — deploy config for Render.
- `references/` — shared character reference images.
