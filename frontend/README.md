# The page of Cubby

Made with [Svelte](https://svelte.dev). One `.svelte` file is one part of the page: its data, its HTML and its style.

| Folder | What is in it |
| --- | --- |
| `src/home` | The Home page. Start at `Home.svelte`. |
| `src/wizard` | The window for a new server. Every question is one file in `steps`. |
| `src/components` | Small parts that every page can use, like `PowerButton`. |
| `src/lib` | `data`: what the page shows. `minecraft`: the kinds, sizes and addresses you can choose. `text`: numbers and states as words. `motion`: how things move. |

The page moves here one part at a time. The other parts are still in `web/index.html` and `web/servers.js`. The two talk through `window.cubby` (`src/main.js`) and `src/lib/old-page.js`.

You do not need Node to use Cubby: Modal builds the page when you deploy. To check your changes here:

```sh
npm ci
npm run format
npm run build
```
