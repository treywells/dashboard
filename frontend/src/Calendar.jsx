import { AnimatePresence, motion } from "motion/react";
import { Bell, Check, ChevronLeft, ChevronRight, Lock, Pencil, Plus, Repeat, RotateCcw, Timer } from "lucide-react";
import { useEffect, useState } from "react";
import { niceDate, useStore } from "./store.jsx";
import { Button, Card, Danger, Form, Rows, Sheet } from "./ui.jsx";

const REMIND = [["", "No reminder"], [0, "On the day"], [1, "1 day before"], [3, "3 days before"], [7, "1 week before"], [14, "2 weeks before"], [30, "30 days before"]];
const fields = (mine) => [
  { name: "title", label: "Title", maxLength: 500, required: true },
  { name: "date", label: "Date", type: "date", required: true },
  { name: "time", label: "Time (optional)", type: "time" },
  { name: "repeat", label: "Repeats", type: "select", options: ["none", "weekly", "monthly", "yearly"].map((r) => [r, r === "none" ? "Doesn't repeat" : r[0].toUpperCase() + r.slice(1)]) },
  { name: "remind", label: "Reminder", type: "select", options: REMIND },
  { name: "countdown", label: "Show a countdown", type: "checkbox" },
  ...(mine ? [{ name: "private", label: "Only me", type: "checkbox" }] : []),
];
const pad = (n) => String(n).padStart(2, "0");

function EventRow({ e, onEdit }) {
  const { act } = useStore();
  return (
    <div className={`line ${e.done ? "done" : ""}`}>
      <span className="grow"><b>{e.title}</b>
        <small className="muted icons">{niceDate(e.next || e.date, { month: "short", day: "numeric", year: "numeric" })} {e.time}
          {e.repeat !== "none" && <><Repeat size={12} aria-hidden />{e.repeat}</>}
          {e.remind !== null && <Bell size={12} aria-label="has a reminder" />}
          {e.countdown && <Timer size={12} aria-label="has a countdown" />}
          {e.private && <><Lock size={12} aria-hidden />only you</>}</small></span>
      {e.repeat === "none" && <Button icon={e.done ? RotateCcw : Check} kind="ghost" label={`${e.done ? "Undo" : "Finish"} ${e.title}`} onClick={() => act(`/events/${e.id}/done`, { on: !e.done })} />}
      <Button icon={Pencil} kind="ghost" label={`Edit ${e.title}`} onClick={onEdit} />
    </div>
  );
}

export default function Calendar() {
  const { state, act } = useStore();
  const [ty, tm] = state.today.split("-").map(Number);
  const [at, setAt] = useState({ y: ty, m: tm, dir: 0 });
  const [picked, setPicked] = useState(state.today);
  const [sheet, setSheet] = useState(null); // "new" or an event id
  const [month, setMonth] = useState({ key: "", days: {} });
  const key = `${at.y}-${pad(at.m)}`;
  useEffect(() => {
    let stale = false;
    fetch(`/api/month/${at.y}/${at.m}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && !stale && setMonth({ key, days: d.days })).catch(() => {});
    return () => (stale = true);
  }, [key, state.events]);
  const move = (dir) => {
    const d = new Date(at.y, at.m - 1 + dir, 1);
    setAt({ y: d.getFullYear(), m: d.getMonth() + 1, dir });
  };
  const days = month.key === key ? month.days : {};
  const blanks = new Date(at.y, at.m - 1, 1).getDay();
  const length = new Date(at.y, at.m, 0).getDate();
  const byId = Object.fromEntries(state.events.map((e) => [e.id, e]));
  const editing = byId[sheet];
  const onDay = picked.startsWith(key) ? (days[Number(picked.slice(8))] || []).map((id) => byId[id]).filter(Boolean) : [];
  const done = async (ok) => (await ok) && (setSheet(null), true);
  return (
    <>
      <h1>Calendar</h1>
      <div className="split">
        <Card>
          <div className="line month-head">
            <Button icon={ChevronLeft} kind="ghost" label="Previous month" onClick={() => move(-1)} />
            <h2 aria-live="polite">{niceDate(`${key}-01`, { month: "long", year: "numeric" })}</h2>
            <Button icon={ChevronRight} kind="ghost" label="Next month" onClick={() => move(1)} />
          </div>
          <div className="week-names" aria-hidden>{["S", "M", "T", "W", "T", "F", "S"].map((d, i) => <span key={i}>{d}</span>)}</div>
          <div className="month-clip">
            <AnimatePresence mode="popLayout" initial={false} custom={at.dir}>
              <motion.div key={key} className="month" custom={at.dir} variants={{ from: (d) => ({ x: `${d * 100}%`, opacity: 0 }), on: { x: 0, opacity: 1 }, to: (d) => ({ x: `${d * -100}%`, opacity: 0 }) }}
                initial="from" animate="on" exit="to" transition={{ type: "spring", stiffness: 300, damping: 34 }}>
                {Array.from({ length: blanks }, (_, i) => <span key={`b${i}`} />)}
                {Array.from({ length }, (_, i) => {
                  const iso = `${key}-${pad(i + 1)}`;
                  const n = days[i + 1]?.length || 0;
                  return (
                    <button key={iso} type="button" aria-pressed={iso === picked} aria-current={iso === state.today ? "date" : undefined}
                      aria-label={`${niceDate(iso, { month: "long", day: "numeric" })}, ${n} event${n === 1 ? "" : "s"}`} onClick={() => setPicked(iso)}>
                      {i + 1}<span className="pips">{Array.from({ length: Math.min(n, 3) }, (_, j) => <i key={j} />)}</span>
                    </button>
                  );
                })}
              </motion.div>
            </AnimatePresence>
          </div>
        </Card>
        <Card title={niceDate(picked, { weekday: "long", month: "short", day: "numeric" })} side={<Button icon={Plus} kind="primary" onClick={() => setSheet("new")}>Add</Button>}>
          <Rows items={onDay} empty="Nothing planned.">{(e) => <EventRow e={e} onEdit={() => setSheet(e.id)} />}</Rows>
        </Card>
      </div>
      <Card title="Everything"><Rows items={state.events} empty="No events or reminders yet.">{(e) => <EventRow e={e} onEdit={() => setSheet(e.id)} />}</Rows></Card>
      {sheet === "new" && <Sheet title="Add an event or reminder" onClose={() => setSheet(null)}><Form submit="Add" fields={fields(true)} values={{ date: picked, repeat: "none" }} onSubmit={(v) => done(act("/events", v))} /></Sheet>}
      {editing && (
        <Sheet title="Edit" onClose={() => setSheet(null)}>
          <Form fields={fields(editing.mine)} values={editing} onSubmit={(v) => done(act(`/events/${editing.id}/edit`, v))}>
            <Danger onConfirm={() => done(act(`/events/${editing.id}/delete`))}>Delete</Danger>
          </Form>
        </Sheet>
      )}
    </>
  );
}
