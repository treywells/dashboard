import { AnimatePresence, motion } from "motion/react";
import { BellRing, ClipboardPaste, ExternalLink, Flame, Keyboard, Layers, MoreHorizontal, Plus, Trophy } from "lucide-react";
import { useEffect, useState } from "react";
import { niceDate, niceTime, people, useStore } from "./store.jsx";
import { Button, Card, Count, Danger, Form, Sheet, spring } from "./ui.jsx";

// Remembers the game you left to play, even if iOS closes the app meanwhile.
const setPlaying = (id) => {
  if (id) localStorage.setItem("playing", id);
  else localStorage.removeItem("playing");
  window.dispatchEvent(new Event("playing"));
};

export function PlayLink({ game, children, className }) {
  const { state } = useStore();
  return (
    <a href={game.url} target="_blank" rel="noopener" className={className}
      onClick={() => !game.today[state.me.id] && setPlaying(game.id)}>{children}</a>
  );
}

/** Reads the clipboard and files the result. Falls back to a form when iOS says no. */
function usePaste(onManual) {
  const { act, celebrate } = useStore();
  return async (game) => {
    let text = "";
    try {
      text = await navigator.clipboard.readText();
    } catch { /* denied or not available: use the form */ }
    if (!text.trim()) return onManual(game);
    if (await act("/results", { text })) return celebrate(), true;
    onManual(game, text);
  };
}

function ResultForm({ game, text, onDone }) {
  const { state, act, celebrate } = useStore();
  const send = async (v) => {
    const ok = await act("/results", { ...v, game_id: Number(v.game_id) || null });
    if (ok) celebrate(), onDone();
    return ok;
  };
  return (
    <Form onSubmit={send} values={{ game_id: game?.id, text }} fields={[
      { name: "game_id", label: "Game", type: "select", options: [["", "Work it out from the text"], ...state.games.map((g) => [g.id, g.name])] },
      { name: "text", label: "Shared result", type: "textarea", placeholder: "Paste it here" },
      { name: "score", label: "Or type the score (optional)", inputMode: "decimal" },
    ]}>
      <p className="muted">Leave both empty to just mark the game played. For Wordle, 7 means X.</p>
    </Form>
  );
}

/** Waiting for you when you come back from a game. */
export function AfterPlay() {
  const { state } = useStore();
  const [id, setId] = useState(() => localStorage.getItem("playing"));
  const [manual, setManual] = useState(null);
  const paste = usePaste((game, text) => setManual({ game, text }));
  useEffect(() => {
    const sync = () => (setManual(null), setId(localStorage.getItem("playing")));
    window.addEventListener("playing", sync);
    return () => window.removeEventListener("playing", sync);
  }, []);
  const game = state.games.find((g) => String(g.id) === id);
  if (!game) return null;
  const done = game.today[state.me.id];
  const next = state.games.find((g) => !g.today[state.me.id] && g.id !== game.id);
  return (
    <Sheet title={done ? `${game.name}: ${done.label}` : `How did ${game.name} go?`} onClose={() => setPlaying(null)}>
      {done ? <Tiles rows={done.tiles} /> : manual ? <ResultForm {...manual} onDone={() => setManual(null)} /> : (
        <>
          <p className="muted">In {game.name}, tap Share and copy the result, then come back here.</p>
          <div className="wrap">
            <Button icon={ClipboardPaste} kind="primary" onClick={() => paste(game)}>Paste result</Button>
            <Button icon={Keyboard} onClick={() => setManual({ game })}>Type it</Button>
          </div>
        </>
      )}
      <hr />
      {next ? <PlayLink game={next} className="btn">Next: {next.name} <ExternalLink size={16} aria-hidden /></PlayLink>
        : <p>{done ? "That's all of today's games 🎉" : "This is your last one for today."}</p>}
    </Sheet>
  );
}

