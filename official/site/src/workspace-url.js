export function instanceOrigin(value) {
  if (typeof value !== "string" || value.length > 2048 || /[\s\\\x00-\x1f\x7f]/.test(value) ||
      !/^https?:\/\/[^/?#]+\/?$/.test(value)) {
    throw new Error("Enter only a credential-free OC origin, without a path, query, or fragment.");
  }
  const candidate = new URL(value);
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(candidate.hostname);
  if (candidate.username || candidate.password || candidate.search || candidate.hash) {
    throw new Error("Enter the OC address without credentials, query parameters, or a fragment.");
  }
  if (candidate.protocol !== "https:" && !(candidate.protocol === "http:" && loopback)) {
    throw new Error("Use HTTPS for a remote OC. HTTP is allowed only for this computer.");
  }
  if (candidate.pathname !== "/" && candidate.pathname !== "") {
    throw new Error("Enter only the OC origin, for example https://octopus.example.com.");
  }
  return candidate.origin;
}

export function instanceAppUrl(value) {
  return new URL("/cockpit", instanceOrigin(value)).toString();
}

export function agentEnrollmentInstruction(value) {
  const origin = instanceOrigin(value);
  return `Read the bounded installation contract at ${origin}/api/setup and verify the selected OC origin ${origin}. Identify your own platform, current Agent and existing installation, then execute the verified installer on this machine. Do not ask OC desktop to discover or install Agents; an Agent-only machine needs no OC desktop. Explain MCP access separately from optional Provider Host execution. Use --mcp-only unless I explicitly consent to --managed --confirmed. Use the selected OC's browser device approval and return its one-time code only to this conversation; never put passwords, login credentials or workload tokens in URLs. If software or the Provider is unavailable, report that state rather than inventing installation commands or readiness. Report new-session activation and unsupported native IDE/CLI automatic capture. Do not create another OC Brain.`;
}

export function wireInstanceForm(root) {
  const form = root.querySelector("[data-instance-form]");
  const input = root.querySelector("#instance-url");
  const error = root.querySelector("[data-instance-error]");
  if (!form) return;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    error.hidden = true;
    input.removeAttribute("aria-invalid");
    try {
      window.location.assign(instanceAppUrl(input.value.trim()));
    } catch (caught) {
      error.textContent = caught instanceof Error ? caught.message : "Enter a valid OC address.";
      error.hidden = false;
      input.setAttribute("aria-invalid", "true");
      input.focus();
    }
  });
}

export function wireAgentInstruction(root) {
  const button = root.querySelector("[data-agent-instruction-copy]");
  const input = root.querySelector("#instance-url");
  const output = root.querySelector("[data-agent-instruction]");
  const status = root.querySelector("[data-agent-instruction-status]");
  if (!button || !input || !output || !status) return;
  button.addEventListener("click", async () => {
    try {
      const instruction = agentEnrollmentInstruction(input.value.trim());
      input.removeAttribute("aria-invalid");
      output.textContent = instruction;
      output.hidden = false;
      try {
        await navigator.clipboard.writeText(instruction);
        status.textContent = "Instruction copied. Give it to your existing Agent on the machine you want to enroll.";
      } catch {
        status.textContent = "Select and copy the instruction below; clipboard access is unavailable.";
      }
    } catch (error) {
      output.hidden = true;
      output.textContent = "";
      status.textContent = error instanceof Error ? error.message : "Enter a valid OC origin.";
      input.setAttribute("aria-invalid", "true");
      input.focus();
    }
  });
}
