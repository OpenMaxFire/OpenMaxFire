# Maintaining the MaxFire Wiki

The [reader guide](../wiki/Home.md) lives in this repository so a normal clone contains the pages and original pictures. [GitHub Wiki](https://github.com/OpenMaxFire/OpenMaxFire/wiki) serves a second copy from its own Git history. The detailed articles and original recordings stay where earlier citations point.

## Editing a guide

Lead with the result or the next step. Keep explanations neutral and address
the reader directly in instructions. Reserve “I” for personal notes or
firsthand observations where identifying the speaker matters. Attribute
quotes and reports to their sources. Distinguish recollections from saved
measurements.

1. Write a short answer first. State which model, board, firmware and evidence the answer covers. Keep uncertain identifications visibly uncertain.
2. Give each page one `#` title. Use a simple hyphenated filename. Use regular Markdown links to neighboring pages, using a filename such as `Data-formats.md`. Link back to an existing source in the main project using a relative path like `../docs/api/configuration.md`.
3. Link the page from `wiki/Home.md`. Keep `_Sidebar.md` short. Check the exact capitalization of filenames and image paths.
4. Keep technical corrections in the underlying notes as well as the Wiki. Treat archived logs as evidence. Leave the original files intact and explain corrections in the surrounding documentation.

GitHub displays [the shared footer](../wiki/_Footer.md) on every guide. Keep its modification disclaimer and both firmware reporting options in sync with [Safety](../SAFETY.md) and [Support](../SUPPORT.md). Include both `_Footer.md` and `_Sidebar.md` when publishing.

## Check and stage a publication

Run from the source root with Python 3.11 or newer. The first and third commands only need the standard library. For the optional firmware count check, install OpenMaxFire from the current checkout as described in the [app guide](app/README.md).

```sh
python -m tools.check_wiki
python -m tools.check_wiki --counts
python -m tools.check_wiki --export ../OpenMaxFire-wiki-stage
```

The checker resolves the page index, local references, image paths and Markdown heading fragments. It skips network addresses. The export needs a new directory and rewrites the links for GitHub’s separate Wiki. No command here contacts a stove or publishes files.

## Publish a reviewed change

Push the reviewed source changes first so the images and referenced files are available. Clone the latest `https://github.com/OpenMaxFire/OpenMaxFire.wiki.git` separately. Compare it with the staged Markdown and reconcile edits made on GitHub before copying the changed pages. Check renames individually. The export does not delete old pages.

Review the Wiki diff, commit and push the agreed changes to the Wiki's current branch. Check Home, the sidebar, a section link and an embedded photo in the published version. Updates to the source repository do not automatically update the separate Wiki.
