/** xhs_capture_distill — distill a capture into a knowledge card + read-only EvidenceProposal. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { post } from "../api_client.js";
import { textResult } from "../types.js";

interface DistillResponse {
  capture: {
    capture_id: string;
    status: string;
    distilled_card?: { thesis?: string; [key: string]: unknown } | null;
  };
  proposal: {
    proposal_id: string;
    status?: string;
    [key: string]: unknown;
  };
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    capture_id: pi.zod.string().describe("Capture item ID returned by xhs_capture"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_capture_distill",
    label: "XHS Capture Distill",
    description:
      "Distill a Capture Inbox item into a structured knowledge card and a read-only EvidenceProposal " +
      "awaiting human review. Never mutates the PersonalModel.",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const result = (await post(
          `/captures/${encodeURIComponent(params.capture_id)}/distill`,
        )) as DistillResponse;
        const thesis = result.capture.distilled_card?.thesis || "(no thesis extracted)";
        const lines = [
          `Distilled: ${result.capture.capture_id}`,
          `  Status: ${result.capture.status}`,
          `  Thesis: ${thesis}`,
          `  Proposal: ${result.proposal.proposal_id} (read-only, pending human review)`,
          "Review the proposal in /brain; only explicit human approval can change the PersonalModel.",
        ];
        return textResult(lines.join("\n"), { ...result });
      } catch (err) {
        return textResult(`Failed to distill capture: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
