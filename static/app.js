for (const button of document.querySelectorAll("[data-open-dialog]")) {
  const dialog = document.getElementById(button.dataset.openDialog);
  button.addEventListener("click", () => dialog.showModal());
  dialog.querySelector("[data-close-dialog]").addEventListener("click", () => dialog.close());
}

for (const form of document.querySelectorAll("[data-upload]")) {
  const fixture = form.elements.namedItem("fixture");
  const file = form.elements.namedItem("pdf");
  if (fixture && file) {
    fixture.addEventListener("change", () => {
      if (fixture.value) file.value = "";
    });
    file.addEventListener("change", () => {
      if (file.files.length) fixture.value = "";
    });
  }
}

const statusPanel = document.querySelector("[data-status-url]");
if (statusPanel) {
  const content = statusPanel.querySelector("[data-status-content]");
  const label = statusPanel.querySelector("[data-status-label]");
  const message = statusPanel.querySelector("[data-status-message]");
  const updated = statusPanel.querySelector("[data-updated]");
  const error = statusPanel.querySelector("[data-live-error]");
  const formatter = new Intl.DateTimeFormat("en-CA", {
    month: "short",
    day: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "UTC",
    timeZoneName: "short",
  });

  async function refreshStatus() {
    try {
      const response = await fetch(statusPanel.dataset.statusUrl, {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if ([401, 403, 404].includes(response.status) || response.redirected) {
        content.hidden = true;
        error.textContent = "Status is unavailable. Sign in again to check this referral.";
        error.hidden = false;
        return;
      }
      if (!response.ok) throw new Error("Status unavailable");
      const referral = await response.json();
      if (updated.dateTime !== referral.updated_at || label.textContent !== referral.status_label) {
        label.className = "pill";
        if (["received", "waiting", "ready"].includes(referral.status)) label.classList.add(referral.status);
        label.textContent = referral.status_label;
        message.textContent = referral.message;
        updated.dateTime = referral.updated_at;
        updated.textContent = formatter.format(new Date(referral.updated_at));
      }
      content.hidden = false;
      error.hidden = true;
    } catch {
      error.textContent = "Could not refresh. The page will try again.";
      error.hidden = false;
    }
    window.setTimeout(refreshStatus, 5000);
  }
  window.setTimeout(refreshStatus, 5000);
}
