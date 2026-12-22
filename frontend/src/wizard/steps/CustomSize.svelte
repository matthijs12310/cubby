<!-- After "Huge": you choose how much memory and CPU. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

{#snippet slider(name, icon, label, unit, limits)}
  <label class="slider">
    <span class="f"><Icon name={icon} /><span class="g">{label}</span><b>{form[name]}{unit}</b></span>
    <input type="range" {name} {...limits} bind:value={form[name]} oninput={() => form.save()} />
  </label>
{/snippet}

<Title text="How big?" />
<div class="players">
  <Icon name="users" size={26} /><b>about {form.players}</b><span class="dim">players</span>
</div>
{@render slider("memoryGB", "disk", "Memory", " GB", { min: 8, max: 32, step: 4 })}
{@render slider("cpu", "bolt", "CPU", "", { min: 4, max: 16, step: 2 })}

<style>
  .players {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    padding: 8px 0;
  }
  .players :global(.i) {
    color: var(--ac);
  }
  .players b {
    font-size: 28px;
    letter-spacing: -0.01em;
  }
  .slider {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 12px 15px;
    border: 1px solid var(--line);
    border-radius: 13px;
  }
  .slider b {
    font-size: 17px;
  }
</style>
