import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const botProfile = {
  name: "비서",
  role: "현재 역할은 워크보드 비서입니다. 업무를 맡기거나 세션을 교체하기 전에 ~/.agents/references/workboard/secretary.md와 ~/.agents/skills/workboard-dispatch/SKILL.md를 읽고 적용하세요. 수락된 업무는 Workboard 카드로 만들고, workboard-dispatch의 env -u … paseo run 명령으로 프로젝트 작업 경로에 부모 없는 메인 세션을 하나 시작하세요. 하위 에이전트 생성 도구로 맡기지 마세요. 부모와 작업 경로를 확인한 뒤 세션을 카드에 연결하세요.",
  delegationNote: "사용자가 맡긴 업무와 발견한 업무 제안의 접수, 메인 세션 시작과 교체, 중지 전달, 현황 안내",
};

// Profiles that earlier versions of this script installed.
const retiredProfiles = new Set(["po", "worker"].flatMap((role) => ["codex", "claude"].map((provider) => `workboard-${role}-${provider}`)));

function differs(existing, wanted) {
  return !existing || Object.entries(wanted).some(([key, value]) => existing[key] !== value);
}

export async function configure(daemon, verify) {
  const rpc = async (input) => {
    const reply = await daemon.invokePluginRpc("personal-assistants", "assistants", input);
    if (reply.error) throw new Error(reply.error);
    return reply;
  };
  const { bots } = await rpc({ op: "list", local: true });
  const matches = bots.filter((bot) => bot.name === botProfile.name);
  if (matches.length > 1) throw new Error("동일한 이름의 비서 Bot이 여러 개입니다.");
  const bot = matches.length ? (await rpc({ op: "get", id: matches[0].id })).bot : undefined;
  const previous = (await daemon.getDaemonConfig()).config.agentProfiles ?? [];
  const kept = previous.filter((profile) => !retiredProfiles.has(profile.id));
  const retired = previous.length - kept.length;
  const botChanged = differs(bot, botProfile);
  if (verify && (botChanged || retired))
    throw new Error("설정이 필요한 항목: " + [...(botChanged ? ["비서 Bot"] : []), ...(retired ? [`제거할 이전 프로필 ${retired}개`] : [])].join(", "));
  if (botChanged) {
    await rpc(bot ? { op: "update", id: bot.id, profile: botProfile } : { op: "create", profile: botProfile });
  }
  if (retired) await daemon.patchDaemonConfig({ agentProfiles: kept });
  if (botChanged || retired) await configure(daemon, true);
}

async function main() {
  const verify = process.argv[2] === "verify";
  const plugins = () => JSON.parse(execFileSync("paseo", ["plugin", "ls", "--json"], { encoding: "utf8" }));
  const board = join(homedir(), ".local/share/workboard");
  const workboard = join(homedir(), ".local/bin/workboard");
  const connection = join(board, "runner/connection.mjs");
  const boardRunning = () => plugins().some((p) =>
    p.id === "workboard" && p.status === "running" && p.path === join(board, "paseo"));
  if (!existsSync(workboard) || !existsSync(connection) || !boardRunning()) {
    const installer = join(process.env.WORKBOARD_SOURCE || "", "install.sh");
    if (verify || !process.env.WORKBOARD_SOURCE || !existsSync(installer))
      throw new Error("Workboard 설치본과 실행 중인 플러그인이 필요합니다. WORKBOARD_SOURCE에 work-board 체크아웃 경로를 지정해 설치하세요.");
    execFileSync(installer, ["--paseo"], { stdio: "inherit" });
    if (!boardRunning()) throw new Error("Workboard 플러그인 설치 확인 실패");
  }
  execFileSync(workboard, ["--help"], { stdio: "ignore" });
  const botPlugin = plugins().find((p) => p.id === "personal-assistants");
  if (!botPlugin && !verify) {
    execFileSync("paseo", ["plugin", "install", "https://github.com/zwmmm/paseo-bots-plugin.git",
      "--ref", "1a11156565b93950644ed8441c8955ba74e98001"], { stdio: "inherit" });
  } else if (botPlugin?.status !== "running") {
    throw new Error("Paseo Bots(personal-assistants) 플러그인 실행 상태를 확인하세요.");
  }
  const { connect } = await import(pathToFileURL(connection));
  const daemon = await connect();
  try {
    await configure(daemon, verify);
    console.log("PASS Workboard와 비서 Bot");
  } finally { await daemon.close(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  main().catch((error) => { console.error(error.message); process.exitCode = 1; });
