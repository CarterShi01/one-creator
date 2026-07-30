import { config } from "../config.js";
import type {
  BotToolCall,
  ToolDescriptor,
} from "../../../contract/bot-tool.js";

export interface ProviderUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  source: "provider" | "estimated";
}

export type ProviderMessage =
  | { role: "system" | "user"; content: string }
  | { role: "assistant"; content?: string; tool_calls?: BotToolCall[] }
  | { role: "tool"; tool_call_id: string; content: string };

export type ProviderResult =
  | { type: "message"; content: string; usage: ProviderUsage }
  | { type: "tool_calls"; calls: BotToolCall[]; usage: ProviderUsage };

export interface ProviderRequest {
  messages: ProviderMessage[];
  tools?: readonly ToolDescriptor[];
  maxTokens: number;
  temperature?: number;
}

function estimate(value: string): number {
  const han = value.match(/[\u3400-\u9fff]/g)?.length ?? 0;
  return Math.max(1, Math.ceil(han * 1.25 + (value.length - han) / 4));
}

function providerName(toolId: string): string {
  const value = `oc_${toolId.replaceAll(/[^A-Za-z0-9_-]/g, "_")}`;
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(value))
    throw new Error(`Tool id 无法映射为 provider name:${toolId}`);
  return value;
}

function providerMessages(
  messages: ProviderMessage[],
  names: ReadonlyMap<string, string>,
): unknown[] {
  return messages.map((message) => {
    if (message.role === "tool") return message;
    if (message.role !== "assistant" || !message.tool_calls?.length)
      return message;
    return {
      role: "assistant",
      content: message.content ?? null,
      tool_calls: message.tool_calls.map((call) => ({
        id: call.call_id,
        type: "function",
        function: {
          name: names.get(call.id) ?? providerName(call.id),
          arguments: JSON.stringify(call.arguments),
        },
      })),
    };
  });
}

function parseArguments(raw: unknown, toolId: string): Record<string, unknown> {
  if (typeof raw !== "string")
    throw new Error(`Provider tool arguments 不是字符串:${toolId}`);
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new Error(`Provider tool arguments 不是合法 JSON:${toolId}`);
  }
  if (parsed == null || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`Provider tool arguments 必须是对象:${toolId}`);
  }
  return parsed as Record<string, unknown>;
}

export async function completeChat(
  request: ProviderRequest,
): Promise<ProviderResult> {
  if (!config.llm.apiKey) throw new Error("未配置 OC_LLM_API_KEY,bot 不可用");
  const tools = request.tools ?? [];
  const names = new Map<string, string>();
  const idsByName = new Map<string, string>();
  for (const tool of tools) {
    const name = providerName(tool.id);
    if (idsByName.has(name))
      throw new Error(`Provider tool name 冲突:${tool.id}`);
    names.set(tool.id, name);
    idsByName.set(name, tool.id);
  }

  const messages = providerMessages(request.messages, names);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.llm.timeoutMs);
  try {
    const response = await fetch(`${config.llm.baseUrl}/chat/completions`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${config.llm.apiKey}`,
      },
      body: JSON.stringify({
        model: config.llm.model,
        messages,
        temperature: request.temperature ?? 0.2,
        max_tokens: request.maxTokens,
        stream: false,
        ...(tools.length
          ? {
              tools: tools.map((tool) => ({
                type: "function",
                function: {
                  name: names.get(tool.id),
                  description: tool.description,
                  parameters: tool.inputSchema,
                },
              })),
              tool_choice: "auto",
            }
          : {}),
      }),
      signal: controller.signal,
    });
    if (!response.ok)
      throw new Error(
        `LLM ${response.status}: ${(await response.text()).slice(0, 200)}`,
      );
    const data = (await response.json()) as {
      choices?: Array<{
        message?: {
          content?: string | null;
          tool_calls?: Array<{
            id?: unknown;
            type?: unknown;
            function?: { name?: unknown; arguments?: unknown };
          }>;
        };
      }>;
      usage?: {
        prompt_tokens?: number;
        completion_tokens?: number;
        total_tokens?: number;
      };
    };
    const message = data.choices?.[0]?.message;
    if (!message) throw new Error("LLM 返回缺少 message");
    const serializedInput = JSON.stringify({
      messages,
      tools: tools.map((tool) => tool.id),
    });
    const serializedOutput = JSON.stringify(message);
    const hasProvider =
      Number.isFinite(data.usage?.prompt_tokens) &&
      Number.isFinite(data.usage?.completion_tokens);
    const promptTokens = hasProvider
      ? Number(data.usage?.prompt_tokens)
      : estimate(serializedInput);
    const completionTokens = hasProvider
      ? Number(data.usage?.completion_tokens)
      : estimate(serializedOutput);
    const usage: ProviderUsage = {
      prompt_tokens: promptTokens,
      completion_tokens: completionTokens,
      total_tokens: Number.isFinite(data.usage?.total_tokens)
        ? Number(data.usage?.total_tokens)
        : promptTokens + completionTokens,
      source: hasProvider ? "provider" : "estimated",
    };

    if (message.tool_calls?.length) {
      const calls = message.tool_calls.map((call): BotToolCall => {
        if (
          call.type !== "function" ||
          typeof call.id !== "string" ||
          typeof call.function?.name !== "string"
        ) {
          throw new Error("Provider tool_call 形状非法");
        }
        const id = idsByName.get(call.function.name);
        if (!id)
          throw new Error(`Provider 返回未提供的工具:${call.function.name}`);
        return {
          call_id: call.id,
          id,
          arguments: parseArguments(call.function.arguments, id),
        };
      });
      return { type: "tool_calls", calls, usage };
    }

    const content = message.content?.trim() ?? "";
    if (!content) throw new Error("LLM 返回空答案且没有 tool call");
    return { type: "message", content, usage };
  } finally {
    clearTimeout(timer);
  }
}
