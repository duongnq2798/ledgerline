import s from "./SectionHead.module.css";

/** A section's head (spec §3): "01 / RECEIPT" with a hairline running on to the right edge, like
 * an entry in a ledger, then the serif title in regular weight. `id` goes on the heading, for
 * in-page anchors and the section's aria-labelledby. PageHead uses it with `as="h1"`; without an
 * index and label there is no entry line. */
export function SectionHead({
  index,
  label,
  title,
  id,
  as: Heading = "h2",
}: {
  index?: string;
  label?: string;
  title: string;
  id?: string;
  as?: "h1" | "h2";
}) {
  return (
    <div className={s.head}>
      {index && label && (
        <p className={`eyebrow ${s.eyebrow}`}>
          {index} / {label}
        </p>
      )}
      <Heading id={id} className={Heading === "h1" ? `${s.title} ${s.page}` : s.title}>
        {title}
      </Heading>
    </div>
  );
}
