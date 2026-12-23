import { AnimatePresence, motion, useMotionValue, useTransform } from "motion/react";
import { Pencil, Plus, ShoppingCart, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { useStore } from "./store.jsx";
import { Button, Card, Danger, Form, Rows, Sheet, spring } from "./ui.jsx";

const FIELDS = [
  { name: "title", label: "Meal or takeout spot", maxLength: 500, required: true },
  { name: "notes", label: "Ingredients, one per line (optional)", type: "textarea", maxLength: 2000 },
];

function SwipeCard({ meal, onVote, top }) {
  const x = useMotionValue(0);
  const rotate = useTransform(x, [-200, 200], [-14, 14]);
  const yes = useTransform(x, [20, 110], [0, 1]);
  const no = useTransform(x, [-110, -20], [1, 0]);
  const count = meal.notes.split("\n").filter((l) => l.trim()).length;
  return (
    <motion.div className="swipe" data-meal={meal.id} style={{ x, rotate, zIndex: top ? 2 : 1 }} drag={top ? "x" : false} dragSnapToOrigin dragElastic={0.7}
      onDragEnd={(_, i) => Math.abs(i.offset.x) > 100 && onVote(i.offset.x > 0 ? "yes" : "no")}
      initial={{ scale: 0.9, opacity: 0, y: 20 }} animate={{ scale: top ? 1 : 0.94, opacity: 1, y: top ? 0 : 14 }}
      exit={{ opacity: 0, scale: 0.8, transition: { duration: 0.2 } }} transition={spring}>
      <motion.i className="stamp yes" style={{ opacity: yes }} aria-hidden>YES</motion.i>
      <motion.i className="stamp no" style={{ opacity: no }} aria-hidden>NO</motion.i>
      <b>{meal.title}</b>
      <span className="muted">{count ? `${count} ingredient${count === 1 ? "" : "s"}` : "No ingredients listed"}</span>
    </motion.div>
  );
}

export default function Dinner() {
  const { state, act } = useStore();
  const [sheet, setSheet] = useState(null); // "new" or a meal id
  const deck = state.meals.filter((m) => m.mine === null);
  const editing = state.meals.find((m) => m.id === sheet);
  const vote = (id, answer) => act(`/dinner/${id}/${answer}`);
  const done = async (ok) => (await ok) && (setSheet(null), true);
  return (
    <>
      <h1>What's for dinner?</h1>
      <Card className="feature">
        <div className="deck">
          <AnimatePresence>
            {deck.slice(0, 2).reverse().map((m) => <SwipeCard key={m.id} meal={m} top={m.id === deck[0].id} onVote={(a) => vote(m.id, a)} />)}
          </AnimatePresence>
          {!deck.length && <p className="muted">{state.meals.length ? "You've voted on everything tonight." : "Add your go-to meals and takeout spots."}</p>}
        </div>
        {deck.length > 0 && (
          <div className="wrap center">
            <Button icon={ThumbsDown} onClick={() => vote(deck[0].id, "no")}>No</Button>
            <Button icon={ThumbsUp} kind="primary" onClick={() => vote(deck[0].id, "yes")}>Yes</Button>
          </div>
        )}
      </Card>
      <Card title="Meals" side={<Button icon={Plus} label="Add a meal" onClick={() => setSheet("new")} />}>
        <Rows items={[...state.meals].sort((a, b) => b.match - a.match)} empty="No meals yet.">
          {(m) => (
            <div className="line">
              <span className="grow"><b>{m.title}</b>
                <small className="muted">{m.mine === null ? "Not voted" : `You: ${m.mine ? "yes" : "no"}`}{m.theirs !== null && ` · ${state.partner.name}: ${m.theirs ? "yes" : "no"}`}</small></span>
              {m.match && <span className="badge">Match!</span>}
              {m.mine !== null && <Button icon={m.mine ? ThumbsDown : ThumbsUp} kind="ghost" label={`Change to ${m.mine ? "no" : "yes"}`} onClick={() => vote(m.id, m.mine ? "no" : "yes")} />}
              {m.notes && <Button icon={ShoppingCart} kind="ghost" label={`Add ${m.title} ingredients to groceries`} onClick={() => act(`/dinner/${m.id}/shop`)} />}
              <Button icon={Pencil} kind="ghost" label={`Edit ${m.title}`} onClick={() => setSheet(m.id)} />
            </div>
          )}
        </Rows>
        <p className="muted">Their vote shows once you've voted. Votes reset at midnight.</p>
      </Card>
      {sheet === "new" && <Sheet title="Add a meal" onClose={() => setSheet(null)}><Form submit="Add" fields={FIELDS} onSubmit={(v) => done(act("/items", { ...v, kind: "meal" }))} /></Sheet>}
      {editing && (
        <Sheet title="Edit meal" onClose={() => setSheet(null)}>
          <Form fields={FIELDS} values={editing} onSubmit={(v) => done(act(`/items/${editing.id}/edit`, v))}>
            <Danger onConfirm={() => done(act(`/items/${editing.id}/delete`))}>Delete</Danger>
          </Form>
        </Sheet>
      )}
    </>
  );
}
