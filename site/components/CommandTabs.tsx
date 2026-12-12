import type { ReactNode } from "react";
import s from "./CommandTabs.module.css";

export interface CommandTab { id: string; label: string; panel: ReactNode; }

/** Two alternatives (the CSS counts exactly two) of one command, switched with CSS only (radio inputs and :checked), so
 * they work with scripts off and add no JavaScript. The first tab is selected. `name` must be unique
 * on the page. Every panel is rendered, so the text is in the page source whichever is shown. */
export function CommandTabs({ name, label, tabs }: { name: string; label: string; tabs: readonly [CommandTab, CommandTab] }) {
  return (
    <div className={s.tabs} role="radiogroup" aria-label={label} style={{ "--n": tabs.length } as React.CSSProperties}>
      {tabs.map((t, i) => (
        <input key={t.id} className={s.radio} type="radio" name={name} id={`${name}-${t.id}`} defaultChecked={i === 0} data-i={i} />
      ))}
      <div className={s.labels}>
        {tabs.map((t) => (
          <label key={t.id} htmlFor={`${name}-${t.id}`} className={s.label} data-tab={t.id}>
            {t.label}
          </label>
        ))}
      </div>
      {tabs.map((t) => (
        <div key={t.id} className={s.panel} data-tab={t.id}>
          {t.panel}
        </div>
      ))}
    </div>
  );
}
