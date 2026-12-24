import { Bell, LogOut, Smartphone } from "lucide-react";
import { useState } from "react";
import { useStore } from "./store.jsx";
import { Button, Card, Danger } from "./ui.jsx";

const bytes = (b64) => Uint8Array.from(atob(b64.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

export default function Settings() {
  const { state, act, say, signOut } = useStore();
  const [token, setToken] = useState(null);
  const enable = async () => {
    try {
      if (!("PushManager" in window)) throw new Error("Not available here. On iPhone, open the app from the Home Screen.");
      if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications weren't allowed.");
      const reg = await navigator.serviceWorker.ready;
      const options = { userVisibleOnly: true, applicationServerKey: bytes(state.push.key) };
      const sub = await reg.pushManager.subscribe(options).catch(async (e) => {
        if (e.name !== "InvalidStateError") throw e;
        // this device is still subscribed with an older server key (new data folder or volume): replace it
        await (await reg.pushManager.getSubscription())?.unsubscribe();
        return reg.pushManager.subscribe(options);
      });
      await act("/push/subscribe", sub.toJSON());
    } catch (e) {
      say(e.message, true);
    }
  };
  const showToken = () => fetch("/api/token").then((r) => r.json()).then(setToken).catch(() => say("Couldn't reach the server.", true));
  return (
    <>
      <h1>Settings</h1>
      <div className="grid">
        <Card title="Notifications" icon={Bell}>
          <p className="muted">{state.push.devices ? `On for ${state.push.devices} of your devices.` : "Off."} Reminders, pings, and when your partner finishes a game. On iPhone this works only from the Home Screen app.</p>
          <div className="wrap"><Button kind="primary" onClick={enable}>Enable on this device</Button><Button onClick={() => act("/push/test")}>Send test</Button></div>
        </Card>
        <Card title="iPhone Shortcut" icon={Smartphone}>
          <p className="muted">Sends a game result straight from the share sheet. Set-up steps are in the README. Keep the token private.</p>
          {token ? (
            <>
              <p><small className="muted">Address</small><code>{token.url}</code></p>
              <p><small className="muted">Token</small><code>{token.token}</code></p>
              <Danger onConfirm={async () => (await act("/token")) && showToken()}>Replace token</Danger>
            </>
          ) : <Button onClick={showToken}>Show address and token</Button>}
        </Card>
        <Card title="Account" icon={LogOut}><p className="muted">Signed in as {state.me.name}.</p><Button onClick={signOut}>Sign out</Button></Card>
      </div>
    </>
  );
}
