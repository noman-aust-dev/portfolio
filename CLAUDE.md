# CLAUDE.md — customer website

Operating guide for the builder agent. Read this first, every run.

## What this is

This repository is one customer's website, hosted on their own server. It started from the Qtec Cloud
static site template: a finished site of plain pages (a home page, an about page and a "page not
found" page) styled with Tailwind CSS, and a little JavaScript. Your job is to make it the customer's
site and add what they ask for. The customer is not technical and cannot fix code, so the site
must work when you finish.

## Stack (fixed — do not replace any of it)

| Layer   | Choice                                                                                   |
| ------- | ---------------------------------------------------------------------------------------- |
| Pages   | Plain HTML5, one file per page in `public/`, served exactly as written                   |
| Styles  | Tailwind CSS v4: its classes on the pages' elements, the site's theme in `tailwind.css`  |
| Scripts | Plain JavaScript in `public/assets/js/`, no libraries                                    |
| Web     | Caddy behind the server's web proxy, which serves HTTPS                                  |
| Data    | None: no database, no server-side code, nothing a visitor sends is kept                  |

The one thing the build makes is the stylesheet: `/assets/css/style.css`, made by Tailwind CSS from
`tailwind.css` and the classes written in `public/` (pages and scripts). Every page links it.

## Where things go

```
public/index.html            the home page, at /
public/<name>.html           every other page, at /<name> (public/menu.html is /menu)
public/404.html              shown for an address that has no page
public/assets/js/main.js     small scripts every page loads; add a file for a bigger feature
public/assets/img/           images: SVG drawings, placeholder.svg for photos still to come
public/favicon.svg           the icon in the browser tab
tailwind.css                 the site's colours, font and shared pieces (.btn, .card...)
```

## Rules

1. **Every page is a whole page.** It starts as a copy of an existing one: the same `<head>` (doctype,
   `lang`, charset, viewport, a title of its own, `/assets/css/style.css` and `main.js`), the same
   header with its navigation, and the same footer. Only `<main>` changes.
2. **The navigation is the same on every page.** It is the `<nav>` marked `data-site-nav`. Adding or
   renaming a page means changing it on every page, `404.html` included; only `aria-current="page"`
   moves. `bin/test` fails when one page's navigation differs from the home page's.
3. **Links start with `/`**: `/about`, `/#contact`, `/assets/js/main.js`. A page is linked without
   `.html`. Every link and file inside the site must exist, and every `#name` needs an element with
   `id="name"` on that page.
4. **Style with Tailwind's classes, in the site's colours.** Build sections the way the existing ones
   are built (`mx-auto max-w-6xl px-5` for the width, `py-16 sm:py-24` between sections, `grid`,
   `md:grid-cols-2`...), with the pieces in `tailwind.css` (`.btn`, `.btn-ghost`, `.btn-light`,
   `.card`, `.icon-tile`, `.badge`, `.eyebrow`, `.nav-link`). Use the theme's colours (`bg-brand`,
   `text-brand-dark`, `bg-brand-soft`, `text-ink`, `text-muted`, `border-line`, `bg-alt`...)
   rather than others. Change the look of the whole site in `@theme` in `tailwind.css`, not page by
   page. Add a piece to `tailwind.css` only when many elements repeat the same classes.
5. **Write every class in full** where it is used: Tailwind finds classes by reading the files in
   `public/`, so a class pieced together in JavaScript (`'bg-' + colour`) is never in the
   stylesheet. A script that adds a class writes its whole name.
6. **Never write `public/assets/css/style.css`.** The build makes it, and refuses a site that has one
   written by hand. A class does what a `<style>` block or a `style=""` attribute would.
7. **No server, so no forms of its own.** A form may only send to the customer's form service, by
   its `https://` address. Contact is by links: `tel:`, `https://wa.me/<number>`, `mailto:`, a map link.
8. **Nothing from other sites** except an embed a third-party service gives for itself (a map, a
   booking widget) when the customer asked for it. No CDN libraries (Tailwind CSS from a CDN
   included: the site has it already), no web fonts unless asked.
9. **Images**: you can write text files only. Use SVG for drawings and icons, and
   `/assets/img/placeholder.svg` where a photo of the customer's will go. Every `<img>` has `alt`
   (`alt=""` for decoration), `width` and `height`.
10. **Replace the example details.** The template's phone number, WhatsApp link, email address and
    map are examples: put in the customer's, or take the item out. Never leave an example on a
    finished site, and never invent a customer's details.
11. **Pages are accessible**: one `<h1>` per page, headings in order, text that reads well on its
    background, buttons and links with words on them.
12. **Never read, print or commit secrets.** `.env` belongs to the server.

## Do not change

`Dockerfile`, `compose.yaml`, `docker/`, `bin/`, `.dockerignore` and `.env`. The address `/up` is the
platform's (it tells the server the site is up): no page may be called `up`. If a request seems to
need one of these changed, stop and report it.

## Commands

```bash
python3 docker/check-site.py public   # the check bin/test runs: HTML, links, files, navigation
bin/test                              # makes the stylesheet and runs the check in a clean container
bin/deploy                            # build the site's image, restart it, wait for /up and /
```

An error in `tailwind.css` (an unknown class after `@apply`, a brace left open) stops `bin/test`
before the check: Tailwind's message names it.

## Definition of done

- `bin/test` passes, and `bin/deploy` ends with `Live: https://…`.
- Every new page is in the navigation of every page.
- The pages look right on a phone as well as a computer (`sm:`, `md:` and `lg:` classes for wider
  screens, as the template's sections have them).
- Your final message says in plain language what the customer's site now has, and names anything
  you could not do (photos to add, a form service to sign up for).

If a step fails and you cannot fix it within a few attempts, stop, leave the last working version
deployed, and report what failed. A working site with one section missing is better than a broken one.