function Tiles({ rows }) {
  if (!rows.length) return null;
  return (
    <div className="tiles" aria-hidden>
      {rows.map((row, r) => (
        <div key={r}>{row.map((t, c) => (
          <motion.span key={c} className={/\d/.test(t) ? "num" : ""} initial={{ rotateX: 90, opacity: 0 }} animate={{ rotateX: 0, opacity: 1 }} transition={{ delay: r * 0.12 + c * 0.05 }}>{t}</motion.span>
        ))}</div>
      ))}
    </div>
  );
}

export function WeekBar({ state }) {
  if (!state.partner) return null;
  const mine = state.week.this[state.me.id] || 0;
  const theirs = state.week.this[state.partner.id] || 0;
  const share = mine + theirs ? (mine / (mine + theirs)) * 100 : 50;
  return (
    <div className="week">
      <div className="line"><span className="me"><b><Count value={mine} /></b> {state.me.name}</span><span className="muted">wins this week</span><span className="them">{state.partner.name} <b><Count value={theirs} /></b></span></div>
      <div className="bar" aria-hidden><motion.i initial={false} animate={{ width: `${share}%` }} transition={spring} /></div>
    </div>
  );
}

function lastWeek(state) {
  if (!state.partner) return "";
  const [a, b] = people(state).map((p) => state.week.last[p.id] || 0);
  if (!a && !b) return "No winner last week.";
  if (a === b) return `Last week was a tie at ${a}.`;
  return `${a > b ? state.me.name : state.partner.name} won last week, ${Math.max(a, b)} to ${Math.min(a, b)}.`;
}

/** This game's own choices. The usual reminder time is in Settings. */
function Notify({ game, onDone }) {
  const { state, act } = useStore();
  const { at, partner } = game.notify;
  const [mode, setMode] = useState(at === null ? "main" : at ? "own" : "off");
  const save = async (v) => (await act(`/games/${game.id}/notify`, { at: { main: null, own: v.at, off: "" }[mode], partner: !!v.partner })) && (onDone(), true);
  return (
    <Form onSubmit={save} values={{ mode, at: at || state.remindAt || "19:00", partner }} fields={[
      { name: "mode", label: "Remind me if I haven't played", type: "select", onChange: (e) => setMode(e.target.value), options: [
        ["main", `At my usual time (${state.remindAt ? niceTime(state.remindAt) : "off, set it in Settings"})`], ["own", "At its own time"], ["off", "Never"]] },
      ...(mode === "own" ? [{ name: "at", label: "Time", type: "time", required: true }] : []),
      { name: "partner", label: `Tell me when ${state.partner?.name ?? "my partner"} finishes`, type: "checkbox" },
    ]} />
  );
}

