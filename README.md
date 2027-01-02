# Agentic Newsfeed

An experimental page of AI headlines by topic, run by the [Agentic Alliance](https://agenticalliance.com/) community.

**Live page:** https://agenticalliance.github.io/newsfeed/

One line per headline, newest first, with topic pages (Agents, Coding, Models, Research, Safety & security, Policy and more), a Today / This week / This month switch and a Top list. It stores and shows **headlines and links only**; every link goes to the publisher.

This project is meant to be taken over and improved by the community. Everything you need is below.

## Contents

- [Run it on your own machine](#run-it-on-your-own-machine)
- [How it works](#how-it-works)
- [Add or remove a source](#add-or-remove-a-source)
- [Change the topics](#change-the-topics)
- [Change how the page looks](#change-how-the-page-looks)
- [Add Alliance picks](#add-alliance-picks)
- [Publish the live page](#publish-the-live-page)
- [Things that need improving](#things-that-need-improving)
- [How to contribute](#how-to-contribute)
- [Ground rules](#ground-rules)

## Run it on your own machine

You need Python 3.9 or newer and git. Nothing else is installed; the collector uses only Python's standard library. (It was developed on Python 3.14 and has not been tested on older versions.)

```
git clone https://github.com/agenticalliance/newsfeed.git
cd newsfeed
python3 collect.py
```

That reads every source (about 15 seconds), saves the new headlines under `data/` and writes `index.html`. Open `index.html` in a browser to see the page. Run it again later and only new headlines are added.

To rebuild the page without collecting, for example after editing the template or the topic rules:

```
python3 collect.py --html
```

## How it works

| File | Purpose |
|---|---|
| `feeds.json` | The list of sources. |
| `collect.py` | Reads every source, appends new items to `data/YYYY-MM-DD.jsonl` (one file per day collected), then builds `index.html` from `template.html`. Also holds the topic rules. |
| `template.html` | The page: layout, styles and the small script that filters, groups and sorts headlines in the browser. |
| `publish.sh` | Runs the collector and publishes the page to GitHub Pages. |
| `assets/` | The share-card image and logo that are published alongside the page. |
| `data/`, `index.html` | Created when you run the collector. They are git-ignored and never committed. |

Each stored item is one line of JSON:

```json
{"id": "3f2a…", "title": "Headline", "url": "https://…", "published": "2027-01-01T08:30:00Z",
 "source": "Simon Willison", "category": "Writers", "collected": "2027-01-01T09:40:12Z", "score": 208}
```

`score` (points, stars or upvotes) and `discussion` (a link to the comments) appear only where the source provides them. `data/status.json` records, for each source, whether it answered on the last run and the date of its newest item; the page shows this under "Source health".

The page shows items published in the last 31 days (`MAX_AGE_DAYS` in `collect.py`).

## Add or remove a source

Edit `feeds.json`. Each source is one line. The simplest kind is an RSS or Atom feed:

```json
{"name": "Example Blog", "category": "Writers", "url": "https://example.com/feed.xml"}
```

- **`name`** is shown next to each headline.
- **`category`** is the kind of source and must be one of: `Writers`, `Labs`, `Releases`, `Papers`, `Community`, `Press`, `Podcasts`, `Policy`.
- **`url`** is the feed address.

Optional settings:

| Setting | Effect |
|---|---|
| `"ai_only": true` | Keep only headlines that look like AI stories. Use for general feeds such as Techmeme. |
| `"stable_only": true` | Skip alpha, beta, nightly and release-candidate entries. Use for GitHub release feeds. |
| `"max": 60` | Take up to this many of the newest items per run (default 40). |
| `"type": "hn"` with `"min_points"` | Hacker News stories above a points threshold whose titles look like AI stories. |
| `"type": "hf_papers"` | Hugging Face Daily Papers, with upvotes. |
| `"type": "github_search"` with `"topics"` and `"min_stars"` | New GitHub repositories under the given topics. |

Any GitHub project has a release feed at `https://github.com/OWNER/REPO/releases.atom`.

After editing, run `python3 collect.py` and check the "Source health" table at the bottom of the page: the new source should show "ok" and a recent "Newest item" date. To remove a source, delete its line.

Choosing sources: the Alliance's [Newsfeeds survey](https://github.com/agenticalliance/agenticalliance.com/wiki/Newsfeeds) ranks sources by audience and by signal and lists their feed addresses. Prefer sources with original reporting or analysis over ones that repackage other people's headlines.

## Change the topics

Topics are the `TOPICS` list near the top of `collect.py`. Each is a name and a pattern matched against the headline, ignoring case:

```python
("Agents", r"\bagents?\b|agentic|multi-agent|orchestrat|autonomous|harness|swarm|computer use"),
```

A headline gets every topic whose pattern matches, and "Other" if none does. Papers are also tagged "Research" and release feeds "Releases". Topics are applied when the page is built, not when items are collected, so you can change the rules and run `python3 collect.py --html` to see the effect on everything already collected.

## Change how the page looks

Edit `template.html`, then run `python3 collect.py --html` and reload `index.html`. Colours are the variables at the top of the `<style>` block. The sharing tags (Open Graph and Twitter card) are in the `<head>`; the share image is `assets/newsfeed-card.jpg` (1200×630).

## Add Alliance picks

Create a `picks.json` file beside `collect.py`:

```json
[
  {"url": "https://example.com/story", "note": "Why this matters to agent builders."}
]
```

The page then shows those links, each with its note, in an "Alliance picks" strip above the Top list. If the link is one the collector already has, its headline is used; otherwise add a `"title"`.

## Publish the live page

You need push access to this repository.

```
./publish.sh
```

This collects new headlines, rebuilds the page and replaces the `gh-pages` branch with a single fresh commit containing the page and the two images. GitHub Pages serves that branch at the live address within a minute or so.

If the run finds no new headlines, nothing is published. Use `./publish.sh --force` to publish anyway, for example after changing the template.

The live page is currently kept up to date by an hourly cron job on a maintainer's machine:

```
7 * * * * /path/to/newsfeed/publish.sh >> /path/to/newsfeed/cron.log 2>&1
```

The live page is only updated when someone runs this. There is no schedule yet (see below).

### Keeping the repository small

This is deliberate, so please keep it that way:

- `data/` and `index.html` are git-ignored. Do not commit them.
- `publish.sh` force-pushes one commit to `gh-pages` each time, so the published page leaves no history.

Whoever publishes holds the archive of collected headlines in their own `data/` folder. A fresh clone starts with only what the feeds currently carry, which is about a week for most sources.

## Things that need improving

Good places to start, roughly in order of usefulness:

1. **Scheduled publishing.** A GitHub Actions workflow that runs `publish.sh` every few hours, keeping the rolling month of `data/` in the Actions cache so the repository still does not grow.
2. **Grouping the same story.** Near-identical headlines are folded into one line with "+N more", but the matching is on shared words, so the same story under differently worded headlines still appears several times. See `cluster()` in `template.html`.
3. **Topic tagging.** It is keyword matching on the headline. Some items are mis-filed and a fair share land in "Other".
4. **Paper floods.** arXiv items all arrive with the same timestamp and can push news off the first screen. They could be folded into one expandable line in the "All" view.
5. **Release noise.** Per-package version bumps and odd tags get through the pre-release filter.
6. **The Top list.** Only Hacker News, GitHub and Hugging Face items carry a score, so on a quiet day Top mirrors Hacker News.
7. **Sources.** Some return nothing for weeks; check "Source health" and prune or replace them. Non-English sources are not covered.
8. **A custom address.** The page lives at `agenticalliance.github.io/newsfeed/`. Serving it under `agenticalliance.com` needs a change to how the organisation's GitHub Pages site is set up.
9. **Weekly and monthly summaries.** The longer aim is a curated "this week in AI" with the Alliance's own commentary and infographics on top of these headlines.

## How to contribute

- **Suggest a source or report a problem:** open an [issue](https://github.com/agenticalliance/newsfeed/issues).
- **Make a change:** fork the repository, make your change, run `python3 collect.py` to check that the page still builds and the sources still answer, then open a pull request saying what you changed and how you checked it.
- **Small changes are welcome.** Adding one good source or fixing one topic rule is a useful contribution.
- **Talk it over first for bigger changes,** in the Alliance chat or an issue, so effort is not duplicated.

## Ground rules

- **Headlines and links only.** Do not store or show article text, summaries copied from publishers, or images from their sites.
- **Be a polite reader of feeds.** Keep the descriptive user agent, do not collect more often than once an hour, and respect a site's terms. arXiv asks for at most one request every three seconds.
- **No keys or tokens in the repository.** The collector needs none. It uses a `GITHUB_TOKEN` from the environment, if present, only to raise GitHub's search limit.
- **No tracking.** The page loads no analytics and no third-party scripts.
