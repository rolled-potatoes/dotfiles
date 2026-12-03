import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { homedir } from "node:os";
import { join } from "node:path";
import type { PluginServerContext } from "@getpaseo/plugin/server";
import { list, dispatch, complete } from "./shared/rpc.ts";

const directory = join(homedir(), ".local", "share", "work-goals");
const run = promisify(execFile);
async function invoke(...args: string[]) {
  const { stdout } = await run(
    "python3",
    [join(directory, "goals.py"), ...args],
    { timeout: 50000, maxBuffer: 32 * 1024 * 1024 },
  );
  return JSON.parse(stdout);
}
export default function contribute(server: PluginServerContext) {
  server.handle(list, () => invoke("list"));
  server.handle(dispatch, ({ id, revision }) =>
    invoke("dispatch", "--", id, String(revision)),
  );
  server.handle(complete, ({ id }) => invoke("complete", "--", id));
  server.addHook("agent.open.before", async ({ request }) => ({
    ...request,
    env: { ...request.env, WORK_GOALS_AGENT: request.agentId },
    appendSystemPrompt: [
      ...(request.appendSystemPrompt ?? []),
      `목표별 작업에 등록하거나 등록된 목표를 기획·실행하는 요청이면 ${directory}/GUIDE.md 지침을 따른다. 목표 명령은 python3 "${directory}/goals.py"로 실행한다.`,
    ],
  }));
  return () => {};
}
