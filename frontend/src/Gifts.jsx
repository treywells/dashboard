import { Check, EyeOff, Gift, Pencil, Plus, Sparkles } from "lucide-react";
import { useState } from "react";
import { useStore } from "./store.jsx";
import { Button, Card, Danger, Form, Rows, Sheet } from "./ui.jsx";

const FIELDS = [
  { name: "title", label: "What is it?", maxLength: 500, required: true },
  { name: "price", label: "Price (optional)", inputMode: "decimal" },
  { name: "url", label: "Link (optional)", type: "url", placeholder: "https://" },
  { name: "notes", label: "Notes (optional)", type: "textarea", maxLength: 2000 },
];

export default function Gifts() {
  const { state, act } = useStore();
  const [sheet, setSheet] = useState(null); // {add: kind} or {edit: id, kind}
  const close = () => setSheet(null);
  const done = async (ok) => (await ok) && (close(), true);
  const editing = sheet?.edit && (sheet.kind === "gift" ? state.gifts : state.wishes).find((g) => g.id === sheet.edit);
  const row = (kind) => (g) => (
    <div className={`line ${g.bought ? "done" : ""}`}>
      <span className="grow"><b>{g.title}</b>{g.notes && <small className="muted">{g.notes}</small>}
        {/^https?:/i.test(g.url) && <small><a className="link" href={g.url} target="_blank" rel="noopener noreferrer">Link</a></small>}</span>
      {g.price !== null && <span className="price">${g.price.toFixed(2)}</span>}
      {kind !== "wish" && <Button icon={Check} kind={g.bought ? "primary" : "ghost"} aria-pressed={!!g.bought} label={`${g.title}: bought`} onClick={() => act(`/gifts/${g.id}/bought`, { on: !g.bought })} />}
      {kind !== "theirs" && <Button icon={Pencil} kind="ghost" label={`Edit ${g.title}`} onClick={() => setSheet({ edit: g.id, kind })} />}
    </div>
  );
  const add = (kind, label) => <Button icon={Plus} label={label} onClick={() => setSheet({ add: kind })} />;
  return (
    <>
      <h1>Gifts</h1>
      <div className="grid wide">
        <Card title="My gift ideas" icon={EyeOff} side={add("gift", "Add a gift idea")}>
          <p className="muted">Only you can see these.</p>
          <Rows items={state.gifts} empty="No ideas yet.">{row("gift")}</Rows>
        </Card>
        {state.partner && <Card title={`${state.partner.name}'s wishlist`} icon={Gift}>
          <p className="muted">They can't see what you mark as bought.</p>
          <Rows items={state.theirWishes} empty="Nothing yet.">{row("theirs")}</Rows>
        </Card>}
        <Card title="My wishlist" icon={Sparkles} side={add("wish", "Add a wish")}>
          <p className="muted">Your partner sees this. You won't see what they've bought.</p>
          <Rows items={state.wishes} empty="Drop some hints.">{row("wish")}</Rows>
        </Card>
      </div>
      {sheet?.add && <Sheet title={sheet.add === "gift" ? "Add a gift idea" : "Add a wish"} onClose={close}><Form submit="Add" fields={FIELDS} onSubmit={(v) => done(act("/gifts", { ...v, kind: sheet.add }))} /></Sheet>}
      {editing && (
        <Sheet title="Edit" onClose={close}>
          <Form fields={FIELDS} values={editing} onSubmit={(v) => done(act(`/gifts/${editing.id}/edit`, v))}>
            <Danger onConfirm={() => done(act(`/gifts/${editing.id}/delete`))}>Delete</Danger>
          </Form>
          {sheet.kind === "gift" && <><hr /><Form submit="Add private reminder" fields={[{ name: "date", label: "Remind me on", type: "date", required: true }]} onSubmit={(v) => done(act(`/gifts/${editing.id}/remind`, v))} /></>}
        </Sheet>
      )}
    </>
  );
}
