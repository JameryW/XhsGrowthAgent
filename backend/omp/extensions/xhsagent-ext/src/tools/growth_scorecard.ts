/** xhs_growth_scorecard — read the 4D Personal Growth Scorecard. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { get } from "../api_client.js";
import { textResult } from "../types.js";

interface GrowthDimension {
  key: string;
  weight: number;
  value: number | null;
  has_data: boolean;
  sample_count: number;
  empty_reason: string | null;
  metrics: Record<string, unknown>;
}

interface GrowthScorecard {
  person_id: string;
  period_days: number;
  generated_at: string;
  composite_score: number | null;
  observed_dimensions: number;
  has_any_data: boolean;
  dimensions: Record<string, GrowthDimension>;
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    period_days: pi.zod.number().default(7).describe("Observation window in days (1-365)"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_growth_scorecard",
    label: "Personal Growth OS Scorecard",
    description:
      "Read the owner's 4D Personal Growth Scorecard (cognition, cross-channel reach, relationship trust, leverage ROI) with honest empty states.",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const card = (await get("/growth/scorecard", {
          period_days: params.period_days,
        })) as GrowthScorecard;
        const lines = [
          `Personal Growth Scorecard (${card.period_days}d):`,
          `  Composite: ${card.composite_score !== null ? card.composite_score.toFixed(1) : "no data yet"}`,
          `  Observed dimensions: ${card.observed_dimensions}/4`,
        ];
        for (const dim of Object.values(card.dimensions || {})) {
          if (dim.has_data && dim.value !== null) {
            lines.push(
              `  - ${dim.key}: ${dim.value.toFixed(1)} (weight=${Math.round(dim.weight * 100)}%, samples=${dim.sample_count})`,
            );
            const synced = Number(dim.metrics?.metrics_with_data || 0);
            if (synced > 0) {
              lines.push(
                `      synced views=${Number(dim.metrics?.synced_impressions || 0)}, engagements=${Number(dim.metrics?.synced_engagements || 0)}`,
              );
            }
          } else {
            lines.push(`  - ${dim.key}: no data (${dim.empty_reason || "unknown"})`);
          }
        }
        return textResult(lines.join("\n"), { ...card });
      } catch (err) {
        return textResult(`Failed to get growth scorecard: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
