/** xhs_capture_list — list recent Capture Inbox items. */
import type { ExtensionAPI, ToolDefinition } from "@oh-my-pi/pi-coding-agent";
import { get } from "../api_client.js";
import { textResult } from "../types.js";

interface CaptureListItem {
  capture_id: string;
  title: string;
  source_kind: string;
  status: string;
  trust_class: string;
  verified: boolean;
  created_at?: string;
}

export default function register(pi: ExtensionAPI) {
  const schema = pi.zod.object({
    status: pi.zod
      .enum(["inbox", "distilled", "archived"])
      .optional()
      .describe("Optional capture status filter"),
    source_kind: pi.zod.string().optional().describe("Optional source kind filter"),
    q: pi.zod.string().optional().describe("Optional keyword search"),
    limit: pi.zod.number().default(20).describe("Max captures to return (1-200)"),
  });

  const tool: ToolDefinition<typeof schema> = {
    name: "xhs_capture_list",
    label: "XHS Capture List",
    description: "List recent items in the Personal Growth Capture Inbox (read-only).",
    parameters: schema,
    async execute(_id, params, _signal, _onUpdate, _ctx) {
      try {
        const query: Record<string, unknown> = { limit: params.limit };
        if (params.status) query.status = params.status;
        if (params.source_kind) query.source_kind = params.source_kind;
        if (params.q) query.q = params.q;

        const items = (await get("/captures", query)) as CaptureListItem[];
        if (!items.length) return textResult("Capture Inbox is empty.", { items: [] });
        const lines = [`Capture Inbox (${items.length}):`];
        for (const item of items) {
          lines.push(
            `  - ${item.capture_id} [${item.status}] ${item.title || "(untitled)"} ` +
              `(${item.source_kind}, trust=${item.trust_class}, verified=${item.verified})`,
          );
        }
        return textResult(lines.join("\n"), { items: [...items] });
      } catch (err) {
        return textResult(`Failed to list captures: ${(err as Error).message}`, undefined, true);
      }
    },
  };
  pi.registerTool(tool);
}
