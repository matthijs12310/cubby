# The page of Cubby

Made with [Svelte](https://svelte.dev). One `.svelte` file is one part of the page: its data, its HTML and its style.

Start at `src/App.svelte`: it shows the menu and the page that is open.

| Folder | What is in it |
| --- | --- |
| `src/home` | The Home page. Start at `Home.svelte`. |
| `src/server` | The page of a server. Start at `ServerPage.svelte`. Every tab has its own folder. |
| `src/desktop` | The page of a desktop or devbox. |
| `src/files` | The files: the Files page, and the Files tab of a server. |
| `src/wizard` | The window for a new server, desktop or devbox. Every question is one file in `steps`. |
| `src/connections`, `src/playit`, `src/railway` | The page Connections, and the pages of playit.gg and Railway. |
| `src/move` | The page Move, for another Modal account. |
| `src/search` | The search window (press `/`). |
| `src/menu`, `src/help` | The menu, and the panel with guides. The guides are in `web/guides.md`. |
| `src/components` | Small parts that every page can use, like `PowerButton`. |
| `src/lib` | What the parts share. See below. |

The files in `src/lib` that you need most:

| File | What it does |
| --- | --- |
| `data.svelte.js` | What the page shows: the servers, the players, the desktops. When it changes, the page changes by itself. |
| `page.svelte.js` | Which page is open, and the address of every page. |
| `servers.svelte.js`, `settings.svelte.js` | Everything you can do with a server: start, stop, delete, change a setting. |
| `minecraft.js` | The kinds, sizes and addresses you can choose. |
| `text.js` | Numbers and states as words. |
| `motion.svelte.js` | How things move. |

Style that only one part uses is in that part. What more pages use, also the login page and the friends page, is in `web/style.css`.

You do not need Node to use Cubby: the finished page is `web/dashboard.js`, so a deploy is quick. After a change here, make it again and commit it too:

```sh
npm ci
npm run format
npm run build
```
