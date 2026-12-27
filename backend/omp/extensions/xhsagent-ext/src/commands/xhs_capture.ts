/** /xhs-capture command — quickly capture a thought into the Personal Growth Capture Inbox. */
import type { ExtensionAPI, ExtensionCommandContext } from "@oh-my-pi/pi-coding-agent";
import { post } from "../api_client.js";

interface CaptureItemResponse {
  capture_id: string;
  title: string;
  trust_class: string;
  verified: boolean;
}

export default function register(pi: ExtensionAPI) {
  pi.registerCommand("xhs-capture", {
    description: "Quickly capture a thought/quote/URL into the Personal Growth Capture Inbox",
    async handler(args: string, ctx: ExtensionCommandContext) {
      let content = (args || "").trim();
      if (!content) {
        try {
          const entered = await ctx.ui.input("Capture to Inbox", "Thought, quote, or URL");
          content = (entered || "").trim();
        } catch {
          content = "";
        }
      }
      if (!content) {
        ctx.ui.notify("Usage: /xhs-capture <note, quote, or URL>", "warning");
        return;
      }
      try {
        const isUrl = /^https?:\/\/\S+$/i.test(content);
        const item = (await post("/captures", {
          content,
          source_kind: isUrl ? "url" : "note",
          source_ref: isUrl ? content : "",
        })) as CaptureItemResponse;
        ctx.ui.notify(
          `Captured ${item.capture_id} (trust=${item.trust_class}, verified=${item.verified})`,
          "info",
        );
      } catch (err) {
        ctx.ui.notify(`Capture failed: ${(err as Error).message}`, "error");
      }
    },
  });
}
