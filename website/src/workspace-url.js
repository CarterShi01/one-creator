export function instanceAppUrl(value) {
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
  return new URL("/cockpit", candidate.origin).toString();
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
