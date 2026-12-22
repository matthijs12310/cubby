<!-- Can friends start the server? A little picture shows what a friend does. -->
<script>
  import { STARTERS } from "../starters.js";
  import { wizard } from "../wizard.svelte.js";
  import Title from "./Title.svelte";

  let { form } = $props();
  const starters = $derived(
    STARTERS.filter(({ id }) => id !== "railway" || !(form.isTerraria || form.isBedrock)),
  );
</script>

<Title text="Can friends start the server?" />
<div class={["starters", { two: starters.length === 2 }]}>
  {#each starters as { id, title, about }}
    <button type="button" aria-pressed={form.starter === id} onclick={() => wizard.pick("starter", id)}>
      {#if id === "link"}
        <span class="picture"><b>Survival</b><span class="start">Start</span></span>
      {:else if id === "railway"}
        <span class="picture minecraft"><span class="server">Survival</span><span>Logging in...</span></span>
      {:else}
        <span class="picture"
          ><span class="talk">Can you start it?</span><span class="talk mine">Sure</span></span
        >
      {/if}
      <b class="name">{title}</b><span class="dim">{about}</span>
    </button>
  {/each}
</div>

<style>
  .starters {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }
  .two {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  button {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 10px 10px 15px;
    font-size: 14px;
    text-align: left;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.14s;
  }
  button:hover {
    border-color: var(--dim);
  }
  button:active {
    transform: scale(0.98);
  }
  .name {
    font-size: 16px;
  }

  .picture {
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 9px;
    height: 128px;
    margin-bottom: 9px;
    padding: 13px;
    overflow: hidden;
    font-size: 13px;
    background: var(--picture);
    border: 1px solid var(--line);
    border-radius: 9px;
  }
  .start {
    padding: 5px;
    color: var(--on-accent);
    font-weight: 650;
    text-align: center;
    background: var(--accent);
    border-radius: 7px;
  }
  .minecraft {
    color: #e8e0d6;
    font: 12.5px var(--mono);
    background: #2a221a;
    border-color: #4a3c2e;
  }
  .server {
    padding: 8px;
    background: #0006;
    border: 1px solid #fff;
  }
  .talk {
    align-self: flex-start;
    padding: 6px 10px;
    background: var(--line);
    border-radius: 10px 10px 10px 3px;
  }
  .mine {
    align-self: flex-end;
    color: var(--on-accent);
    background: var(--accent);
    border-radius: 10px 10px 3px 10px;
  }

  @media (max-width: 560px) {
    .starters,
    .two {
      grid-template-columns: minmax(0, 1fr);
    }
    button {
      display: grid;
      grid-template-columns: 128px 1fr;
      gap: 2px 13px;
      padding: 10px;
    }
    .picture {
      grid-row: 1 / 3;
      height: 96px;
      margin: 0;
    }
    .name {
      align-self: end;
    }
  }
</style>
