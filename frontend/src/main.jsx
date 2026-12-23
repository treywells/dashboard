import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { CalendarDays, Gamepad2, Gift, House, KeyRound, ListChecks, Menu, Moon, Settings as Gear, Sun, UtensilsCrossed, WifiOff } from "lucide-react";
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import Calendar from "./Calendar.jsx";
import Dinner from "./Dinner.jsx";
import Games, { AfterPlay } from "./Games.jsx";
import Gifts from "./Gifts.jsx";
import Home from "./Home.jsx";
import HouseInfo from "./House.jsx";
import Lists from "./Lists.jsx";
import Settings from "./Settings.jsx";
import { showTheme, StoreProvider, useStore } from "./store.jsx";
import { Button, Card, Form, Party, Sheet, spring } from "./ui.jsx";
import "./style.css";

// To add a section: write the page, add a line here. main: false puts it behind "More" on phones.
const PAGES = [
  { to: "/", label: "Home", icon: House, page: Home, main: true },
  { to: "/calendar", label: "Calendar", icon: CalendarDays, page: Calendar, main: true },
  { to: "/games", label: "Games", icon: Gamepad2, page: Games, main: true },
  { to: "/lists", label: "Lists", icon: ListChecks, page: Lists, main: true },
  { to: "/dinner", label: "Dinner", icon: UtensilsCrossed, page: Dinner },
  { to: "/gifts", label: "Gifts", icon: Gift, page: Gifts },
  { to: "/house", label: "House info", icon: KeyRound, page: HouseInfo },
  { to: "/settings", label: "Settings", icon: Gear, page: Settings },
];

function Login() {
  const { act } = useStore();
  return (
    <main className="login">
      <motion.div initial={{ opacity: 0, y: 30, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={spring}>
        <Card>
          <motion.img src="/icon-192.png" alt="" width="72" height="72" animate={{ scale: [1, 1.08, 1] }} transition={{ repeat: Infinity, duration: 2.4 }} />
          <h1>Us</h1>
          <Form submit="Sign in" onSubmit={(v) => act("/login", v)} fields={[
            { name: "username", label: "Name", autoComplete: "username", autoCapitalize: "none", required: true },
            { name: "password", label: "Password", type: "password", autoComplete: "current-password", required: true },
          ]} />
        </Card>
      </motion.div>
    </main>
  );
}

function ThemeToggle() {
  const { state, act } = useStore();
  const dark = state.theme === "dark";
  const flip = () => {
    const next = dark ? "light" : "dark";
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (document.startViewTransition && !still) document.startViewTransition(() => showTheme(next));
    else showTheme(next);
    act("/theme", { theme: next }).then((ok) => ok || showTheme(state.theme));
  };
  return (
    <Button kind="ghost" label={`Switch to ${dark ? "light" : "dark"} theme`} onClick={flip} icon={dark ? Sun : Moon} />
  );
}

function Nav() {
  const [more, setMore] = useState(false);
  const { pathname } = useLocation();
  const inMore = PAGES.some((p) => !p.main && p.to === pathname);
  const link = (p) => (
    <NavLink key={p.to} to={p.to} end={p.to === "/"} className={p.main ? "" : "extra"} onClick={() => setMore(false)}>
      {({ isActive }) => (
        <>
          {isActive && <motion.span layoutId="nav" className="nav-pill" transition={spring} />}
          <p.icon size={21} aria-hidden /><span>{p.label}</span>
        </>
      )}
    </NavLink>
  );
  return (
    <nav aria-label="Sections">
      {PAGES.map(link)}
      <button type="button" className="more" onClick={() => setMore(true)}>
        {inMore && <motion.span layoutId="nav" className="nav-pill" transition={spring} />}
        <Menu size={21} aria-hidden /><span>More</span>
      </button>
      {more && (
        <Sheet title="More" onClose={() => setMore(false)}>
          <div className="more-grid">
            {PAGES.filter((p) => !p.main).map((p, i) => (
              <motion.div key={p.to} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: i * 0.05 }}>
                <NavLink to={p.to} onClick={() => setMore(false)}><p.icon size={26} aria-hidden />{p.label}</NavLink>
              </motion.div>
            ))}
          </div>
        </Sheet>
      )}
    </nav>
  );
}

function App() {
  const { state, toast, offline, party } = useStore();
  const location = useLocation();
  return (
    <>
      <div className="sky" aria-hidden><i /><i /><i /></div>
      {state === null && <p className="login muted" role="status">{offline ? "Can't reach the server. Still trying…" : "Loading…"}</p>}
      {state === false && <Login />}
      {state && (
        <div className="shell">
          <Nav />
          <main>
            <div className="corner"><ThemeToggle /></div>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={location.pathname} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.18 }}>
                <Routes location={location}>
                  {PAGES.map((p) => <Route key={p.to} path={p.to} element={<p.page />} />)}
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Routes>
              </motion.div>
            </AnimatePresence>
          </main>
          <AfterPlay />
        </div>
      )}
      <Party go={party} />
      <div className="toasts" role="status">
        <AnimatePresence>
          {offline && state && <motion.div key="off" className="toast bad" initial={{ y: -40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -40, opacity: 0 }}><WifiOff size={16} aria-hidden /> Offline. Showing the last update.</motion.div>}
          {toast && <motion.div key={toast.id} className={`toast ${toast.bad ? "bad" : ""}`} initial={{ y: -40, opacity: 0, scale: 0.9 }} animate={{ y: 0, opacity: 1, scale: 1 }} exit={{ y: -30, opacity: 0 }} transition={spring}>{toast.text}</motion.div>}
        </AnimatePresence>
      </div>
    </>
  );
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

createRoot(document.getElementById("root")).render(
  <MotionConfig reducedMotion="user">
    <BrowserRouter><StoreProvider><App /></StoreProvider></BrowserRouter>
  </MotionConfig>,
);
