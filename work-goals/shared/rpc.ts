import { defineRpc } from "@getpaseo/plugin";
import { z } from "zod";

const text = z.string();
const row = z.object({
  title: text,
  result: text,
  worker: text,
  criteria: text.optional(),
  after: z.array(text).optional(),
});
const goal = z.object({
  id: text,
  title: text,
  agent: text,
  kind: z.enum(["code", "artifact"]),
  phase: z.enum(["planning", "ready", "queued", "running", "review", "done"]),
  plans: z.record(text, row),
  tasks: z.record(text, row),
  questions: z.record(text, z.object({ question: text, impact: text })),
  revisions: z.array(z.object({ spec: text, branch: text })),
  result: text,
  verification: text,
  events: z.array(
    z.object({
      action: text,
      at: text,
      revision: z.number(),
      fields: z.record(text, z.unknown()),
    }),
  ),
});
export type Goal = z.infer<typeof goal>;
export const list = defineRpc({
  name: "list",
  input: z.object({}),
  output: z.array(goal),
});
export const dispatch = defineRpc({
  name: "dispatch",
  input: z.object({ id: text, revision: z.number().int().positive() }),
  output: goal,
});
export const complete = defineRpc({
  name: "complete",
  input: z.object({ id: text }),
  output: goal,
});
