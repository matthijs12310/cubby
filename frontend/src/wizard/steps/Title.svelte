<!-- The question of a step. -->
<script>
  let { text, about = "" } = $props();
</script>

<p class="title" tabindex="-1">{text}</p>
{#if about}<p class="about">{about}</p>{/if}

<style>
  .title {
    margin: 2px 0 4px;
    font-size: 22px;
    font-weight: 650;
    text-align: center;
    outline: 0;
  }
  .about {
    margin: -8px 0 4px;
    color: var(--dim);
    text-align: center;
  }
</style>
