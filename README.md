# Hey Fabs HQ

The home base for **Hey Fabricators!**: every Microsoft Fabric feature drop, the Hey Fabs repos, and the latest YouTube videos in one installable web app. Static site on GitHub Pages, kept fresh by GitHub Actions.

| Section | Source | Refresh |
|---|---|---|
| **Drops** | Microsoft's public [What's new in Microsoft Fabric](https://learn.microsoft.com/fabric/fundamentals/whats-new) (the Markdown in `MicrosoftDocs/fabric-docs`) | every 3 h |
| **Repos** | GitHub API, public repos of the `hey-fabricators` org (featured ones set in `config/repos.json`) | every 3 h |
| **Videos** | YouTube channel RSS feed (no API key) | every 3 h |

## How it fits together

```
Actions (cron)  ->  scripts/update_*.py  ->  `data` branch (JSON + state)
                                          ->  scripts/notify.py (optional push)
                                          ->  site/ + data/*.json  ->  GitHub Pages
```

* The `data` branch keeps bot commits out of `main` and holds `drops-state.json`, which is how the pipeline remembers when it first saw each feature and spots **preview -> GA** transitions.
* Microsoft doesn't date preview features. Dates come from, in order: the GA month, the month in a linked blog URL, the date this pipeline first saw the item, and (optionally) the docs file's git history.

## One-off setup

1. Create the repo in the org and push this code to `main`.
2. **Settings -> Pages -> Source: GitHub Actions.**
3. Run the workflow once from the Actions tab (**Update data and deploy**). To date old preview items properly on that first run, set `backfill` to e.g. `150`.
4. Drop in brand assets (see below), run `python scripts/make_icons.py`, commit.
5. Optional custom domain: Settings -> Pages. (A domain or an org-root repo keeps the service worker scope simple.)

### Brand assets

| File | Put it at |
|---|---|
| Norwester font | `site/assets/fonts/Norwester.otf` |
| Wide logo, white lettering (for the navy header) | `site/assets/brand/logo-white.png` |
| Square logo (app icon) | `site/assets/brand/logo-square.png` |

Without them the site falls back to a text wordmark, a condensed fallback font and placeholder icons.

### Push notifications (optional)

Web push needs somewhere to keep subscriptions, so this uses OneSignal's free tier.

1. Create a OneSignal **Web** app for the Pages URL.
2. Put the app ID in `site/config.json` (`onesignalAppId`).
3. Add repo secrets `ONESIGNAL_APP_ID` and `ONESIGNAL_API_KEY`.

Visitors then see an **Alerts** button and choose Drops / Videos / Repos. On iPhone and iPad web push only works once the site has been added to the Home Screen; the site says so.

## Local development

```bash
python scripts/update_drops.py          # needs network (GitHub raw)
python scripts/update_repos.py
python scripts/update_videos.py
python -m http.server -d site 8000
```

Tests use saved samples: `python scripts/update_drops.py --source tests/fixtures/whatsnew.md` with `HQ_DATA_DIR=/tmp/x`; `HQ_YT_FEED_FILE` and `HQ_REPOS_FILE` do the same for videos and repos.

## Not affiliated with Microsoft

Independent community project. Data is compiled from Microsoft's public documentation.

## Roadmap page

`scripts/update_roadmap.py` reads Microsoft's Fabric roadmap (`roadmap.fabric.microsoft.com/fabric-json/?productId=…`, one JSON file per product area; the product list is read from the site's front page). It writes `roadmap.json` to the `data` branch each run. If a product area fails to download, its previous items are kept. When a planned item's target date changes between runs, the card shows "moved from …".

## Exact dates from announcement posts

`scripts/post_dates.py` opens the Fabric blog/community posts linked from What's new and reads their publish date, so previews get a day instead of a month or nothing. Results are cached in `drops-state.json` (up to 120 page fetches per run, failed pages retried after 7 days). The Action log prints a `post_dates:` summary line, and for pages it can't parse it prints a few date-like snippets so the parser can be tuned.

## Weekly email digest (Buttondown) - built, switched off

A weekly "what's new in Fabric" email, sent through [Buttondown](https://buttondown.com). Nothing happens, and the
site shows no signup form, until you do the three steps below.

1. Create a Buttondown account (free for up to 100 subscribers). Note your username.
2. In Buttondown go to Settings > API, create a key, and add it as the repo secret `BUTTONDOWN_API_KEY`.
3. Switch it on:
   - add `"buttondownUsername": "<your-username>"` to `site/config.json` (this reveals the signup form in the footer), and
   - add the repo variable `DIGEST_ENABLED` = `true` (Settings > Secrets and variables > Actions > Variables).

By default it creates a **draft** in Buttondown each Monday for you to review and send. When you trust it, add the
variable `DIGEST_MODE` = `send` to send automatically (Buttondown asks for a one-time live-send confirmation on the key).

It skips any week where nothing changed. The first run only records a baseline (no email). To see what it would send
without sending: run the workflow with `digest` = `preview`, or locally `python scripts/digest.py --dry-run`.
Subscribers, unsubscribe and consent are handled by Buttondown.
