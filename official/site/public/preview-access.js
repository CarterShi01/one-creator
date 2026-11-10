(() => {
  const preferred = (navigator.languages || [navigator.language || "en"])
    .find((language) => /^zh(?:-|$)/i.test(language));
  document.documentElement.lang = preferred ? "zh" : "en";

  const form = document.querySelector("[data-preview-form]");
  const input = document.querySelector("#preview-code");
  const button = form?.querySelector("button");
  const message = document.querySelector("[data-preview-message]");
  if (!form || !(input instanceof HTMLInputElement) || !(button instanceof HTMLButtonElement) || !message) return;

  const text = (en, zh) => document.documentElement.lang === "zh" ? zh : en;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.textContent = "";
    button.disabled = true;
    try {
      const response = await fetch("/api/preview/access", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ code: input.value }),
      });
      if (response.ok) {
        window.location.replace(window.location.pathname === "/preview-access.html" ? "/" : window.location.href);
        return;
      }
      if (response.status === 429) {
        message.textContent = text(
          "Too many attempts. Wait fifteen minutes, then try again.",
          "尝试次数过多，请等待十五分钟后再试。",
        );
      } else if (response.status === 401) {
        message.textContent = text("That preview code is not valid.", "内测码不正确，请重新输入。");
      } else {
        message.textContent = text("Access is temporarily unavailable.", "暂时无法验证，请稍后重试。");
      }
      input.select();
    } catch {
      message.textContent = text("Check your connection and try again.", "请检查网络连接后重试。");
    } finally {
      button.disabled = false;
    }
  });
})();
