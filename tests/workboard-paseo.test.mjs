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
  await configure(daemon, true);
  await configure(daemon, false);
  assert.equal(writes, 1);
  // An earlier installation: an outdated role and the retired profiles beside personal ones.
  Object.assign(bots[1], { role: "outdated", history: ["conversation"], memoryEnabled: true });
  profiles.push({ id: "workboard-po-codex", name: "워크보드 PO · Codex" }, { id: "workboard-worker-claude", name: "워크보드 작업자 · Claude" },
    { id: "mine", name: "워크보드 PO" });
  await assert.rejects(() => configure(daemon, true), /이전 프로필 2개/);
  await configure(daemon, false);
  assert.deepEqual(bots[1].history, ["conversation"]);
  assert.equal(bots[1].memoryEnabled, true);
  assert.deepEqual(profiles.map((profile) => profile.id), ["custom", "mine"]);
  assert.equal(writes, 3);
});
