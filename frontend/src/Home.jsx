import { closestCenter, DndContext, KeyboardSensor, PointerSensor, useSensor, useSensors } from "@dnd-kit/core";
import { arrayMove, rectSortingStrategy, SortableContext, sortableKeyboardCoordinates, useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { motion } from "motion/react";
import { AlarmClock, CalendarDays, Check, Eye, EyeOff, Gamepad2, GripVertical, ListChecks, MessageCircleHeart, Send, SlidersHorizontal, Timer, UtensilsCrossed } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PlayLink, WeekBar } from "./Games.jsx";
import { LISTS } from "./Lists.jsx";
import { nameOf, niceDate, people, useStore } from "./store.jsx";
import { Button, Card, Count, Form, Rows, spring } from "./ui.jsx";

function Today({ state }) {
  return (
    <Rows items={state.events.filter((e) => e.days === 0 && !e.done)} empty="Nothing on the calendar.">
      {(e) => <div className="line"><span>{e.title}</span><span className="muted">{e.time || "all day"}</span></div>}
    </Rows>
  );
}

function Reminders({ state, act }) {
  return (
    <Rows items={state.events.filter((e) => e.due)} empty="All caught up.">
      {(e) => (
        <div className="line">
          <span>{e.title} <span className="muted">{niceDate(e.next || e.date)}</span></span>
          {e.repeat === "none" && <Button icon={Check} label={`Mark ${e.title} done`} onClick={() => act(`/events/${e.id}/done`, { on: true })} />}
        </div>
      )}
    </Rows>
  );
}

function GamesCard({ state }) {
  return (
    <>
      <WeekBar state={state} />
      <Rows items={state.games} empty="No games yet.">
        {(g) => (
          <div className="line">
            <PlayLink game={g} className="link">{g.name}</PlayLink>
            <span className="scores">
              {people(state).map((p, i) => <span key={p.id} className={i ? "them" : "me"} title={p.name}>{g.today[p.id]?.label ?? "–"}</span>)}
            </span>
          </div>
        )}
      </Rows>
    </>
  );
}

function Countdowns({ state }) {
  return (
    <Rows items={state.events.filter((e) => e.countdown && e.next && !e.done)} empty="Turn on “countdown” for a calendar entry.">
      {(e) => <div className="line"><span>{e.title}</span><span className="days"><b><Count value={e.days} /></b> day{e.days === 1 ? "" : "s"}</span></div>}
    </Rows>
  );
}

function Pings({ state, act }) {
  return (
    <>
      <div className="wrap">{state.quick.map((text) => <Button key={text} onClick={() => act("/ping", { text })}>{text}</Button>)}</div>
      <Rows items={state.pings} empty="No pings today.">
        {(p) => <div className="line"><span><b>{nameOf(state, p.user_id)}</b> {p.text}</span><span className="muted">{p.at.slice(11, 16)}</span></div>}
      </Rows>
    </>
  );
}

