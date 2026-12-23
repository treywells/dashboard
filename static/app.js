const csrf = document.querySelector('meta[name=csrf]').content;
const post = (url, body) => fetch(url, {method: "POST", headers: {"Content-Type": "application/json", "X-CSRF": csrf}, body: JSON.stringify(body)})
  .then(r => { if (!r.ok) throw new Error("Couldn't save. Reload and try again."); });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");

document.addEventListener("submit", e => {
  const msg = e.submitter?.dataset.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
});

// dashboard cards
const grid = document.getElementById("cards");
if (grid) {
  const save = () => {
    const cards = [...grid.children];
    post("/layout", {order: cards.map(c => c.dataset.id), hidden: cards.filter(c => c.classList.contains("off")).map(c => c.dataset.id)}).catch(e => alert(e.message));
  };
  const sortable = window.Sortable && Sortable.create(grid, {handle: ".grip", animation: 150, onEnd: save});
  document.getElementById("arrange").addEventListener("click", e => {
    const on = document.body.classList.toggle("arranging");
    e.target.textContent = on ? "Done" : "Arrange";
    e.target.setAttribute("aria-pressed", on);
  });
  grid.addEventListener("click", e => {
    const b = e.target.closest("[data-act]"), card = b?.closest(".card");
    if (!b) return;
    if (b.dataset.act === "up" && card.previousElementSibling) card.previousElementSibling.before(card);
    else if (b.dataset.act === "down" && card.nextElementSibling) card.nextElementSibling.after(card);
    else if (b.dataset.act === "hide") b.textContent = card.classList.toggle("off") ? "Show" : "Hide";
    b.focus();
    save();
  });
}

// games
document.querySelectorAll("[data-paste]").forEach(b => b.addEventListener("click", async () => {
  const box = b.form.elements.raw;
  try {
    box.value = await navigator.clipboard.readText();
    if (box.value.trim()) return b.form.requestSubmit();
  } catch { /* denied or unsupported: paste by hand */ }
  b.form.querySelector("details").open = true;
  box.focus();
}));
document.getElementById("open-all")?.addEventListener("click", () => {
  document.querySelectorAll("[data-unplayed]").forEach(a => window.open(a.href, "_blank", "noopener"));
});

// push: permission must be asked from a tap
document.getElementById("enable-push")?.addEventListener("click", async e => {
  const out = document.getElementById("push-status");
  try {
    if (!("PushManager" in window)) throw new Error("This browser can't receive push here. On iPhone, open the app from the Home Screen.");
    if (await Notification.requestPermission() !== "granted") throw new Error("Notifications weren't allowed.");
    const reg = await navigator.serviceWorker.ready;
    const key = Uint8Array.from(atob(e.target.dataset.key.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
    const sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: key});
    await post("/push/subscribe", sub);
    out.textContent = "Notifications are on for this device.";
  } catch (err) { out.textContent = err.message; }
});
