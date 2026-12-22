<!-- How to put the listener on Railway. `code` is the secret code of the server. -->
<script>
  import CopyButton from "./CopyButton.svelte";

  let { code } = $props();

  const RAILWAY = "npx -y @railway/cli";
  const setupCommands = (code) =>
    [
      `${RAILWAY} init --name cubby`,
      `${RAILWAY} add --service minecraft --variables "GATE_URL=${location.origin}/api/gate/${code}"`,
      `${RAILWAY} up --service minecraft`,
      `${RAILWAY} tcp-proxy create --port 25565 --service minecraft`,
    ].join("\n");
</script>

{#snippet command(shown, text)}
  <code>{shown}</code><CopyButton {text} label="Copy" what="Command" small />
{/snippet}

<ol class="steps">
  <li>
    In the <span class="mono">railway</span> folder of this project, log in (free):
    {@render command(`${RAILWAY} login`, `${RAILWAY} login`)}
  </li>
  <li>Run these one by one: {@render command(setupCommands("…"), setupCommands(code))}</li>
  <li>
    On <a class="text-link" href="https://railway.com/dashboard" target="_blank" rel="noopener">Railway</a>,
    turn on Settings, Deploy, Serverless. Not needed on the Free plan.
  </li>
  <li>Paste the address from the last command:</li>
</ol>

<style>
  .text-link {
    color: var(--link);
    text-decoration: underline;
  }

  .steps {
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin: 0;
    padding-left: 20px;
    font-size: 14px;
  }
  code {
    display: block;
    margin: 6px 0;
    padding: 10px;
    font: 12.5px/1.5 var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    background: var(--field);
    border-radius: 9px;
  }
</style>
