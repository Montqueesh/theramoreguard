# The Theramore Guard

The guild website of The Theramore Guard, live at <https://www.theramoreguard.com>.

It's a plain static site with no build step: edit the files by hand and commit. It's hosted on GitHub Pages from the `main` branch, so a change merged to `main` goes live within a minute or two. The `CNAME` file connects the domain to GitHub Pages; don't delete it or rename it, or the domain stops working.

Before changing the site, read [AGENTS.md](AGENTS.md): the rules that keep it working, for people and AI agents alike.

## Contributing

New to the repo? Start here.

- **Read [AGENTS.md](AGENTS.md) first.** It's the rulebook: the invariants behind the shared header and footer, the Content Security Policy, the gallery, thumbnails and shareable links. This README is the how-to.
- **Branch from `main`** with a descriptive prefix: `content/` (pages, copy, memories), `fix/` (something broken), `docs/` (README, AGENTS.md). One change per pull request.
- **Before you open a PR**, preview it locally at desktop and phone widths (see [Previewing locally](#previewing-locally)), then run the site check and html-validate from the repository folder (`python` instead of `python3` on Windows). Both must be clean:

  ```
  python3 .github/scripts/site-check.py --base origin/main
  npx html-validate@8.18.2 index.html about/index.html join/index.html classic/index.html forever/index.html 404.html
  ```

  `--base origin/main` adds the memory check GitHub runs on pull requests, so `git fetch` first. If a page's content changed, bump its date in `sitemap.xml` too (see [Before you open a PR](#before-you-open-a-pr)).
- **Merging:** `main` is protected. A PR needs the `site-check` check to pass and a review from the code owner, Montqueesh (see `.github/CODEOWNERS`), before it can merge. Merging to `main` puts the change on the live site within a minute or two.
- **Commit as yourself**, ideally with your GitHub noreply address (GitHub Settings → Emails → "Keep my email addresses private"), so your personal email stays out of the public history. Don't write email addresses in any file: the site check rejects them.
- **Adding memories:** follow [Adding a new memory](#adding-a-new-memory). Before a screenshot goes in, check it:
  - Overlays that aren't part of the scene (FN key prompts, "Screen Captured" messages, voice-chat name labels): crop them off when they sit at an edge. If one covers a character, ask for a clean retake instead of painting over it. Paint something out only if the repair still looks clean at 200% zoom.
  - Read any chat in the shot, and remove anything with personal information.
  - Other players' names in crowd shots are OK, unless someone asks for theirs to be taken out.
  - Give it a unique file name in lowercase with hyphens (`theramore-docks.png`): it becomes the image's shareable link.
  - Prepare the file and make its thumbnail as documented (steps 1 and 2 of [Adding a new memory](#adding-a-new-memory)); the site check verifies the thumbnail's size.
  - Put the card in the right place: on `/forever/` a new batch goes at the top ([Adding a Forever memory](#adding-a-forever-memory)).
- **Removing a memory** (or renaming its file, which changes its link): the site check deliberately fails when a memory's shareable link disappears, so that a removal is always confirmed. Ask Montqueesh first, because only the owner can merge that PR.
- **Things that aren't in the repo:**
  - The backlog: [GitHub Issues](https://github.com/Montqueesh/theramoreguard/issues) on this repository.
  - The template behind `assets/og-image.jpg` and the script that builds the icons (`assets/icons/`, `assets/favicon.ico`): ask Montqueesh.
  - The design canvas (the mockups behind the site's look): ask Montqueesh.
  - New screenshots: the #guild-memories channel on the guild's Discord.

## Pages

| Address | File | What's on it |
| --- | --- | --- |
| `/` | `index.html` | Home: hero, "Where to find us" (the WoW Forever and MoP Classic cards, with the raid schedule and raid progress), the guild record, three screenshots from the archive, leadership and a short "Join the Guard" teaser that links to `/join/` |
| `/about/` | `about/index.html` | The guild's story, era by era, plus PvP, friends of the Guard, today's leadership, and the Privacy and Accessibility sections that every footer links to |
| `/join/` | `join/index.html` | Join the Guard: what a week looks like, raiding (the same raid schedule as Home), raid progress boss by boss, roleplay, house rules, ranks and how to join |
| `/classic/` | `classic/index.html` | Classic Memories: the gallery from Vanilla through Mists of Pandaria, one section per era, with an era filter |
| `/forever/` | `forever/index.html` | Forever Memories: the WoW Forever gallery and how to add a memory |
| any missing address | `404.html` | "Page not found"; GitHub Pages serves it for any URL that doesn't exist |

Every page has the same header (anchor emblem, guild name, the main nav and a "Discord" button) and the same footer. On phones and other screens narrower than 1000px the nav folds behind a "Menu" button; without JavaScript it simply shows in full.

### The header and footer are copied into every page

There's no build step, so the skip link, `<header>` and `<footer>` are written out in full in each of the six HTML files. When you change one, make the same change in all six. The only difference allowed is `aria-current="page"` on the nav link for the page itself (`404.html` has none).

The footer's copyright year is written in the HTML too. `script.js` keeps it current, but `404.html` has no scripts, so each January bump the year in all six footers. The site check warns when it's due.

To check they still match, run this in Git Bash (or any bash) from the repository folder. It should print `same:` five times:

```
for f in about/index.html join/index.html classic/index.html forever/index.html 404.html; do diff <(sed -n '/class="skip-link"/p;/<header class="site-header">/,/<\/header>/p;/<footer class="site-footer">/,/<\/footer>/p' index.html | sed 's/ aria-current="page"//') <(sed -n '/class="skip-link"/p;/<header class="site-header">/,/<\/header>/p;/<footer class="site-footer">/,/<\/footer>/p' "$f" | sed 's/ aria-current="page"//') > /dev/null && echo "same: $f" || echo "DIFFERENT: $f"; done
```

That check ignores `aria-current`, so it can't tell if a page marks the wrong nav link as the current page. This one can. It should print `ok:` six times (each page except 404 marks exactly one nav link, the one to its own address; 404 marks none):

```
for p in index.html:/ about/index.html:/about/ join/index.html:/join/ classic/index.html:/classic/ forever/index.html:/forever/; do f=${p%%:*}; u=${p#*:}; [ "$(grep -o 'aria-current' "$f" | grep -c .)" = 1 ] && sed -n '/<nav class="site-nav"/,/<\/nav>/p' "$f" | grep -qF "<a href=\"$u\" aria-current=\"page\">" && echo "ok: $f" || echo "WRONG: $f"; done; [ "$(grep -c 'aria-current' 404.html)" = 0 ] && echo "ok: 404.html" || echo "WRONG: 404.html"
```

The site check (see "Before you open a PR") runs both of these checks too.

## Files

| Path | What it is |
| --- | --- |
| `style.css` | All styles for every page. Colors, fonts and sizes are custom properties at the top (`:root`) |
| `script.js` | On every page except 404: the phone "Menu" button, the footer's copyright year and the Back to top button. On gallery pages, it shows every memory if `gallery.js` failed to run |
| `legacy-links.js` | Home only: sends old one-page links (`/#about`, `/#wotlk`, `/#yogg`) to the new pages (see "Old links") |
| `raid-times.js` | Home and Join: the raid schedule in the visitor's own time zone and, once raids have a start date, the next raid (see "Editing the raid schedule") |
| `memory-count.js` | Home and Forever: keeps the memory counts up to date by counting the memories on `/classic/` and `/forever/` |
| `gallery.js` | Classic and Forever: adds the "Show all N memories" / "Show fewer" button to each gallery section with more than 4 memories. `style.css` hides the rest from the first paint (only with JavaScript on), so their thumbnails aren't downloaded until shown |
| `eras.js` | Classic only: the era filter buttons ("All eras", "Vanilla", ...) and era links like `/classic/#wotlk`. Picking one era shows all its memories; "All eras" shows the first 4 of each |
| `lightbox.js` | Classic and Forever: the click-to-enlarge viewer and shareable image links. In the viewer, the Zoom button (top right, beside Close) switches between fit-to-screen and full size, as a click or a double-tap on the picture does. Keys: `+` or `=` zooms in, `-` zooms out, `Z` switches; the arrow keys pan a zoomed picture (Shift for bigger steps) and otherwise go to the previous or next image; `Esc` zooms out first, then closes |
| `site.webmanifest` | Name and icons used when someone adds the site to their home screen |
| `assets/vanilla/`, `tbc/`, `wotlk/`, `cataclysm/`, `MoP/`, `forever/` | Gallery screenshots, one folder per expansion (`forever/` for WoW Forever). These are the full-size originals the viewer opens |
| `assets/thumbs/` | Small copies of the gallery screenshots, shown on the gallery cards and Home's archive cards. Same folders and file names as the originals, always `.jpg` (`assets/MoP/sha1.PNG` → `assets/thumbs/MoP/sha1.jpg`) |
| `assets/*.jpg` | Hero art (`yogg.jpg` on Home, `about-bg.jpg` on About (a brightened copy of `og-vanilla.jpg`), `join-bg.jpg` on Join (made from the Forever screenshot `barrens-crossing.jpg`), `classic-bg.jpg` on Classic, `forever-bg.jpg` on Forever) and the era banners on Classic (`og-vanilla.jpg`, `tbc.jpg`, `wotlk-bg.jpg`, `cataclysm-bg.jpg`, `mop-bg.jpg`) |
| `assets/og-image.jpg` | Preview image shown when a link to the site is posted in Discord and elsewhere: the anchor emblem and guild name over the Stormwind gate (1200x630). It's regenerated from a private template, so replace it as a whole rather than editing it |
| `assets/favicon.ico`, `assets/icons/` | Browser tab and home-screen icons |
| `assets/fonts/` | The site's fonts (Cinzel for headings, Source Sans 3 for text), hosted here instead of on Google, with their licenses in `OFL.txt`. Only the Latin character set is included, so a character outside it (Cyrillic, say) shows in a system font |
| `robots.txt`, `sitemap.xml` | For search engines. The sitemap lists the five pages (every page except 404); update a page's `<lastmod>` date when it changes in a way worth re-crawling |
| `_config.yml` | Keeps `README.md`, `AGENTS.md` and `CNAME` out of the published site (GitHub Pages builds it with Jekyll). Add any new Markdown file, or any other file that isn't part of the site, to its one `exclude` list; nothing else goes in it (AGENTS.md, "Shape") |
| `.gitattributes`, `.editorconfig` | Keep line endings as LF (Unix style) and set indents for editors, so files don't show whole-file changes when edited on Windows |
| `.github/scripts/site-check.py`, `.github/workflows/site-check.yml` | The site check and the GitHub Actions workflow that runs it on every pull request (see "Before you open a PR"). Not published on the site |
| `.github/CODEOWNERS` | Makes Montqueesh the code owner: every pull request requests their review, and the guardrails (`.github/`, `_config.yml`, `CNAME`, `AGENTS.md`) are named in it explicitly. Not published on the site |

## Adding a new memory

1. Put the screenshot in the matching expansion folder, for example `assets/MoP/`. Give it a clear, unique filename, because the filename becomes the image's shareable link (see below). This is the original, the full-size picture the viewer opens, so prepare it before it's added (once it's in the repository an original isn't edited again; AGENTS.md, "Gallery"):
   - Scale it down to at most 2560 pixels wide if it's larger. Never scale one up.
   - Strip its metadata (EXIF, GPS, comments).
   - Crop off overlays at the edges (key prompts, "Screen Captured", voice-chat labels). If an overlay covers a character, ask for a retake. Repair a screenshot (paint something out) only if the result looks clean at 200% zoom.
   - A screenshot that needed no scaling or editing keeps its own format. Save one you scaled or edited as PNG, which loses nothing; use JPEG, quality 90, only when that PNG would be over 3 MB (the site check warns about originals over 3 MB).
2. Make its thumbnail, the small copy shown on the gallery card. Cards show a 16:9 crop, so the thumbnail is just big enough to fill an 800x450 box, keeping the screenshot's shape: 800 pixels wide for a 16:9 or narrower screenshot, 450 pixels tall for a wider one (a 1900x900 screenshot gets a 950x450 thumbnail). It's never made bigger than the screenshot: one too small to fill the box keeps its own size. JPEG quality 80, progressive, no metadata. Save it in `assets/thumbs/` in the same folder with the same name, ending in `.jpg`: `assets/MoP/garrosh.png` gets `assets/thumbs/MoP/garrosh.jpg`. With the free [ImageMagick](https://imagemagick.org) installed, this command (in PowerShell or Command Prompt, from the repository folder) makes it; change the two paths:

   ```
   magick assets/MoP/garrosh.png -resize "800x450^>" -strip -quality 80 -sampling-factor 4:2:0 -interlace JPEG assets/thumbs/MoP/garrosh.jpg
   ```

   `"800x450^>"` (with the quotes) fills the 800x450 box and only ever shrinks. Never edit or replace the original to make the thumbnail.
3. In `classic/index.html`, find that era's section (for example `<section class="block era" id="MoP" ...>`) and copy one of its `<div class="memory">` blocks. Paste the copy where the new memory should appear in the grid. The first four cards of a section are the ones that show before "Show all". (Forever has its own order: see [Adding a Forever memory](#adding-a-forever-memory).)
4. Change these in the copy:
   - `href` on the `<a>` and `data-full` on the `<img>`: both the path to the original screenshot, starting with `/assets/` and matching the filename's upper and lower case exactly. Write a space in the filename as `%20` (`Hyjal 2.PNG` is `/assets/tbc/Hyjal%202.PNG`). Avoid `%` in filenames; if one has it, write it as `%25`, because a bare `%` breaks the viewer and shareable links for the whole page (the site check rejects it).
   - `src`: the path to the thumbnail, `/assets/thumbs/...`, also with exact case (`/assets/thumbs/tbc/Hyjal%202.jpg`).
   - `width` and `height`: the thumbnail's size in pixels, for example `800` and `450`, or `950` and `450` for a wider screenshot (right-click the file > Properties > Details on Windows). The page uses them to keep the image's space reserved while it loads.
   - `alt`: one descriptive sentence saying what the screenshot shows and naming the characters you can see in it, for screen readers and for when the image can't load. The Forever ones mostly run 100 to 200 characters. It describes the picture; it doesn't repeat the caption.
   - the `<p>` caption shown under the image: what happened, in a few words.

Example, for a new screenshot saved as `assets/MoP/garrosh.png`, with its thumbnail at `assets/thumbs/MoP/garrosh.jpg`:

```html
<div class="memory">
    <a class="memory__link" href="/assets/MoP/garrosh.png"><img src="/assets/thumbs/MoP/garrosh.jpg" data-full="/assets/MoP/garrosh.png" width="800" height="450" alt="Theramore Guard raid gathered around Garrosh Hellscream's body in the Siege of Orgrimmar" loading="lazy" decoding="async"></a>
    <p>Theramore Guard defeats Garrosh Hellscream</p>
</div>
```

Keep `loading="lazy" decoding="async"` on every gallery image so the page loads quickly. The viewer opens the `data-full` original, so names on screen stay sharp; without JavaScript, clicking the card opens the original through the link.

Every memory needs its thumbnail. A bare `<img>` pointing at the original would still show, but the card would load the full-size screenshot and make the page heavier, so the site check rejects it.

That's all. Every count updates itself: the era filter's numbers and the "76 moments" line on Classic, the "Show all N memories" buttons, "Memories in the archive" on Home and the Classic count on Forever. The written numbers in the HTML are only what shows if JavaScript is off or a count can't be read, so it's tidy (but not required) to bump them too: Home's "Memories in the archive" in `index.html` counts Classic and Forever together, while the `76` in `classic/index.html` and in `forever/index.html` (its Classic teaser) counts Classic only.

### Adding a Forever memory

Forever memories go in `forever/index.html`, inside `<section class="block forever-gallery wrap" id="forever">`, in its `<div class="memories">`. Put the screenshots in `assets/forever/` and their thumbnails in `assets/thumbs/forever/`, and use the same `<div class="memory">` block as above, with `href` and `data-full` set to `/assets/forever/your-file.jpg` and `src` to `/assets/thumbs/forever/your-file.jpg`.

Forever is ordered by batch, newest batch first; within a batch, captions.txt order (`captions.txt` is the list of captions that comes with each batch of screenshots). A new batch goes at the top as one block: paste its cards, in that order, right after `<div class="memories">`, above the cards already there. The first four cards in the grid are the ones the page shows before "Show all", so the newest batch's cards come first there, and the viewer's Next button runs in the same order. Moving a card never changes its shareable link.

Until the first memory, the page shows placeholder frames ("Moments we're waiting to capture"). They hide themselves as soon as one memory is in the grid; you don't need to delete them. With one to four memories there's no "Show all" button; it appears from the fifth.

### Shareable links

Every gallery image gets a link made from its original's filename (the `data-full` path, or `src` if there's no `data-full`; never the thumbnail's): lowercase, spaces and underscores become dashes, other punctuation is removed, and the extension is dropped. For example, `Ragnaros.PNG` becomes <https://www.theramoreguard.com/classic/#ragnaros>, and `Protector Kaolan-N.jpg` becomes `#protector-kaolan-n`. A Forever image gets a `/forever/#...` link. The viewer's "Copy link" button copies it.

Opening a link expands the image's era, switches the era filter to it and opens the image in the viewer. An era link such as `/classic/#wotlk` does the first two: it picks that era and shows all its memories.

- Links must be unique across the whole page, not just within one folder. If two images would get the same link, or an image's link matches another id on the page (such as an era's `#cataclysm`, or `#forever` on the Forever page), the second one gets no link and the browser console shows an error naming the image. So a screenshot named `forever.png` needs a `data-slug`.
- To choose a link yourself, add `data-slug` to the `<img>`, for example `data-slug="garrosh-heroic"`: lowercase letters and digits, with hyphens between words.
- Filenames are case-sensitive on the live site: `data-full="/assets/MoP/Garrosh.png"` won't find `garrosh.png`, even if it works on your own computer. That goes for `src`, `data-full` and `href`. Links themselves ignore case.

## Adding a new expansion section

Classic eras run in real-life order on `/classic/`. The examples below add a made-up era called `newexp`.

1. In `classic/index.html`, copy a whole era, from `<section class="block era" id="MoP" ...>` to its closing `</section>`, and paste it in order. Give it a unique `id` (`id="newexp"`), update `aria-labelledby` and the heading's `id` to match (`newexp-title`), set `data-chip` to the short name for its filter button, change the year label, heading and banner line, and replace the memories. The filter button and its count appear by themselves.
2. Change the banner class to `era-band--newexp` (the era's id in lowercase: the `MoP` era uses `era-band--mop`) and add a banner rule to `style.css` next to the others, pointing at a 1920x1080 banner image in `assets/`:

```css
.era-band--newexp {
    background-image: var(--band-shade), url(/assets/newexp-bg.jpg);
}
```

3. Create a folder for its screenshots, such as `assets/newexp/`, and one for their thumbnails, `assets/thumbs/newexp/`.
4. On the About page (`about/index.html`), add a row to the "Our story" timeline linking to `/classic/#newexp`.
5. Check the era filter at 600–1000px wide: its buttons wrap to two rows below a certain width (908px with the current six eras). If the new button moves that point, update the `908px` in the `.js #memories-block` rules in `style.css` (AGENTS.md, "Layout shift").
6. Update the number of eras written in the text: "6 Eras, Vanilla to Forever" on Home, and "six eras" in the About page's heading and its three description tags (`description`, `og:description`, `twitter:description`).

## Editing the raid schedule

The WoW Forever card on Home (`index.html`, "Where to find us") and the Raiding card on Join (`join/index.html`) list raid nights in Eastern time, in the same `<dl class="facts facts--row schedule">`. That text is what visitors see without JavaScript; with it, `raid-times.js` adds a "Your time" line in the visitor's own time zone (hidden for visitors already on Eastern time). Each raid night is a `<span class="schedule__slot">` with:

- `data-day`: `sun`, `mon`, `tue`, `wed`, `thu`, `fri` or `sat`
- `data-start` and `data-end`: 24-hour Eastern times, for example `21:00` and `24:00` (24:00 means midnight at the end of the night). The end has to be later than the start: a raid that runs past midnight isn't supported yet (AGENTS.md, "Raid schedule")
- `data-zone="America/New_York"`, which goes with the "ET" after the times

To change the schedule, edit both the attributes and the visible text next to them, so they agree, and make the same change on both pages: the two `<dl>`s must stay identical, line for line. For example, to add Saturday:

```html
<span class="schedule__slot" data-day="sat" data-start="21:00" data-end="24:00" data-zone="America/New_York">Sat</span>
```

The time range below the days (`9:00 PM – 12:00 AM ET`) is shared by all the nights; if a night has different hours, list it with its own range.

The line under the range, `<dd class="facts__note">Form up 8:30 PM ET · first pull 9 PM</dd>`, is written by hand in Eastern time, with "ET" after the first time. Nothing works it out and the site check doesn't read it, so change it on both pages whenever the start time changes.

The Join page also has a one-line copy in its "Raids" card, marked `data-schedule-summary` (`Tue · Thu · Sun, 9 PM – 12 AM ET.`). Update it to match: the days as written in the schedule, then the times without `:00`.

The site check compares all of this (the two schedules with each other, the text with the attributes, the time zone with its label, the one-line copy and the "Next raid" text with the schedule), so a missed spot fails the check. If nights get different hours, the check's `check_schedule` needs updating too; it says so.

"Next raid" is worked out from `data-raids-start="YYYY-MM-DD"` on the `<dl class="facts facts--row schedule">`: the day the regular raids began, as an Eastern date written exactly like `2026-12-22`, the same on both pages. It shows the next raid on or after that date in the visitor's time, or "In progress until ..." during one. The text written in `<dd class="facts__value schedule__next">` (`Tue, Thu and Sun, 9 PM ET`) is what shows without JavaScript. Update it when the nights or the start time change: the nights in order, then the start time without `:00` (the site check compares it with the raid nights). Without `data-raids-start`, "Next raid" simply shows that text: write "TBD" there if raids ever have no start date.

### A raid night off (holidays)

When a raid won't happen, add its date to `data-raids-skip` on the same `<dl>`, on both pages: Eastern dates written `YYYY-MM-DD`, with commas between them. Christmas Eve and New Year's Eve 2026, both Thursdays:

```html
<dl class="facts facts--row schedule" data-raids-start="2026-12-22" data-raids-skip="2026-12-24,2026-12-31">
```

"Next raid" then passes over the raid on each listed date and shows the one after it. Nothing else changes: the raid nights and the "Your time" line stay as they are. The site check rejects a date that isn't real or isn't written that way, a date that isn't a raid night (a Friday, say) and a date before `data-raids-start`.

Visitors can't see that list, so say it in words too: a note under "Next raid", after `<dd class="facts__value schedule__next">`, on both pages, starting with "No raid":

```html
<dd class="facts__note">No raid Dec 24 or Dec 31</dd>
```

Take out dates that have passed now and then, and the whole attribute once none are left; change or remove the note with them. The site check prints a WARNING when every date in the list has passed, and another when a "No raid" note names only dates that have passed.

### A one-off raid

For a one-off raid that isn't on a weekly night (a launch raid on a Wednesday, say), take `data-raids-start` out and write the date and time by hand into `<dd class="facts__value schedule__next">` on both pages, with any detail in a `<dd class="facts__note">` after it. Keep the value plain text: `raid-times.js` puts back the text it found on load, so tags inside it would be lost. Afterwards, put `data-raids-start` and the usual text back if the regular raids are running, or write "TBD" if they aren't, and remove the note; the site check prints a WARNING once the written date has passed, and also if the weekday you wrote isn't that date's.

## Updating raid progress

The guild's WoW Forever raid progress is written by hand on two pages, raid by raid. After a raid night with a new kill, check that raid's count on Warcraft Logs ([Barrow Deeps](https://forever.warcraftlogs.com/guild/progress/845118?zone=3003), [Hyjal Summit](https://forever.warcraftlogs.com/guild/progress/845118?zone=3002)), then, for each raid with a new kill:

1. On Join (`join/index.html`, "Raid progress"), find the boss in that raid's `<div class="raid">` and change `<span>Not yet</span>` to:

   ```html
   <span class="bosses__killed">Killed</span>
   ```

2. Raise the count in the heading just above that list: `Hyjal Summit: 10 of 13 bosses`.
3. On Home (`index.html`, the WoW Forever card's "Progress"), raise it on that raid's line too: `Hyjal Summit: 10/13`.

Then bump both pages' `<lastmod>` in `sitemap.xml`. The site check counts the bosses in each list and fails if a count on either page doesn't match. Don't add kill dates: Warcraft Logs shows each boss's latest kill, which changes every week.

### Adding a raid

Add a raid once the guild has its first kill there. Both pages list the raids in the order they came out, earliest first.

1. On Join, copy a whole `<div class="raid">` block. Change the heading (`Name: 1 of 9 bosses`; `1 of 1 boss` for a single-boss raid), the `?zone=` number at the end of the logs link (it's in the address of that raid's progress page on Warcraft Logs), the raid's name in the link's `aria-label`, and the bosses, in the order Warcraft Logs lists them.
2. On Home, add a line in the same place among the others: `<dd class="facts__value" data-raid-progress>Name: 1/9</dd>`.
3. Bump both pages in `sitemap.xml`, and check that Home's two cards still line up at desktop width.

The site check fails if a raid is on one page but not the other, so its name must be written the same way on both. Don't write a difficulty: WoW Forever's raids have only one. If a raid ever has several, each difficulty is a raid of its own here, with its own block and its own line, and both pages name it: `Name, Heroic: 1 of 9 bosses` on Join, `Name: 1/9 Heroic` on Home.

## Old links

Before the redesign the whole site was one page, so links like `/#about`, `/#wotlk` or `/#yogg` are still out there. `legacy-links.js` (on Home only) sends them on: `#about` to `/about/`, `#privacy` and `#accessibility` to those sections of `/about/`, `#forever` to `/forever/`, and anything else (era and image links) to the same `#` on `/classic/`. Links to ids that exist on Home, such as `#now`, stay on Home; those ids are listed in lowercase in `HOME_IDS` at the top of the script, so add an id there if you add one to `index.html`. Those checks ignore upper and lower case (`/#NOW` stays on Home, `/#About` goes to `/about/`), but a link sent on to `/classic/` keeps its case, because ids there are case-sensitive (`#MoP`).

## Content Security Policy

Every page carries a Content Security Policy in a `<meta>` tag at the top of `<head>`. It only allows scripts, styles, images, fonts and requests that come from this site itself, so keep these rules when editing:

- No inline `<script>` blocks, `onclick=` style attributes or `style="..."` attributes. Put scripts in `.js` files and styles in `style.css`.
- Don't load anything from another site (a CDN, Google Fonts, an embedded video). If you need to, the policy in all six pages has to be changed deliberately, along with the copy of it in the site check (`EXPECTED_CSP` in `.github/scripts/site-check.py`), which fails when a page's policy differs.
- Write everything a page loads (images, scripts, styles, fonts) as a path starting with `/`, never as a full `https://` address.
- A link to another site needs `target="_blank" referrerpolicy="no-referrer" rel="noopener noreferrer"`, as the Discord links have: the Privacy section on `/about/` promises that outbound links send no referrer.
- If something stops working after an edit, open the browser's developer console (F12): blocked items are reported there as "Content Security Policy" errors.

## Previewing locally

From the repository folder, run:

```
python -m http.server --bind 127.0.0.1
```

Then open <http://localhost:8000>. Use the local server rather than opening the files directly: the pages use paths that start with `/`, which only work through a server. If a page looks out of date after an edit, reload it with Ctrl+Shift+R, because this simple server lets the browser reuse old copies. It also doesn't show the custom 404 page for missing URLs the way GitHub Pages does; to check that page, open <http://localhost:8000/404.html>.

## Before you open a PR

From the repository folder, run the site check (`python` instead of `python3` on Windows):

```
python3 .github/scripts/site-check.py
```

Add `--base origin/main` to also check that no memory's shareable link disappears, as GitHub does on pull requests.

If the change alters what a page says or shows (new memories, new copy), set that page's `<lastmod>` in `sitemap.xml` to today's date, written `YYYY-MM-DD`. New memories change two pages: their gallery page and Home, whose "Memories in the archive" count goes up. The site check can't tell whether a date is due, so this one is on you.

It checks the shared header and footer, file paths and their case, every memory and thumbnail, the Content Security Policy rules, links to other sites, shareable links, each page's address tags and scripts, the sitemap, the raid schedule, the raid progress and more, and prints one line per problem. Fix every ERROR; a WARNING (a very large image, the footer year is behind, a one-off raid date that has passed or has the wrong weekday, a list of skipped raid dates that have all passed, a "No raid" note whose dates have all passed, a file at the top of the repository that isn't part of the site) is a reminder and doesn't fail. GitHub runs the same check, plus html-validate, on every pull request, so a PR shows a failing "site-check" until it's fixed. Merging into `main` requires that check to pass, so run the site check before you open the PR. AGENTS.md ("Site check") lists everything it covers.
