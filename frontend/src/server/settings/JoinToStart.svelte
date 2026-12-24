<!-- Friends join one fixed address, and the server starts. A small listener on Railway waits for them. -->
<script>
  import Choices from "../../components/Choices.svelte";
  import CopyButton from "../../components/CopyButton.svelte";
  import Details from "../../components/Details.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import RailwayConnect, { lookForRailway } from "../../components/RailwayConnect.svelte";
  import RailwaySteps from "../../components/RailwaySteps.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import { api } from "../../lib/api.js";
  import { Message } from "../../lib/message.svelte.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import { linkTo } from "../../lib/page.svelte.js";
  import { changeServer, isRunning, loadServers } from "../../lib/servers.svelte.js";

  let { server } = $props();

  const WHO = [
    { id: "anyone", icon: "users", name: "Anyone", title: "Everyone who knows the address" },
    {
      id: "whitelist",
      icon: "lock",
      name: "Whitelist",
      title: "The whitelist and operators in the Players tab",
    },
    { id: "custom", icon: "pencil", name: "Custom", title: "Only the players you type" },
  ];
  const who = $derived(server.gate_who || "anyone");
  const message = new Message();

  /** `change` is like {action: "on"}, {who: "anyone"}, {names: "Steve, Alex"} or {address: "..."}. */
  async function send(change) {
    try {
      const [{ server: changed }] = await Promise.all([
        api("POST", `/api/mc/servers/${server.id}/gate`, change),
        change.action === "on" && lookForRailway(),
      ]);
      changeServer(server.id, { gate_token: undefined, gate_address: undefined, ...changed });
      if (isRunning(server)) loadServers(); // it may need a restart
    } catch (error) {
      message.error(error.message);
    }
  }
</script>

<Setting
  name="Join to start"
  title="Friends join one fixed address in Minecraft and the server starts. Needs a free Railway account. Minecraft older than 1.20.5 shows the real address instead."
>
  <Switch
    isOn={!!server.gate_token}
    question={{ title: "Turn join to start off?", text: "The Railway address stops working." }}
    onchange={(isOn) => send({ action: isOn ? "on" : "off" })}
  />
</Setting>
<MessageLine message={message.current} />

{#if server.gate_token}
  <div class="column" transition:openDown>
    {#if server.gate_address}
      <div class="column" transition:openDown>
        <CopyButton text={server.gate_address} />
        <a class="btn compact manage" href={linkTo.railway()}
          ><Icon name="gear" size={16} />Manage addresses</a
        >
      </div>
    {/if}
    <Choices
      class="choices-row"
      label="Who can start the server"
      options={WHO}
      picked={who}
      onpick={({ id }) => send({ who: id })}
    >
      {#snippet option({ icon, name })}<Icon name={icon} /><b>{name}</b>{/snippet}
    </Choices>
    {#if who === "custom"}
      <div transition:openDown>
        <input
          class="field"
          value={(server.gate_names ?? []).join(", ")}
          placeholder="Steve, Alex"
          aria-label="Players who can start it"
          autocomplete="off"
          spellcheck="false"
          onchange={(event) => send({ names: event.currentTarget.value })}
        />
      </div>
    {/if}
    <RailwayConnect
      address={server.gate_address}
      serverId={async () => server.id}
      onconnected={(changed) => {
        changeServer(server.id, changed);
        if (isRunning(server)) loadServers(); // it may need a restart
      }}
    />
    <Details title="With a terminal">
      <RailwaySteps code={server.gate_token} />
      <input
        class="field"
        value={server.gate_address ?? ""}
        placeholder="name.proxy.rlwy.net:12345"
        aria-label="Address from Railway"
        autocomplete="off"
        spellcheck="false"
        onchange={(event) => send({ address: event.currentTarget.value })}
      />
    </Details>
  </div>
{/if}

<style>
  .manage {
    align-self: flex-start;
  }
</style>
