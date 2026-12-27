/** xhs_capture — save a note, quote, reflection, or URL into the Capture Inbox. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { post } from "../api_client.js";
import { textResult } from "../types.js";

interface CaptureItemResponse {
  capture_id: string;
  title: string;
  source_kind: string;
  trust_class: string;
  verified: boolean;
  status: string;
  tags: string[];
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    content: pi.zod.string().describe("Text to capture (note, snippet, URL, or reflection)"),
    title: pi.zod.string().optional().describe("Optional short title"),
    source_kind: pi.zod
      .enum(["note", "url", "conversation", "reflection", "code", "rss"])
      .default("note")
      .describe("Where the capture came from"),
    tags: pi.zod.array(pi.zod.string()).optional().describe("Optional tags"),
    source_ref: pi.zod.string().optional().describe("Source URL or reference"),
    account_id: pi.zod.string().optional().describe("Optional bound XHS account id"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_capture",
    label: "XHS Capture",
    description:
      "Quickly capture a thought, quote, reflection, or URL into the Personal Growth Capture Inbox. " +
      "Captured items are stored as evidence only and never directly modify the PersonalModel.",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const body: Record<string, unknown> = {
          content: params.content,
          source_kind: params.source_kind,
        };
        if (params.title) body.title = params.title;
        if (params.tags && params.tags.length) body.tags = params.tags;
        if (params.source_ref) body.source_ref = params.source_ref;
        if (params.account_id) body.account_id = params.account_id;

        const item = (await post("/captures", body)) as CaptureItemResponse;
        const lines = [
          `Captured: ${item.capture_id}`,
          `  Title: ${item.title || "(untitled)"}`,
          `  Source: ${item.source_kind} (trust=${item.trust_class}, verified=${item.verified})`,
          `  Status: ${item.status}`,
        ];
        if (item.tags && item.tags.length) lines.push(`  Tags: ${item.tags.join(", ")}`);
        lines.push("Next: call xhs_capture_distill to extract a knowledge card + read-only EvidenceProposal.");
        return textResult(lines.join("\n"), { ...item });
      } catch (err) {
        return textResult(`Failed to capture: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