function Question({ state, act }) {
  const q = state.question;
  return (
    <>
      <p className="question">{q.text}</p>
      {q.theirs ? (
        <motion.div initial={{ rotateX: 80, opacity: 0 }} animate={{ rotateX: 0, opacity: 1 }} transition={spring}>
          <p className="bubble me">{q.mine}</p>
          <p className="bubble them"><b>{state.partner.name}</b> {q.theirs}</p>
        </motion.div>
      ) : (
        <>
          {q.waiting && <p className="muted">{state.partner.name} has answered. Answer to see it.</p>}
          {q.mine && <p className="muted">Saved. Hidden until you've both answered.</p>}
          <Form key={q.mine} submit="Save answer" values={{ text: q.mine }} onSubmit={(v) => act("/question", v)}
            fields={[{ name: "text", label: "Your answer", type: "textarea", rows: 2, maxLength: 1000, required: true }]} />
        </>
      )}
    </>
  );
}

function DinnerCard({ state }) {
  const hits = state.meals.filter((m) => m.match);
  const left = state.meals.filter((m) => m.mine === null).length;
  if (hits.length) return <p>You both want <b className="glow">{hits.map((m) => m.title).join(" or ")}</b>.</p>;
  return <p className="muted">{!state.meals.length ? "Add your go-to meals to start." : left ? `${left} still to swipe.` : "No match yet tonight."}</p>;
}

function ListsCard({ state }) {
  return (
    <div className="stats">
      {Object.entries(LISTS).map(([kind, { label }]) => (
        <Link key={kind} to={`/lists?list=${kind}`}><b><Count value={state.items.filter((i) => i.kind === kind && !i.done).length} /></b>{label}</Link>
      ))}
    </div>
  );
}

// To add a card: write the component, add a line here. Saved layouts pick it up automatically.
const CARDS = {
  today: { title: "Today", icon: CalendarDays, to: "/calendar", body: Today },
  games: { title: "Games", icon: Gamepad2, to: "/games", body: GamesCard },
  reminders: { title: "Due reminders", icon: AlarmClock, to: "/calendar", body: Reminders },
  countdowns: { title: "Countdowns", icon: Timer, to: "/calendar", body: Countdowns },
  pings: { title: "Pings", icon: Send, body: Pings },
  question: { title: "Question of the day", icon: MessageCircleHeart, body: Question },
  dinner: { title: "Dinner", icon: UtensilsCrossed, to: "/dinner", body: DinnerCard },
  lists: { title: "Lists", icon: ListChecks, to: "/lists", body: ListsCard },
};

function HomeCard({ id, index, arranging, hidden, onToggle, state, act }) {
  const { title, icon, to, body: Body } = CARDS[id];
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id, disabled: !arranging });
  // The outer div belongs to drag-and-drop, the inner one to motion: both set transform.
  return (
    <div ref={setNodeRef} style={{ transform: CSS.Translate.toString(transform), transition }} className={isDragging ? "dragging" : ""} data-card={id}>
      <motion.div initial={{ opacity: 0, y: 26 }} animate={{ opacity: hidden ? 0.45 : 1, y: 0, scale: isDragging ? 1.03 : 1 }} transition={{ ...spring, delay: arranging ? 0 : index * 0.045 }}>
        <div className={arranging && !isDragging ? "wiggle" : ""}>
          <Card title={title} icon={icon} side={
            arranging ? (
              <>
                <Button icon={hidden ? EyeOff : Eye} kind="ghost" label={`${hidden ? "Show" : "Hide"} ${title}`} onClick={() => onToggle(id)} />
                <button type="button" ref={setActivatorNodeRef} className="btn ghost square grip" {...attributes} {...listeners} aria-label={`Move ${title}`}><GripVertical size={18} aria-hidden /></button>
              </>
            ) : to && <Link className="link" to={to}>Open</Link>
          }>
            <div inert={arranging}><Body state={state} act={act} /></div>
          </Card>
        </div>
      </motion.div>
    </div>
  );
}

export default function Home() {
  const { state, act } = useStore();
  const saved = JSON.stringify(state.layout);
  const [arranging, setArranging] = useState(false);
  const [layout, setLayout] = useState(state.layout);
  useEffect(() => setLayout(JSON.parse(saved)), [saved]);
  const known = layout.order.filter((id) => CARDS[id]);
  const order = [...known, ...Object.keys(CARDS).filter((id) => !known.includes(id))];
  const hidden = layout.hidden.filter((id) => CARDS[id]);
  const shown = arranging ? order : order.filter((id) => !hidden.includes(id));
  const sensors = useSensors(useSensor(PointerSensor), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));

  const save = (next) => {
    setLayout(next);
    act("/layout", next).then((ok) => ok || setLayout(JSON.parse(saved)));
  };
  const drop = ({ active, over }) => {
    if (over && active.id !== over.id) save({ order: arrayMove(order, order.indexOf(active.id), order.indexOf(over.id)), hidden });
  };
  const toggle = (id) => save({ order, hidden: hidden.includes(id) ? hidden.filter((x) => x !== id) : [...hidden, id] });

  const hour = new Date().getHours();
  const played = state.games.filter((g) => g.today[state.me.id]).length;
  return (
    <>
      <header className="hero">
        <p className="muted">{niceDate(state.today, { weekday: "long", month: "long", day: "numeric" })}</p>
        <h1>{hour < 5 ? "Good night" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening"}, <span className="gradient">{state.me.name}</span></h1>
        <div className="line">
          <p className="muted">{state.games.length ? (played === state.games.length ? "Every game played today 🎉" : `${played} of ${state.games.length} games played`) : ""}</p>
          <Button icon={arranging ? Check : SlidersHorizontal} kind={arranging ? "primary" : ""} aria-pressed={arranging} onClick={() => setArranging(!arranging)}>{arranging ? "Done" : "Arrange"}</Button>
        </div>
      </header>
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={drop}>
        <SortableContext items={shown} strategy={rectSortingStrategy}>
          <div className="grid">
            {shown.map((id, i) => <HomeCard key={id} id={id} index={i} arranging={arranging} hidden={hidden.includes(id)} onToggle={toggle} state={state} act={act} />)}
          </div>
        </SortableContext>
      </DndContext>
    </>
  );
}
