/** xhs_growth_reviews — list saved periodic Personal Growth review briefs. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { get } from "../api_client.js";
import { textResult } from "../types.js";

interface PeriodicReview {
  review_id: string;
  period_days: number;
  created_at: string;
  snapshot_id?: string;
  markdown_brief: string;
  next_cycle_topics?: string[];
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    limit: pi.zod.number().default(10).describe("Maximum reviews to return (1-100)"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_growth_reviews",
    label: "Personal Growth OS Reviews",
    description: "List saved periodic Personal Growth review briefs for the owner (read-only).",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const reviews = (await get("/growth/reviews", {
          limit: params.limit,
        })) as PeriodicReview[];
        if (!reviews.length) {
          return textResult("No periodic reviews yet. Use xhs_growth_generate_review to create one.", {
            reviews: [],
          });
        }
        const lines = [`Periodic Growth Reviews (${reviews.length}):`];
        for (const review of reviews) {
          lines.push(
            `\n--- ${review.review_id} · ${review.period_days}d · ${review.created_at} ---`,
          );
          lines.push(review.markdown_brief || "(empty brief)");
        }
        return textResult(lines.join("\n"), { ...{ reviews: [...reviews] } });
      } catch (err) {
        return textResult(`Failed to list growth reviews: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
