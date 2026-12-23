self.addEventListener("push", e => {
  let d = {};
  try { d = e.data.json(); } catch { /* every push must still show something */ }
  e.waitUntil(self.registration.showNotification(d.title || "Us", {body: d.body || "", icon: "/static/icon-192.png", data: d.url || "/"}));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil(clients.openWindow(e.notification.data));
});
