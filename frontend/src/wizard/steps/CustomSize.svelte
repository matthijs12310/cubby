<!-- After "Huge": you choose how much memory and CPU. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

{#snippet slider(name, icon, label, unit, limits)}
  <label class="slider">
    <span class="row"><Icon name={icon} /><span class="grow">{label}</span><b>{form[name]}{unit}</b></span>
    <input type="range" {name} {...limits} bind:value={form[name]} oninput={() => form.save()} />
  </label>
{/snippet}

<Title text="How big?" />
<div class="fits">
  <Icon name="users" size={26} /><b>up to {form.players}</b><span class="dim">players*</span>
</div>
<p class="dim note">More memory is for mods and big worlds, not for more players.</p>
{@render slider("memoryGB", "disk", "Memory", " GB", { min: 8, max: 32, step: 4 })}
{@render slider("cpu", "cpu", "CPU", "", { min: 4, max: 16, step: 2 })}
<p class="dim small">
  * An estimate. It can be more or less, that depends on what players do and on your plugins.
</p>

<style>
  .fits {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    padding: 8px 0;
  }
  .fits :global(.icon) {
    color: var(--accent);
  }
  .fits b {
    font-size: 28px;
    letter-spacing: -0.01em;
  }
  .note {
    margin: 0 0 6px;
    text-align: center;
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
