/** The progress marks at the top of the signup and the tutorial. Decorative: the steps are in the text. */
export function Pips({ count, current }: Readonly<{ count: number; current: number }>) {
  return (
    <div className="pips" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <i key={index} data-on={index <= current ? "true" : "false"} />
      ))}
    </div>
  );
}
