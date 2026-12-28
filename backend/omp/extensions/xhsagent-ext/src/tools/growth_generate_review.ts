/** xhs_growth_generate_review — generate and persist a periodic growth review. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { post } from "../api_client.js";
import { textResult } from "../types.js";

interface GeneratedReview {
  review_id: string;
  snapshot_id?: string;
  period_days: number;
  created_at: string;
  markdown_brief: string;
  next_cycle_topics?: string[];
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    period_days: pi.zod.number().default(7).describe("Review period in days (1-365)"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_growth_generate_review",
    label: "Personal Growth OS Generate Review",
    description:
      "Generate and persist a periodic Personal Growth review brief from durable records. Read-only with respect to PersonalModel.",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const review = (await post("/growth/reviews/generate", {
          period_days: params.period_days,
        })) as GeneratedReview;
        const lines = [
          `Generated periodic review ${review.review_id} (${review.period_days}d)`,
          `Snapshot: ${review.snapshot_id || "—"}`,
          "",
          review.markdown_brief || "(empty brief)",
        ];
        return textResult(lines.join("\n"), { ...review });
      } catch (err) {
        return textResult(`Failed to generate growth review: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
