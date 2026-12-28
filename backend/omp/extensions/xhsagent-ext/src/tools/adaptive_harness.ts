/** xhs_adaptive_harness — read the Adaptive Harness gate and variant availability. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { get } from "../api_client.js";
import { textResult } from "../types.js";

interface AdaptiveVariantInfo {
  allowed: boolean;
  policy_spec: string;
  policy_available: boolean;
  default_policy_unchanged: boolean;
  budgets: Record<string, number>;
  gate: {
    status: string;
    eligible: boolean;
    opted_in: boolean;
    reason: string;
    failed_gates?: string[];
  };
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({});

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_adaptive_harness",
    label: "Personal Growth OS Adaptive Harness",
    description:
      "Read the Adaptive Harness gate state and controlled GrowthBudgetPolicy variant availability. Read-only; never applies the variant.",
    parameters: schema,
    async execute(_id, _params, _signal, _onUpdate, _ctx) {
      try {
        const info = (await get("/growth/adaptive-harness/variant")) as AdaptiveVariantInfo;
        const lines = [
          `Adaptive Harness gate: ${info.gate?.status}`,
          `  Eligible (offline 4-gate eval): ${info.gate?.eligible}`,
          `  Explicit opt-in: ${info.gate?.opted_in}`,
          `  Variant allowed: ${info.allowed}`,
          `  Policy available: ${info.policy_available}`,
          `  Variant spec: ${info.policy_spec}`,
          `  Reason: ${info.gate?.reason}`,
        ];
        const budgets = Object.entries(info.budgets || {});
        if (budgets.length) {
          lines.push(
            `  Budgets: ${budgets.map(([phase, value]) => `${phase}=${value}`).join(", ")}`,
          );
        }
        return textResult(lines.join("\n"), { ...info });
      } catch (err) {
        return textResult(`Failed to read adaptive harness: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
