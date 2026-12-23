import { animate, AnimatePresence, motion, useReducedMotion } from "motion/react";
import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useStore } from "./store.jsx";

export const spring = { type: "spring", stiffness: 380, damping: 32 };

export function Card({ title, icon: Icon, side, children, className = "", ...rest }) {
  return (
    <section className={`card ${className}`} {...rest}>
      {title && (
        <header className="card-head">
          {Icon && <span className="chip-icon"><Icon size={17} aria-hidden /></span>}
          <h2>{title}</h2>
          {side && <div className="side">{side}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

/** List whose rows glide when added, removed or reordered. */
export function Rows({ items, children, empty }) {
  return (
    <ul className="rows">
      <AnimatePresence initial={false} mode="popLayout">
        {items.map((x) => (
          // layoutDependency: don't re-measure while the card around the list is being dragged
          <motion.li key={x.id} layout layoutDependency={items.map((i) => i.id).join()} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, x: -40 }} transition={spring}>
            {children(x)}
          </motion.li>
        ))}
      </AnimatePresence>
      {!items.length && <li className="muted empty">{empty}</li>}
    </ul>
  );
}

export function Button({ icon: Icon, children, kind = "", label, ...rest }) {
  return (
    <motion.button type="button" whileTap={{ scale: 0.93 }} className={`btn ${kind} ${children ? "" : "square"}`}
      aria-label={label} title={label} {...rest}>
      {Icon && <Icon size={18} aria-hidden />}
      {children}
    </motion.button>
  );
}

/** Needs a second tap, instead of a pop-up question. */
export function Danger({ children, onConfirm }) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => setArmed(false), 3000);
    return () => clearTimeout(t);
  }, [armed]);
  return (
    <Button kind={armed ? "danger armed" : "danger"} onClick={() => (armed ? onConfirm() : setArmed(true))}>
      <span aria-live="polite">{armed ? "Tap again to confirm" : children}</span>
    </Button>
  );
}

export function Sheet({ title, onClose, children }) {
  const ref = useRef();
  const { toast } = useStore();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog ref={ref} className="sheet" aria-label={title} onCancel={(e) => (e.preventDefault(), onClose())}
      onClick={(e) => e.target === ref.current && onClose()}>
      <div className="sheet-body">
        <header className="card-head"><h2>{title}</h2><div className="side"><Button icon={X} label="Close" kind="ghost" onClick={onClose} /></div></header>
        {/* an open dialog covers the normal messages, so errors are repeated inside it */}
        {toast?.bad && <p className="toast bad in-sheet" role="alert">{toast.text}</p>}
        {children}
      </div>
    </dialog>
  );
}

/** fields: [{name, label, type?, options?, required?}]. onSubmit gets a plain object; return truthy when saved. */
export function Form({ fields, values = {}, submit = "Save", onSubmit, children }) {
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const out = Object.fromEntries(new FormData(form));
    fields.forEach((f) => f.type === "checkbox" && (out[f.name] = form.elements[f.name].checked));
    setBusy(true);
    const ok = await onSubmit(out);
    setBusy(false);
    if (ok && form.isConnected) form.reset();
  };
  return (
    <form className="form" onSubmit={send}>
      {fields.map(({ name, label, type = "text", options, ...rest }) => {
        const value = values[name] ?? "";
        if (type === "checkbox")
          return <label key={name} className="check"><input type="checkbox" className="switch" name={name} defaultChecked={!!value} />{label}</label>;
        return (
          <label key={name}>
            <span>{label}</span>
            {type === "select" ? (
              <select name={name} defaultValue={value} {...rest}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            ) : type === "textarea" ? (
              <textarea name={name} defaultValue={value} rows={4} {...rest} />
            ) : (
              <input name={name} type={type} defaultValue={value} {...rest} />
            )}
          </label>
        );
      })}
      <Button type="submit" kind="primary" disabled={busy}>{submit}</Button>
      {children}
    </form>
  );
}

export function Count({ value }) {
  const ref = useRef();
  const from = useRef(0);
  const still = useReducedMotion();
  useEffect(() => {
    if (still) return void (ref.current.textContent = value);
    const run = animate(from.current, value, { duration: 0.9, ease: "easeOut", onUpdate: (v) => ref.current && (ref.current.textContent = Math.round(v)) });
    from.current = value;
    return () => run.stop();
  }, [value, still]);
  return <span ref={ref}>{value}</span>;
}

export function Tabs({ id, tabs, value, onChange }) {
  return (
    <div className="tabs" role="group">
      {tabs.map(([key, label]) => (
        <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>
          {key === value && <motion.span layoutId={id} className="tab-pill" transition={spring} />}
          <span>{label}</span>
        </button>
      ))}
    </div>
  );
}

const COLORS = ["#4c8dff", "#7cc4ff", "#22d3ee", "#a5b4fc", "#ffffff"];
export function Party({ go }) {
  const still = useReducedMotion();
  const [bits, setBits] = useState([]);
  useEffect(() => {
    if (!go || still) return;
    setBits(Array.from({ length: 36 }, (_, i) => ({ id: `${go}-${i}`, a: Math.random() * 6.28, r: 120 + Math.random() * 260, c: COLORS[i % 5], s: 6 + Math.random() * 8 })));
    const t = setTimeout(() => setBits([]), 1500);
    return () => clearTimeout(t);
  }, [go, still]);
  return (
    <div className="party" aria-hidden>
      {bits.map((b) => (
        <motion.i key={b.id} style={{ background: b.c, width: b.s, height: b.s }} initial={{ x: 0, y: 0, opacity: 1, scale: 0.4 }}
          animate={{ x: Math.cos(b.a) * b.r, y: Math.sin(b.a) * b.r + 140, opacity: 0, scale: 1, rotate: 260 }} transition={{ duration: 1.3, ease: "easeOut" }} />
      ))}
    </div>
  );
}
