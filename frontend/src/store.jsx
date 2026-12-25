// One shared copy of the server's state. act() changes something; polling picks up the other person's changes.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

const Store = createContext();
export const useStore = () => useContext(Store);
const matches = (s) => [...s.items, ...s.meals].filter((x) => x.match).length;

export function StoreProvider({ children }) {
  const [state, setState] = useState(null); // null = loading, false = signed out
  const [toast, setToast] = useState(null);
  const [offline, setOffline] = useState(false);
  const [party, setParty] = useState(0);
  const live = useRef({ csrf: "", seq: 0, text: "", state: null });

  const say = useCallback((text, bad = false) => setToast({ text, bad, id: Math.random() }), []);

  const apply = useCallback((next) => {
    const { message, ...rest } = next;
    const text = JSON.stringify(rest);
    if (text === live.current.text) return;
    live.current.text = text;
    live.current.state = rest;
    setState(rest);
  }, []);

  const signedOut = useCallback((csrf) => {
    live.current = { ...live.current, csrf, text: "", state: null };
    setState(false);
  }, []);

  const refresh = useCallback(async () => {
    const seq = live.current.seq;
    try {
      const r = await fetch("/api/state");
      const data = await r.json();
      setOffline(false);
      if (seq !== live.current.seq) return; // a change was made meanwhile; its answer is newer
      if (r.status === 401) return signedOut(data.csrf);
      if (!r.ok) throw new Error();
      live.current.csrf = data.csrf;
      apply(data);
    } catch {
      setOffline(true);
    }
  }, [apply, signedOut]);

  /** POST a change. Returns the response, or null after telling the person what went wrong. */
  const act = useCallback(async (path, body = {}) => {
    const seq = ++live.current.seq;
    try {
      const r = await fetch("/api" + path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF": live.current.csrf },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      setOffline(false);
      if (r.status === 401) return signedOut(data.csrf), null;
      if (!r.ok) return say(data.error, true), null;
      if (data.message) say(data.message);
      else setToast(null); // a success clears an old error
      if (data.me) {
        live.current.csrf = data.csrf;
        const before = live.current.state;
        if (seq === live.current.seq) {
          apply(data);
          live.current.seq++; // a poll that began during this change may hold older data
          if (before && matches(data) > matches(before)) setParty((n) => n + 1);
        } else refresh(); // several changes at once: ask for the final result
      }
      return data;
    } catch {
      setOffline(true);
      say("Couldn't reach the server. That may not have been saved.", true);
      return null;
    }
  }, [apply, refresh, say, signedOut]);

  const signOut = useCallback(async () => {
    if (await act("/logout")) {
      live.current.seq++;
      refresh();
    }
  }, [act, refresh]);

  useEffect(() => {
    refresh();
    const tick = () => document.visibilityState === "visible" && refresh();
    const timer = setInterval(tick, 10000);
    document.addEventListener("visibilitychange", tick);
    return () => (clearInterval(timer), document.removeEventListener("visibilitychange", tick));
  }, [refresh]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), toast.bad ? 6000 : 3000);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (state) showTheme(state.theme);
  }, [state && state.theme]);

  const celebrate = useCallback(() => setParty((n) => n + 1), []);
  return (
    <Store.Provider value={{ state, act, say, toast, offline, party, celebrate, signOut, refresh }}>{children}</Store.Provider>
  );
}

export function showTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("theme", theme);
  document.querySelector("meta[name=theme-color]").content = theme === "dark" ? "#04070f" : "#eef3fb";
}

export const nameOf = (state, id) => (String(id) === String(state.me.id) ? state.me.name : state.partner?.name);
export const people = (state) => [state.me, state.partner].filter(Boolean);
export const niceTime = (at) => new Date(`2026-01-01T${at}`).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
export const niceDate = (iso, opts = { month: "short", day: "numeric" }) =>
  new Date(iso + "T12:00:00").toLocaleDateString("en-US", opts);
