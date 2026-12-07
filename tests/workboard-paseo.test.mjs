import test from "node:test";
import assert from "node:assert/strict";
import { configure } from "../scripts/configure-workboard-paseo.mjs";

test("fresh host, read-only verification, repair and repeated installation", async () => {
  const bots = [{ id: "ally", name: "Ally" }];
  let profiles = [{ id: "custom", name: "Personal" }];
  let writes = 0;
  const daemon = {
    async invokePluginRpc(plugin, method, q) {
      assert.equal(plugin, "personal-assistants");
      assert.equal(method, "assistants");
      if (q.op === "list") return { bots };
      if (q.op === "get") return { bot: bots.find(b => b.id === q.id) };
      writes++;
      if (q.op === "create") bots.push({ id: "host-local-id", ...q.profile });
      else Object.assign(bots.find(b => b.id === q.id), q.profile);
      return {};
    },
    async getDaemonConfig() { return { config: { agentProfiles: profiles } }; },
    async patchDaemonConfig(value) { writes++; profiles = structuredClone(value.agentProfiles); },
  };
  await assert.rejects(() => configure(daemon, true), /설정이 필요한/);
  assert.equal(writes, 0);
  await configure(daemon, false);
  assert.equal(bots.length, 2);
  assert.equal(profiles.length, 5);
  await configure(daemon, true);
  await configure(daemon, false);
  assert.equal(writes, 2);
  Object.assign(bots[1], { role: "outdated", history: ["conversation"], memoryEnabled: true });
  Object.assign(profiles[1], { systemPrompt: "old", model: "user-choice" });
  await configure(daemon, false);
  assert.deepEqual(bots[1].history, ["conversation"]);
  assert.equal(bots[1].memoryEnabled, true);
  assert.equal(profiles[1].model, "user-choice");
  assert.equal(writes, 4);
  profiles.push({ id: "foreign", name: profiles[1].name });
  await assert.rejects(() => configure(daemon, false), /충돌/);
  assert.equal(writes, 4);
});
