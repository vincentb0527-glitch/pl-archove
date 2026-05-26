# paradislabs-archive

Self-updating tweet archive for **@ParadisLabs** — same format as [yan-labs/serenity-aleabitoreddit](https://github.com/yan-labs/serenity-aleabitoreddit).

## Files

- `data/paradislabs_tweets.json` — Full tweet archive (raw JSON)
- `data/paradislabs_tweets.csv` — Archive as CSV
- `data/ticker_stats.txt` — $ticker mention counts (≥2 mentions)
- `data/chunks/YYYY-MM.txt` — Monthly readable tweet dumps

## Usage

### 1. First-time setup
```bash
git init
git add .
git commit -m "init"
# Add your GitHub remote, then:
git branch -M main
git push -u origin main
```

### 2. Update archive locally
```bash
python update_paradislabs.py
```

This uses your saved Playwright session (from `twitter_state.json`) to fetch the latest ~25 tweets, merge with the archive, and refresh all derived files.

### 3. Auto-update (scheduled task)
A Windows scheduled task runs `RUN_UPDATE.bat` every 2 hours. It pulls new tweets and auto-commits/pushes if there are changes.

## Rate-limit safety

- Only fetches 25 most recent tweets per run
- 8-second page-load delay
- Runs every 2 hours (not every 30 min)
- Skips retweets from other accounts
