import { type Page, type Response } from "@playwright/test";

type ResponseMatcher = (response: Response) => boolean;

/**
 * Repeat a write only when the product explicitly says its identity fence
 * rejected it before submission.  Any network response, including an error,
 * is returned to the caller and is never replayed.
 */
export async function clickMutationWithIdentityRetry(
  page: Page,
  matcher: ResponseMatcher,
  click: () => Promise<void>,
  timeout = 60_000,
): Promise<Response> {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    const response = page.waitForResponse(matcher, { timeout });
    const identityFence = page.getByRole("button", { name: "知道了", exact: true });
    await click();
    const outcome = await Promise.race([
      response.then((value) => ({ kind: "response" as const, value })),
      identityFence.waitFor({ state: "visible", timeout: 5_000 })
        .then(() => ({ kind: "identity-fence" as const }))
        .catch(() => ({ kind: "continue-waiting" as const })),
    ]);
    if (outcome.kind === "response") return outcome.value;
    if (outcome.kind === "continue-waiting") return response;
    await identityFence.click();
  }
  throw new Error("账号确认连续阻止操作；所有尝试均在提交前被拒绝");
}