function GameCard({ game, index, onManual, paste }) {
  const { state, act } = useStore();
  const [more, setMore] = useState(false);
  const mine = game.today[state.me.id];
  const canNudge = state.partner && !game.today[state.partner.id];
  return (
    <motion.div layout initial={{ opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.9 }} transition={{ ...spring, delay: index * 0.05 }}>
      <Card title={game.name} className={mine ? "played" : ""} side={
        <>
          <Button icon={MoreHorizontal} kind="ghost" label={`${game.name} options`} onClick={() => setMore(true)} />
          <PlayLink game={game} className={`btn ${mine ? "" : "primary"}`}>{mine ? "Open" : "Play"} <ExternalLink size={15} aria-hidden /></PlayLink>
        </>
      }>
        <div className="versus">
          {people(state).map((p, i) => (
            <div key={p.id} className={i ? "them" : "me"}>
              <span className="muted">{p.name}</span>
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.b key={game.today[p.id]?.label ?? "–"} initial={{ y: 18, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -18, opacity: 0 }}>{game.today[p.id]?.label ?? "–"}</motion.b>
              </AnimatePresence>
              {game.today[p.id] && <Tiles rows={game.today[p.id].tiles} />}
              <span className="muted meta"><Flame size={14} aria-hidden /> {game.streak[p.id]} day streak</span>
              <span className="muted meta"><Trophy size={14} aria-hidden /> {game.record[p.id]} win{game.record[p.id] === 1 ? "" : "s"}</span>
            </div>
          ))}
        </div>
        <ol className="dots" aria-label="Last 14 days">
          {game.recent.map((d) => {
            const text = `${niceDate(d.day)}: ${people(state).map((p) => `${p.name} ${d.scores[p.id] ?? "–"}`).join(", ")}`;
            const who = d.winner === state.me.id ? "me" : d.winner ? "them" : Object.keys(d.scores).length ? "some" : "";
            return <li key={d.day} className={who} title={text}><span className="sr">{text}</span></li>;
          })}
        </ol>
        {(!mine || canNudge) && (
          <div className="wrap">
            {!mine && <><Button icon={ClipboardPaste} onClick={() => paste(game)}>Paste result</Button><Button icon={Keyboard} kind="ghost" onClick={() => onManual(game)}>Type it</Button></>}
            {canNudge && <Button icon={BellRing} kind="ghost" onClick={() => act(`/games/${game.id}/nudge`)}>Nudge {state.partner.name}</Button>}
          </div>
        )}
      </Card>
      {more && (
        <Sheet title={game.name} onClose={() => setMore(false)}>
          <div className="wrap">
            <Button icon={Keyboard} onClick={() => (setMore(false), onManual(game))}>{mine ? "Change today's score" : "Type a score"}</Button>
            {mine && <Button onClick={async () => (await act(`/games/${game.id}/clear`)) && setMore(false)}>Clear today</Button>}
            <Danger onConfirm={() => act(`/games/${game.id}/delete`)}>Remove game and its scores</Danger>
          </div>
          <hr />
          <Notify game={game} onDone={() => setMore(false)} />
        </Sheet>
      )}
    </motion.div>
  );
}

export default function Games() {
  const { state, act } = useStore();
  const [manual, setManual] = useState(null);
  const [adding, setAdding] = useState(false);
  const paste = usePaste((game, text) => setManual({ game, text }));
  const left = state.games.filter((g) => !g.today[state.me.id]);
  return (
    <>
      <h1>Games</h1>
      <Card className="feature">
        <WeekBar state={state} />
        <p className="muted">{lastWeek(state)}</p>
        <div className="wrap">
          <Button icon={ClipboardPaste} kind="primary big" onClick={() => paste()}>Paste any result</Button>
          {left.length > 1 && <Button icon={Layers} onClick={() => left.forEach((g) => window.open(g.url, "_blank", "noopener"))}>Open all {left.length} unplayed</Button>}
        </div>
      </Card>
      <p className="legend muted"><i className="me" /> you won <i className="them" /> {state.partner?.name ?? "they"} won <i className="some" /> played or tied</p>
      <div className="grid wide">
        <AnimatePresence mode="popLayout">
          {state.games.map((g, i) => <GameCard key={g.id} game={g} index={i} paste={paste} onManual={(game) => setManual({ game })} />)}
        </AnimatePresence>
      </div>
      <Button icon={Plus} onClick={() => setAdding(true)}>Add a game</Button>
      {manual && <Sheet title="Add a result" onClose={() => setManual(null)}><ResultForm {...manual} onDone={() => setManual(null)} /></Sheet>}
      {adding && (
        <Sheet title="Add a game" onClose={() => setAdding(false)}>
          <Form submit="Add" onSubmit={async (v) => (await act("/games", v)) && (setAdding(false), true)} fields={[
            { name: "name", label: "Name", maxLength: 40, required: true },
            { name: "url", label: "Link", type: "url", placeholder: "https://", required: true },
            { name: "lower_wins", label: "Lower score wins", type: "checkbox" },
          ]} />
        </Sheet>
      )}
    </>
  );
}
