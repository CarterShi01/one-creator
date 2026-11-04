const form = document.querySelector("[data-instance-form]");
const input = document.querySelector("#instance-url");
const error = document.querySelector("[data-instance-error]");

function instanceAppUrl(value) {
  const candidate = new URL(value);
  const loopback = ["localhost", "127.0.0.1", "::1"].includes(candidate.hostname);
  if (candidate.username || candidate.password || candidate.search || candidate.hash) {
    throw new Error("Enter the instance address without credentials, query parameters, or a fragment.");
  }
  if (candidate.protocol !== "https:" && !(candidate.protocol === "http:" && loopback)) {
    throw new Error("Use HTTPS for a remote instance. HTTP is allowed only for this computer.");
  }
  if (candidate.pathname !== "/" && candidate.pathname !== "") {
    throw new Error("Enter only the instance origin, for example https://octopus.example.com.");
  }
  return new URL("/cockpit", candidate.origin).toString();
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  error.hidden = true;
  try {
    window.location.assign(instanceAppUrl(input.value.trim()));
  } catch (caught) {
    error.textContent = caught instanceof Error ? caught.message : "Enter a valid instance address.";
    error.hidden = false;
    input.focus();
  }
});
