import { useEffect, useRef, useState } from "react";
import { Linking, Pressable, ScrollView, Text, View } from "react-native";
import {
  useRpc,
  type PluginClientContext,
  type PluginScreenProps,
  type PluginSidebarItemProps,
} from "@getpaseo/plugin/client";
import { SidebarRow } from "@getpaseo/plugin/client/ui";
import { dispatch, list, type Goal } from "./shared/rpc";

const phases = {
  planning: "기획 중",
  ready: "위임 가능",
  queued: "메인 인수 대기",
  running: "실행 중",
  review: "PR 검토 대기",
  done: "완료",
};
const actions: Record<string, string> = {
  create: "목표 등록",
  plan: "기획 등록",
  report: "결과 제출",
  ask: "판단 요청",
  decide: "결정",
  approve: "명세 확정",
  replan: "재기획",
  dispatch: "위임 요청",
  begin: "실행 시작",
  task: "작업 등록",
  claim: "담당 배정",
  review: "PR 검토 요청",
  deliver: "산출물 제출",
  merged: "병합 확인",
};

function Screen({ theme, layout, navigation, host }: PluginScreenProps) {
  const load = useRpc(list);
  const send = useRpc(dispatch);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [opened, setOpened] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [refresh, setRefresh] = useState(0);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await load({});
        if (current) {
          setGoals(next);
          setLoaded(true);
          setError("");
        }
      } catch (e) {
        if (current) setError(String(e));
      } finally {
        if (current) timer = setTimeout(poll, 15000);
      }
    }
    void poll();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [load, refresh]);
  const [error, setError] = useState("");
  const colors = theme.colors;
  const line = (s: string, heading = false) => (
    <Text
      selectable
      style={{
        color: heading ? colors.foreground : colors.foregroundMuted,
        fontSize: heading ? 18 : 14,
        fontWeight: heading ? "600" : "400",
        lineHeight: heading ? 26 : 21,
      }}
    >
      {s}
    </Text>
  );
  const button = (label: string, act: () => void, disabled = false) => (
    <Pressable
      accessibilityRole="button"
      disabled={disabled}
      onPress={act}
      style={{ paddingVertical: 7, alignSelf: "flex-start" }}
    >
      <Text
        style={{
          color: disabled ? colors.foregroundMuted : colors.accent,
          fontWeight: "600",
        }}
      >
        {label}
      </Text>
    </Pressable>
  );
  const chat = (g: Goal) =>
    button("메인 대화 열기", () => {
      try {
        if (!navigation)
          throw new Error("현재 클라이언트에서 대화를 열 수 없습니다.");
        navigation.openAgent({
          agentId: g.agent,
          serverId: host.id,
          focusHost: true,
        });
      } catch (e) {
        setNotice(String(e));
      }
    });
  const ready = goals.filter(
    (g) => g.phase === "ready" && !Object.keys(g.questions).length,
  );
  async function launch(items: Goal[]) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    const results: string[] = [];
    try {
      for (const g of items) {
        try {
          await send({ id: g.id, revision: g.revisions.length });
          results.push(g.title + " · 위임 요청됨");
        } catch (e) {
          results.push(g.title + " · " + String(e));
        }
      }
    } finally {
      setNotice(results.join("\n"));
      setBusy(false);
      lock.current = false;
      setRefresh((n) => n + 1);
    }
  }
  const needs = goals.filter(
    (g) =>
      Object.keys(g.questions).length ||
      g.phase === "review" ||
      g.phase === "queued",
  );
  const card = {
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 10,
    padding: 14,
    gap: 5,
  };
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.surface0 }}
      contentContainerStyle={{ padding: layout.compact ? 14 : 24, gap: 12 }}
    >
      {line("내 판단이 필요한 목표", true)}
      {error && line("조회 실패 · " + error)}
      {!needs.length &&
        line(
          loaded ? "대기 중인 판단이 없습니다." : "목표를 불러오는 중입니다.",
        )}
      {needs.map((g) => (
        <View key={g.id} style={card}>
          {line(g.title, true)}
          {Object.entries(g.questions).map(([id, q]) => (
            <View key={id}>
              {line(q.question)}
              {line("영향 · " + q.impact)}
            </View>
          ))}
          {g.phase === "queued" &&
            line(
              "메인이 실행 요청을 인수하기 전입니다. 지연되면 대화에서 확인하세요.",
            )}
          {g.phase === "review" && (
            <>
              {line(g.verification)}
              {button("PR 검토하기", () => {
                void Linking.openURL(g.result).catch((e) =>
                  setNotice(String(e)),
                );
              })}
            </>
          )}
          {chat(g)}
        </View>
      ))}
      {line("위임 가능한 목표", true)}
      {ready.map((g) => (
        <View key={g.id}>
          {line(g.title + " · 명세 v" + g.revisions.length)}
          {button("이 목표 위임", () => void launch([g]), busy)}
        </View>
      ))}
      {ready.length
        ? button(
            "준비된 목표 " + ready.length + "건 일괄 위임",
            () => void launch(ready),
            busy,
          )
        : line("확정 후 위임할 목표가 없습니다.")}
      {notice && line(notice)}
      {line("전체 목표", true)}
      {loaded &&
        !goals.length &&
        line(
          "메인 대화에서 목표와 원하는 결과를 설명하고 목표 등록을 요청하세요.",
        )}
      {goals.map((g) => (
        <View key={g.id} style={card}>
          {line(g.title, true)}
          {line(phases[g.phase])}
          {button(opened === g.id ? "상세 접기" : "명세·진행·결정 보기", () =>
            setOpened(opened === g.id ? null : g.id),
          )}
          {opened === g.id && (
            <>
              {Object.entries(g.plans).map(([k, r]) => (
                <View key={k}>
                  {line("기획 · " + r.title + " · " + (r.result || "진행 중"))}
                </View>
              ))}
              {g.revisions.map((r, i) => (
                <View key={i}>
                  {line("명세 v" + (i + 1), true)}
                  {line(r.spec)}
                  {g.kind === "code" && line("통합 브랜치 · " + r.branch)}
                </View>
              ))}
              {Object.entries(g.tasks).map(([k, r]) => (
                <View key={k}>
                  {line("실행 · " + r.title)}
                  {line(
                    (r.criteria || "") +
                      " · " +
                      (r.result || r.worker || "배정 대기"),
                  )}
                </View>
              ))}
              {g.result && line("결과 · " + g.result + "\n" + g.verification)}
              {line("결정과 작업 기록", true)}
              {g.events
                .slice()
                .reverse()
                .map((ev, i) => (
                  <View key={i}>
                    {line(
                      new Date(ev.at).toLocaleString("ko-KR") +
                        " · " +
                        (actions[ev.action] || ev.action),
                    )}
                    {line(
                      Object.values(ev.fields)
                        .filter((v) => typeof v === "string")
                        .join(" · "),
                    )}
                  </View>
                ))}
              {chat(g)}
            </>
          )}
        </View>
      ))}
      {button("새로고침", () => setRefresh((n) => n + 1))}
    </ScrollView>
  );
}
function Item({ openScreen, currentScreen }: PluginSidebarItemProps) {
  return (
    <SidebarRow
      icon="ListChecks"
      label="목표별 작업"
      active={currentScreen?.screenId === "goals"}
      onPress={() => openScreen({ screenId: "goals" })}
    />
  );
}
export default function contribute(client: PluginClientContext) {
  client.addScreen({
    id: "goals",
    title: "목표별 작업",
    Component: (props) => <Screen key={props.host.id} {...props} />,
  });
  client.addSidebarHeaderItem({
    id: "goals",
    title: "목표별 작업",
    Component: Item,
  });
  return () => {};
}
