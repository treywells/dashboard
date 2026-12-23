import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Check, Dices, Heart, Pencil, Plus, RotateCcw, Star } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { people, useStore } from "./store.jsx";
import { Button, Card, Danger, Form, Rows, Sheet, spring, Tabs } from "./ui.jsx";

export const LISTS = {
  date: { label: "Dates", add: "Add a date idea", ideas: true },
  movie: { label: "Movies", add: "Add a movie", ideas: true },
  grocery: { label: "Groceries", add: "Add a grocery" },
  todo: { label: "To-do", add: "Add a to-do" },
};

/** Spins through the titles like a slot machine; the server picks the winner. */
function Picker({ kind, items }) {
  const { act, celebrate } = useStore();
  const still = useReducedMotion();
  const [show, setShow] = useState(null);
  const [spinning, setSpinning] = useState(false);
  const spin = async () => {
    const r = await act(`/pick/${kind}`);
    if (!r) return;
    const winner = items.find((i) => i.id === r.id);
    if (!winner) return;
    setSpinning(true);
    for (let n = 0; !still && n < 14; n++) {
      setShow({ n, title: items[n % items.length].title });
      await new Promise((ok) => setTimeout(ok, 50 + n * 12));
    }
    setShow({ n: "won", title: winner.title });
    setSpinning(false);
    celebrate();
  };
  return (
    <Card className="feature picker">
      <div className="slot" role="status" aria-busy={spinning}>
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.span key={show?.n ?? "idle"} className={show?.n === "won" ? "glow" : ""} initial={{ y: 44, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -44, opacity: 0 }} transition={{ duration: spinning ? 0.08 : 0.3 }}>{show?.title ?? "Can't decide?"}</motion.span>
        </AnimatePresence>
      </div>
      <Button icon={Dices} kind="primary" disabled={spinning || !items.length} onClick={spin}>Pick for us</Button>
    </Card>
  );
}

function Stars({ value, onRate }) {
  return (
    <span className="stars">
      {[1, 2, 3, 4, 5].map((n) => (
        <motion.button key={n} type="button" whileTap={{ scale: 1.5 }} aria-pressed={value === n} aria-label={`Rate ${n} of 5`} onClick={() => onRate(value === n ? null : n)}>
          <Star size={17} fill={n <= (value || 0) ? "currentColor" : "none"} aria-hidden />
        </motion.button>
      ))}
    </span>
  );
}

function Item({ item, ideas, onEdit }) {
  const { state, act } = useStore();
  const mine = item.marks[state.me.id];
  const theirs = state.partner && item.marks[state.partner.id];
  return (
    <div className={item.done ? "done" : ""}>
      <div className="line">
        <motion.button type="button" className="tick" whileTap={{ scale: 0.8 }} aria-pressed={!!item.done} aria-label={`${item.done ? "Undo" : "Finish"} ${item.title}`} onClick={() => act(`/items/${item.id}/done`, { on: !item.done })}>
          {item.done ? <RotateCcw size={14} aria-hidden /> : <Check size={14} aria-hidden />}
        </motion.button>
        <span className="grow"><b>{item.title}</b>{item.notes && <small className="muted">{item.notes}</small>}</span>
        {ideas && (
          <motion.button type="button" className="heart" whileTap={{ scale: 1.4 }} aria-pressed={!!mine?.want} aria-label={`Want ${item.title}`} onClick={() => act(`/items/${item.id}/want`, { on: !mine?.want })}>
            <Heart size={21} fill={mine?.want ? "currentColor" : "none"} aria-hidden />
          </motion.button>
        )}
        <Button icon={Pencil} kind="ghost" label={`Edit ${item.title}`} onClick={onEdit} />
      </div>
      {ideas && (
        <div className="line sub">
          <Stars value={mine?.rating} onRate={(rating) => act(`/items/${item.id}/rate`, { rating })} />
          {item.match ? <motion.span className="badge" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={spring}>You both want this</motion.span>
            : theirs?.want && <span className="muted">{state.partner.name} wants this</span>}
          {theirs?.rating && <span className="muted">{state.partner.name}: {theirs.rating}★</span>}
        </div>
      )}
    </div>
  );
}

export default function Lists() {
  const { state, act } = useStore();
  const [params, setParams] = useSearchParams();
  const kind = LISTS[params.get("list")] ? params.get("list") : "date";
  const [editing, setEditing] = useState(null);
  const { ideas, add } = LISTS[kind];
  const items = state.items.filter((i) => i.kind === kind);
  const now = items.find((i) => i.id === editing);
  return (
    <>
      <h1>Lists</h1>
      <Tabs id="lists" value={kind} onChange={(list) => setParams({ list }, { replace: true })} tabs={Object.entries(LISTS).map(([k, l]) => [k, l.label])} />
      {ideas && <Picker key={kind} kind={kind} items={items.filter((i) => !i.done)} />}
      <Card>
        <form className="quick" key={kind} onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          if (await act("/items", { kind, title: form.title.value })) form.reset();
        }}>
          <input name="title" placeholder={add} aria-label={add} maxLength={500} required />
          <Button type="submit" icon={Plus} kind="primary" label="Add" />
        </form>
        <Rows items={items} empty="Nothing here yet.">{(i) => <Item item={i} ideas={ideas} onEdit={() => setEditing(i.id)} />}</Rows>
        {ideas && people(state).length < 2 && <p className="muted">Matches appear once your partner has an account.</p>}
      </Card>
      {now && (
        <Sheet title="Edit" onClose={() => setEditing(null)}>
          <Form values={now} onSubmit={async (v) => (await act(`/items/${now.id}/edit`, v)) && (setEditing(null), true)} fields={[
            { name: "title", label: "Title", maxLength: 500, required: true }, { name: "notes", label: "Notes", type: "textarea", maxLength: 2000 },
          ]}><Danger onConfirm={async () => (await act(`/items/${now.id}/delete`)) && setEditing(null)}>Delete</Danger></Form>
        </Sheet>
      )}
    </>
  );
}
