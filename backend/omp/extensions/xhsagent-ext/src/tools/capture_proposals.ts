/** xhs_capture_proposals — list read-only EvidenceProposals derived from distilled captures. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { get } from "../api_client.js";
import { textResult } from "../types.js";

interface CaptureProposal {
  proposal_id: string;
  thesis?: string;
  status?: string;
  capture_id?: string;
  [key: string]: unknown;
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    limit: pi.zod.number().default(20).describe("Max proposals to return (1-100)"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_capture_proposals",
    label: "XHS Capture Proposals",
    description:
      "List read-only EvidenceProposals derived from distilled captures. " +
      "These await human review and never auto-apply to the PersonalModel.",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const proposals = (await get("/captures/proposals", {
          limit: params.limit,
        })) as CaptureProposal[];
        if (!proposals.length) return textResult("No capture proposals yet.", { proposals: [] });
        const lines = [`Capture EvidenceProposals (${proposals.length}):`];
        for (const proposal of proposals) {
          lines.push(
            `  - ${proposal.proposal_id} [${proposal.status || "pending"}] ${proposal.thesis || ""}`,
          );
        }
        lines.push("Review proposals in /brain before any PersonalModel revision.");
        return textResult(lines.join("\n"), { proposals: [...proposals] });
      } catch (err) {
        return textResult(`Failed to list capture proposals: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
