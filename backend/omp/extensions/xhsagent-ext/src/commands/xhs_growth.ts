/** /xhs-growth command — inspect growth scorecard, reviews, adaptive harness. */
import type { ExtensionAPI, ExtensionCommandContext } from "@oh-my-pi/pi-coding-agent";

export default function register(pi: ExtensionAPI) {
  pi.registerCommand("xhs-growth", {
    description: "Inspect the Personal Growth scorecard, periodic reviews, and Adaptive Harness gate",
    async handler(args: string, _ctx: ExtensionCommandContext) {
      const period = (args || "").trim();
      pi.sendUserMessage([
        "Inspect the Personal Growth cockpit state (read-only).",
        period ? `Use period_days=${period} for the scorecard if numeric.` : "",
        "",
        "Available growth tools:",
        "- xhs_growth_scorecard: 4D Personal Growth Scorecard",
        "- xhs_growth_reviews: list saved periodic review briefs",
        "- xhs_growth_generate_review: generate a new periodic review brief",
        "- xhs_adaptive_harness: gate status + controlled variant availability",
      ]
        .filter(Boolean)
        .join("\n"));
    },
  });
}
