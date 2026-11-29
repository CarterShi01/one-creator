import { parseTeamMethodRead, type TeamMethodRead } from "@oc/contract/team-tree";

interface TeamMethodClient {
  get<T>(path: string, signal?: AbortSignal): Promise<T>;
}

interface MethodReadOptions {
  readonly signal?: AbortSignal;
  readonly byteBudget?: number;
}

export async function readTeamMethod(client: TeamMethodClient, ref: string, {
  signal, byteBudget = 262144,
}: MethodReadOptions = {}): Promise<TeamMethodRead> {
  if (!Number.isSafeInteger(byteBudget) || byteBudget < 0 || byteBudget > 1048576) {
    throw new RangeError("Team method byte_budget must be an integer between 0 and 1048576");
  }
  const value = parseTeamMethodRead(await client.get<unknown>(
    `/v1/team/method?${new URLSearchParams({ ref, byte_budget: String(byteBudget) })}`, signal));
  if (value.bytes > byteBudget) throw new Error("Team method response exceeds the requested byte budget");
  if (value.ref !== ref) throw new Error("方法返回了不同版本，请重新查找。");
  return value;
}
