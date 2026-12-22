<!-- How the friends page looks: a small example, its colors, a picture and a text. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import ServerIcon from "../../components/ServerIcon.svelte";
  import TextField from "../../components/TextField.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { Message } from "../../lib/message.svelte.js";
  import { growIn } from "../../lib/motion.svelte.js";
  import { pickPicture, smallerPicture } from "../../lib/pictures.js";
  import { changeServer, sendChange } from "../../lib/servers.svelte.js";
  import { theme, THEMES } from "../../lib/theme.svelte.js";

  let { server } = $props();

  const PICTURE = { size: 1600, maxBytes: 800_000 };
  const look = $derived(server.look ?? {});
  const picked = $derived(look.theme ?? "");
  const photo = $derived(look.bg ? `url(/api/mc/servers/${server.id}/pic/bg?v=${look.bg})` : null);

  // The theme of this Cubby would look the same as "Same as Cubby".
  const themes = $derived([
    { id: "", name: "Same as Cubby" },
    ...THEMES.map(({ id, name }) => ({ id: id || "cubby", name })).filter(
      ({ id }) => id !== (theme.id || "cubby") || id === picked,
    ),
  ]);

  const message = new Message();

  /** Shows it at once, before it is saved. */
  async function change(part) {
    changeServer(server.id, { look: { ...look, ...part } });
    try {
      await sendChange(server.id, { look: part });
    } catch (error) {
      message.error(error.message);
    }
  }

  let timer;
  function typeText(text) {
    changeServer(server.id, { look: { ...look, text } });
    clearTimeout(timer);
    timer = setTimeout(() => change({ text }), 700);
  }

  async function changePicture(button, busy) {
    const file = await pickPicture();
    busy();
    const image = await smallerPicture(file, PICTURE);
    await sendChange(server.id, { image }, "PUT", "/pic/bg");
  }
</script>

<div class="look">
  <div
    class={["example", { photo }]}
    data-theme={picked || undefined}
    style:--photo={photo}
    aria-hidden="true"
  >
    <div>
      <span class="row"
        ><span class="tile on"><ServerIcon {server} size={22} /></span><b class="one-line">{server.name}</b
        ></span
      >
      {#if look.text?.trim()}<p class="dim">{look.text}</p>{/if}
      <span class="start">Start</span>
    </div>
  </div>
  <div class="themes-row" role="group" aria-label="Colors">
    {#each themes as { id, name } (id)}
      <button
        type="button"
        title={name}
        aria-label={name}
        aria-pressed={id === picked}
        onclick={() => change({ theme: id })}
      >
        <span class="theme-color" data-theme={id || undefined}></span>
      </button>
    {/each}
  </div>
  <div class="row">
    <WorkButton class="grow" icon="folder" {message} onclick={changePicture}>Background picture</WorkButton>
    {#if photo}
      <button
        type="button"
        class="btn square"
        title="No picture"
        aria-label="No picture"
        in:growIn
        onclick={() => change({ bg: "" })}><Icon name="x" size={16} /></button
      >
    {/if}
  </div>
  <MessageLine message={message.current} />
  <TextField
    value={look.text}
    maxlength="120"
    placeholder="Text for your friends"
    aria-label="Text for your friends"
    onchange={typeText}
  />
</div>

<style>
  .look {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-top: 4px;
  }
  .example {
    display: grid;
    place-items: center;
    height: 172px;
    padding: 14px;
    overflow: hidden;
    color: var(--ink);
    background-color: var(--bg);
    border: 1px solid var(--line);
    border-radius: 12px;
    transition:
      background-color 0.3s,
      color 0.3s;
  }
  .example > div {
    display: flex;
    flex-direction: column;
    gap: 9px;
    width: min(210px, 100%);
    font-size: 13px;
  }
  .example.photo > div {
    padding: 11px;
    background: color-mix(in srgb, var(--bg) 86%, transparent);
    border: 1px solid var(--line);
    border-radius: 12px;
  }
  b {
    font-size: 17px;
  }
  p {
    display: -webkit-box;
    overflow: hidden;
    overflow-wrap: anywhere;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }
  .start {
    padding: 7px;
    color: var(--on-accent);
    font-weight: 650;
    text-align: center;
    background: var(--accent);
    border-radius: 8px;
  }
  .themes-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .themes-row button {
    padding: 3px;
    border: 1px solid transparent;
    border-radius: 11px;
    transition:
      border-color 0.2s,
      transform 0.14s;
  }
  .themes-row button:active {
    transform: scale(0.94);
  }
  .themes-row [aria-pressed="true"] {
    border-color: var(--accent);
  }
  .theme-color {
    width: 34px;
    height: 34px;
    border-radius: 8px;
  }
  .theme-color::after {
    width: 16px;
    height: 16px;
    border-radius: 5px;
  }
</style>
