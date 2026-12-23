import { Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { useStore } from "./store.jsx";
import { Button, Card, Danger, Form, Rows, Sheet } from "./ui.jsx";

const FIELDS = [
  { name: "category", label: "Group (e.g. Sizes)", maxLength: 500, required: true },
  { name: "label", label: "Label (e.g. Shoes)", maxLength: 500, required: true },
  { name: "value", label: "Value", maxLength: 500, required: true },
];

export default function House() {
  const { state, act } = useStore();
  const [sheet, setSheet] = useState(null);
  const groups = [...new Set(state.house.map((r) => r.category))];
  const editing = state.house.find((r) => r.id === sheet);
  const done = async (ok) => (await ok) && (setSheet(null), true);
  return (
    <>
      <h1>House info</h1>
      <p className="muted">Sizes, food orders, the vet's number, filter sizes. Don't keep passwords here.</p>
      <div className="grid">
        {groups.map((g) => (
          <Card key={g} title={g}>
            <Rows items={state.house.filter((r) => r.category === g)}>
              {(r) => <div className="line"><span className="grow"><small className="muted">{r.label}</small><b>{r.value}</b></span><Button icon={Pencil} kind="ghost" label={`Edit ${r.label}`} onClick={() => setSheet(r.id)} /></div>}
            </Rows>
          </Card>
        ))}
      </div>
      <Button icon={Plus} kind="primary" onClick={() => setSheet("new")}>Add info</Button>
      {sheet === "new" && <Sheet title="Add info" onClose={() => setSheet(null)}><Form submit="Add" fields={FIELDS} onSubmit={(v) => done(act("/house", v))} /></Sheet>}
      {editing && <Sheet title="Edit" onClose={() => setSheet(null)}><Form fields={FIELDS} values={editing} onSubmit={(v) => done(act(`/house/${editing.id}/edit`, v))}><Danger onConfirm={() => done(act(`/house/${editing.id}/delete`))}>Delete</Danger></Form></Sheet>}
    </>
  );
}
