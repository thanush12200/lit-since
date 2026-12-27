# How the website goes online

The website is at <https://thanush.app/lit-since/>, on GitHub Pages. `.github/workflows/deploy.yml` puts it
there. It needs no key and no server.

| What goes online | Where it comes from |
|---|---|
| the pages | `web/` on `main` |
| the map, the names, the rivers, the new lights | the release `site-data` |
| the photos of last night, in `last-night/` | the branch `last-night` |

Nothing else goes online. A program looks at every single file before, see [below](#the-check). In a trial on 27
December 2026 there were 18,928 files with 58 MB in all, most of them the rivers of 9,374 lights.

## When

- after every push to `main` that changes the website,
- after every new photo of last night ([the morning job](morning.md) starts it),
- when somebody starts it: `gh workflow run deploy.yml`.

A photo must not wait until somebody has repaired the website, and a website that cannot be built must not take
away the one that is online. So there are two steps:

1. **Build.** GitHub builds the website, puts in the data and the newest photos, and checks everything. Only
   when nothing is wrong is it kept, as `website-2026-12-28-0631.tar.gz` in the release `site-data` (the time is
   UTC). The newest three stay there.
2. **Publish.** GitHub takes the newest of these, puts in the photos of last night, and publishes both.

The first step took almost a minute when it was tried with all files. A new photo needs only the second one. When
the first one fails, GitHub sends a mail, the website stays as it is, and the next photo comes as usual.

As long as there is no release `site-data`, the photos go online alone. And as long as there is no photo, no
website can be built, because the check asks for the photos. So in a new repository the morning job comes first.

## New data

The data is not in git. It is packed on the computer that has made it ([Files](data.md) tells how) and goes into
the release:

```bash
python -m pipeline.publish pack archives
gh release create site-data --prerelease --title "Data of the website" --notes "Packed by pipeline.publish." archives/*
gh workflow run deploy.yml
```

When the release is there already, load its list first, because the list has to name all archives. Then it is
enough to pack what is new, one or more of `map`, `names`, `rivers` and `new-lights`:

```bash
gh release download site-data --dir archives --pattern site-data.json --clobber
python -m pipeline.publish pack archives new-lights
gh release upload site-data archives/* --clobber
gh workflow run deploy.yml
```

`pack` refuses to work when something is wrong. It also refuses on a computer without `work/lights.json`. This
is the list of bright lights far from any town. One that nobody has named yet could be a place that must not be
shown, and only with the list can the program look for such places. The list is never published.

## The check

`python -m pipeline.publish check web/dist` looks at the finished website, and `pack` looks at the data in the
same way:

- Every file that a page can ask for is there. None is empty, all pictures and lists open, and the pictures of the
  data have the right size.
- Among the data there is no other file. The lists on the website name all of them. Among the pages there are only
  texts, programs, pictures and fonts, and any other kind of file is refused.
- `places.json` and `spellings.json` belong together, every light has a name and its river, and every new light
  has its daytime pictures.
- The river of a town near a border shows one value a year, in the picture and in `seen`. On a computer with
  `work/towns.json` the check also asks whether any of these towns still has a river with every week.
- The number of a light far from a town is in the data only when the light is in `new-lights.json`. On a computer
  with `work/lights.json` the places of all other such lights are looked for too, in every text.
- Nothing looks like a key, and nothing is loaded from an address that networks in India block.
- All of it is under 900 MB. GitHub Pages takes 1 GB.

On GitHub the check runs without this list, so there it cannot look for these places. `pack` has done that for the
data. But the pages are in git, and everybody can read them as soon as they are pushed. So nothing in `web/` may
name such a place, not even in a test.

## Taking something back

**The last change was not good.** Remove the newest website and publish the one before it. That takes a few
minutes, and browsers may show the old pages for ten minutes more.

```bash
gh release view site-data --json assets --jq '.assets[].name'
gh release delete-asset site-data website-2026-12-28-0631.tar.gz --yes
gh workflow run deploy.yml -f photograph=true
```

Then repair `main`, because the next push builds the website again.

**Everything has to go offline.** The photos go too. A phone keeps the last one that it has.

```bash
gh workflow disable deploy.yml
gh api --method DELETE 'repos/{owner}/{repo}/pages'
```

To come back: `gh workflow enable deploy.yml`, the command for Pages in [the morning
job](morning.md#in-a-copy-of-this-repository), and `gh workflow run deploy.yml`.

**Something is online that nobody may see.** Take everything offline first. The same file is in the release and
for one day in the runs, where everybody can load it:

```bash
gh release delete site-data --cleanup-tag --yes
gh api 'repos/{owner}/{repo}/actions/artifacts' --jq '.artifacts[] | "\(.id) \(.name) \(.created_at)"'
gh api --method DELETE 'repos/{owner}/{repo}/actions/artifacts/<id>'
```

Then take it out of the data, pack all of it again, and come back as above. What others have loaded before cannot
be called back. That is why the check comes first.
