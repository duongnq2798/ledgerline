import s from "./SectionHead.module.css";

/** A section's head (spec §3): the serif title in regular weight over a ruled hairline. `id` goes
 * on the heading, for in-page anchors and the section's aria-labelledby. PageHead uses it with
 * `as="h1"`. */
export function SectionHead({ title, id, as: Heading = "h2" }: { title: string; id?: string; as?: "h1" | "h2" }) {
  return (
    <div className={s.head}>
      <Heading id={id} className={Heading === "h1" ? `${s.title} ${s.page}` : s.title}>
        {title}
      </Heading>
    </div>
  );
}
