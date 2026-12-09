// The birth date as three wheels (day, month name, year), as the approved mockup "option B". Each
// wheel is a listbox: it takes the focus, the arrow keys, PageUp/PageDown, Home and End, and reads
// the chosen value out. Enter and Space choose the focused row, as a click does. Nothing is chosen
// at first: each wheel starts on an empty row, so a date is sent only when the user has picked all
// three parts.

import { useEffect, useId, useRef, useState, type KeyboardEvent, type UIEvent } from "react";

import { useT } from "@/i18n/form";
import { MONTH_NAMES } from "@/i18n/he";
import { birthYears, daysInMonth, partsFromIso, toIsoDate } from "@/lib/birth";

/** One row of a wheel. The value null is the empty row ("לא נבחר"). */
type Option = { value: number | null; text: string };

type Parts = { day: number | null; month: number | null; year: number | null };

/** The height of one row in px. The CSS uses the same number (.wheel__item). */
const ROW_HEIGHT = 40;
/** How far PageUp and PageDown move, in rows. */
const PAGE_ROWS = 10;

/**
 * The birth date. `value` is the date to start from (YYYY-MM-DD, or "" for none); `onChange` gets
 * the date whenever all three parts are chosen, and "" while one is still missing.
 */
export function BirthDateWheels({
  value,
  onChange,
}: Readonly<{ value: string; onChange: (birth: string) => void }>) {
  const t = useT();
  const baseId = useId();
  const [today] = useState(() => new Date());
  const [parts, setParts] = useState<Parts>(() => partsFromIso(value));

  const notChosen: Option = { value: null, text: t("birthNotChosen") };
  const days = daysInMonth(parts.month, parts.year);
  const dayOptions: Option[] = [
    notChosen,
    ...Array.from({ length: days }, (_, index) => ({ value: index + 1, text: String(index + 1) })),
  ];
  const monthOptions: Option[] = [
    notChosen,
    ...MONTH_NAMES.map((name, index) => ({ value: index + 1, text: name })),
  ];
  const yearOptions: Option[] = [
    notChosen,
    ...birthYears(today).map((year) => ({ value: year, text: String(year) })),
  ];

  /** Stores a new choice. A day past the end of the month is brought back to its last day. */
  function choose(next: Parts) {
    const last = daysInMonth(next.month, next.year);
    const fixed: Parts = { ...next, day: next.day === null ? null : Math.min(next.day, last) };
    setParts(fixed);
    const { day, month, year } = fixed;
    onChange(day !== null && month !== null && year !== null ? toIsoDate(year, month, day) : "");
  }

  return (
    <fieldset className="birth">
      <legend className="sr-only">{t("birthLabel")}</legend>
      <p className="field-label" aria-hidden="true">
        {t("birthLabel")}
      </p>
      <div className="wheelwrap">
        <span className="wheelwrap__band" aria-hidden="true" />
        <Wheel
          id={`${baseId}-day`}
          label={t("birthDay")}
          options={dayOptions}
          selected={parts.day}
          onSelect={(day) => choose({ ...parts, day })}
        />
        <Wheel
          id={`${baseId}-month`}
          label={t("birthMonth")}
          options={monthOptions}
          selected={parts.month}
          onSelect={(month) => choose({ ...parts, month })}
        />
        <Wheel
          id={`${baseId}-year`}
          label={t("birthYear")}
          options={yearOptions}
          selected={parts.year}
          onSelect={(year) => choose({ ...parts, year })}
        />
      </div>
    </fieldset>
  );
}

function Wheel({
  id,
  label,
  options,
  selected,
  onSelect,
}: Readonly<{
  id: string;
  label: string;
  options: Option[];
  selected: number | null;
  onSelect: (value: number | null) => void;
}>) {
  const list = useRef<HTMLDivElement>(null);
  // The row the user's own scrolling last chose. The wheel must not scroll to it again, or a fling
  // would stop short; any other change (a key press, a choice in another wheel) does scroll it.
  const scrolledRow = useRef<number | null>(null);
  const index = Math.max(0, options.findIndex((option) => option.value === selected));

  // Keeps the chosen row in the centre band, for a key press or a choice made elsewhere.
  useEffect(() => {
    const element = list.current;
    if (element === null) return;
    if (scrolledRow.current === index) {
      scrolledRow.current = null;
      return;
    }
    element.scrollTop = index * ROW_HEIGHT;
  }, [index]);

  /**
   * Chooses a row. If the wheel has the focus, the focus moves to the chosen row with it, so the
   * focused row is always the chosen one (Enter and Space then choose the same row).
   */
  function pick(row: number) {
    if (row === index) return;
    onSelect(options[row].value);
    const element = list.current;
    if (element?.contains(document.activeElement)) {
      (element.children[row] as HTMLElement).focus({ preventScroll: true });
    }
  }

  function handleScroll(event: UIEvent<HTMLDivElement>) {
    const scrolled = Math.round(event.currentTarget.scrollTop / ROW_HEIGHT);
    const near = Math.min(Math.max(scrolled, 0), options.length - 1);
    if (near !== index) {
      scrolledRow.current = near;
      pick(near);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const last = options.length - 1;
    const target = {
      ArrowDown: index + 1,
      ArrowUp: index - 1,
      PageDown: index + PAGE_ROWS,
      PageUp: index - PAGE_ROWS,
      Home: 0,
      End: last,
    }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    pick(Math.min(Math.max(target, 0), last));
  }

  return (
    <div
      ref={list}
      id={id}
      className="wheel"
      role="listbox"
      tabIndex={0}
      aria-label={label}
      aria-activedescendant={`${id}-row-${index}`}
      onScroll={handleScroll}
      onKeyDown={handleKeyDown}
    >
      {options.map((option, row) => (
        <div
          key={option.value ?? "none"}
          id={`${id}-row-${row}`}
          role="option"
          aria-selected={row === index}
          tabIndex={-1}
          className="wheel__item"
          onClick={() => pick(row)}
          onKeyDown={(event) => {
            if (event.key !== "Enter" && event.key !== " ") return;
            event.preventDefault();
            pick(row);
          }}
        >
          {option.text}
        </div>
      ))}
    </div>
  );
}
