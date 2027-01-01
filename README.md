# Agentic Newsfeed

An experimental page of AI headlines by topic, from the [Agentic Alliance](https://agenticalliance.com/).

**Live page:** https://agenticalliance.github.io/newsfeed/

One line per headline, newest first, with topic pages (Agents, Coding, Models, Research, Safety & security, Policy and more), a Today / This week / This month switch and a Top list. It stores and shows headlines and links only; every link goes to the publisher.

## How it works

| File | Purpose |
|---|---|
| `feeds.json` | The sources: RSS and Atom feeds plus Hacker News, Hugging Face Daily Papers and GitHub topic search. They come from the Alliance's [Newsfeeds survey](https://github.com/agenticalliance/agenticalliance.com/wiki/Newsfeeds). |
| `collect.py` | Reads every source, appends new items to `data/YYYY-MM-DD.jsonl` and builds `index.html` from `template.html`. Python standard library only. |
| `template.html` | The page. Topic rules live in `collect.py` and are applied when the page is built. |
| `publish.sh` | Runs the collector and publishes the page to the `gh-pages` branch. |

```
python3 collect.py     # collect and rebuild index.html locally
./publish.sh           # collect, rebuild and publish
```

## Keeping the repository small

The collected data (`data/`) and the generated page (`index.html`) are not committed. `publish.sh` replaces the `gh-pages` branch with a single fresh commit each time, so the published page leaves no history behind.

## Optional: Alliance picks

Add a `picks.json` file, a list of `{"url": "...", "note": "why it matters"}`, and the page shows those links in a strip above the Top list.
