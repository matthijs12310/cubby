<!-- What you are going to do, as a line with numbers. -->
<script>
  /** A list of [what, more about it]. */
  let { steps } = $props();
</script>

<div class="path">
  {#each steps as [what, more], index}
    <div class="step">
      <span class="number">{index + 1}</span>
      <div>{what}<small>{more}</small></div>
    </div>
  {/each}
</div>

<style>
  .path {
    display: flex;
    flex-direction: column;
    width: min(330px, 100%);
    margin: 10px auto 0;
  }
  .step {
    position: relative;
    display: flex;
    gap: 14px;
    min-height: 64px;
  }
  .step > div {
    padding-top: 5px;
  }
  /* The line to the next number */
  .step:not(:last-child)::before {
    content: "";
    position: absolute;
    left: 15px;
    top: 35px;
    bottom: 3px;
    width: 2px;
    background: var(--line);
  }
  .number {
    display: grid;
    place-items: center;
    flex: none;
    width: 32px;
    height: 32px;
    color: var(--accent);
    font-size: 14px;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 50%;
  }
  small {
    display: block;
    color: var(--dim);
    font-size: 13.5px;
    font-weight: 500;
  }
</style>
