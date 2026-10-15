/** Only deployment-owned, credential-free URLs enter copyable shell commands. */
function publicUrl(raw: string): string | null {
  try {
    if (/\s|[\x00-\x1f\x7f]/.test(raw)) return null;
    const url = new URL(raw);
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) return null;
    return url.href.replace(/\/+$/, "");
  } catch { return null; }
}

function shellQuote(value: string): string { return `'${value.replaceAll("'", "'\\''")}'`; }
function powershellQuote(value: string): string { return `'${value.replaceAll("'", "''")}'`; }

const managedAgentLaunchers = [
  { agent: "pi", label: "Pi", command: "oc agent pi", resume_command: "oc agent pi --resume" },
  { agent: "codex", label: "Codex", command: "oc agent codex", resume_command: "oc agent codex --resume" },
  { agent: "claude", label: "Claude", command: "oc agent claude", resume_command: "oc agent claude --resume" },
] as const;

export function onboardingSetup(ocPublicUrl: string, providerPublicUrl: string) {
  const oc = publicUrl(ocPublicUrl);
  const provider = publicUrl(providerPublicUrl);
  return {
    bootstrap_command: oc ? `curl -fsSL ${shellQuote(`${oc}/oc`)} | bash` : null,
    windows_claude_command: oc ? `irm ${powershellQuote(`${oc}/oc.ps1`)} | iex` : null,
    // The launcher need not be on PATH in a newly installed shell.
    connect_command: provider ? `"$HOME/.local/bin/oc" connect --server ${shellQuote(provider)}` : null,
    provider_url: provider,
    managed_agent_launchers: managedAgentLaunchers.map((item) => ({ ...item })),
  };
}
