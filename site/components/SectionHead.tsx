import s from "./SectionHead.module.css";

/** A section's title on an inner page. The one rule of a section is the line above it (.section in
 * globals.css). `id` is for in-page anchors and the section's aria-labelledby. PageHead uses it with
 * `as="h1"`. */
export function SectionHead({ title, id, as: Heading = "h2" }: { title: string; id?: string; as?: "h1" | "h2" }) {
  return (
    <Heading id={id} className={Heading === "h1" ? s.page : undefined}>
      {title}
    </Heading>
  );
}
