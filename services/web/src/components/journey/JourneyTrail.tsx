// The trail: "את כאן" on top, the weeks and the milestones below it, newest first, and the start at
// the bottom. A week is a button that opens its page. A milestone only says what happened.

import { useNavigate } from "react-router";

import type { JourneyWeek } from "@/api/types";
import { Avatar } from "@/components/avatar/Avatar";
import { useMyAvatar } from "@/components/avatar/useMyAvatar";
import { useT } from "@/i18n/form";
import type { Milestone, Trail, TrailEntry, TrailWeek } from "@/lib/journey";
import { useWideScreen } from "@/lib/layout";

import { FeelingChipList } from "./FeelingChipList";
import { FALLBACK_WIDTH, layoutTrail, radiusOf, trailPath, type Placement } from "./trailLayout";
import { useElementWidth } from "./useElementWidth";

type Translate = ReturnType<typeof useT>;

/** One dot on the trail: the orb (the current week, or the window when it has no week yet), a week, or a milestone. */
type NodeModel =
  | { id: string; kind: "now"; week: JourneyWeek | null; range: string | null; deleted: boolean }
  | { id: string; kind: "week"; item: TrailWeek }
  | { id: string; kind: "milestone"; milestone: Milestone };

export function JourneyTrail({ trail }: Readonly<{ trail: Trail }>) {
  const t = useT();
  const wide = useWideScreen();
  const [ref, measured] = useElementWidth<HTMLDivElement>();
  const compact = !wide;
  const width = measured > 0 ? measured : FALLBACK_WIDTH;
  const nodes = [nowNode(trail), ...trail.entries.map(nodeOf)];
  const layout = layoutTrail(
    nodes.map((node) => radiusOf(node.kind, compact)),
    width,
    compact,
  );

  return (
    <div ref={ref} className="trail" style={{ height: layout.height }}>
      <svg
        className="trail__path"
        width={width}
        height={layout.height}
        aria-hidden="true"
        focusable="false"
      >
        <path d={trailPath(layout.placements)} />
      </svg>
      <ul className="trail__nodes" aria-label={t("journeyTitle")}>
        {nodes.map((node, index) => (
          <TrailNode
            key={node.id}
            node={node}
            placement={layout.placements[index]}
            compact={compact}
          />
        ))}
      </ul>
    </div>
  );
}

function nowNode(trail: Trail): NodeModel {
  const { week, range, deleted } = trail.now;
  return { id: "now", kind: "now", week, range, deleted };
}

function nodeOf(entry: TrailEntry): NodeModel {
  if (entry.kind === "week") {
    return { id: `week-${entry.week.week.week_id}`, kind: "week", item: entry.week };
  }
  const { kind, date } = entry.milestone;
  return { id: `milestone-${kind}-${date}`, kind: "milestone", milestone: entry.milestone };
}

function TrailNode({
  node,
  placement,
  compact,
}: Readonly<{ node: NodeModel; placement: Placement; compact: boolean }>) {
  return (
    <li className="trail__node" style={{ left: placement.x, top: placement.y }}>
      <TrailDot node={node} compact={compact} />
      <div
        className={`trail__label trail__label--${node.kind}`}
        style={{ left: placement.labelLeft, width: placement.labelWidth }}
      >
        <TrailText node={node} />
      </div>
    </li>
  );
}

function TrailDot({ node, compact }: Readonly<{ node: NodeModel; compact: boolean }>) {
  const size = `trail__dot--${node.kind}${compact ? " trail__dot--compact" : ""}`;
  if (node.kind === "week") return <WeekDot item={node.item} className={size} />;
  if (node.kind === "now") return <NowDot node={node} className={size} />;
  return <MilestoneDot milestone={node.milestone} className={size} />;
}

function WeekDot({ item, className }: Readonly<{ item: TrailWeek; className: string }>) {
  const t = useT();
  const navigate = useNavigate();
  const { week, number, range } = item;
  return (
    <button
      type="button"
      className={`trail__dot ${className}`}
      aria-label={`${t("weekNumber", { number })}, ${range}`}
      onClick={() => navigate(`/app/journey/weeks/${week.week_id}`)}
    >
      {number}
    </button>
  );
}

function NowDot({
  node,
  className,
}: Readonly<{ node: Extract<NodeModel, { kind: "now" }>; className: string }>) {
  const t = useT();
  const navigate = useNavigate();
  const avatar = useMyAvatar();
  const label = node.range === null ? t("youAreHere") : `${t("youAreHere")}, ${node.range}`;
  // The orb is the dot's own look (CSS). An animal stands in the dot as its poster, still.
  const animal = avatar === "orb";
  const classes = `trail__dot ${className}${animal ? "" : " trail__dot--animal"}`;
  const art = animal ? null : <Avatar kind={avatar} mode="still" />;
  if (node.week === null) {
    // The label beside the dot says the same, in text: the dot is decorative.
    return (
      <div aria-hidden="true" className={classes}>
        {art}
      </div>
    );
  }
  const weekId = node.week.week_id;
  return (
    <button
      type="button"
      className={classes}
      aria-label={label}
      onClick={() => navigate(`/app/journey/weeks/${weekId}`)}
    >
      {art}
    </button>
  );
}

function MilestoneDot({ milestone, className }: Readonly<{ milestone: Milestone; className: string }>) {
  return (
    <span aria-hidden="true" className={`trail__dot ${className}`}>
      {milestoneIcon(milestone.kind)}
    </span>
  );
}

function TrailText({ node }: Readonly<{ node: NodeModel }>) {
  if (node.kind === "week") return <WeekText item={node.item} />;
  if (node.kind === "now") return <NowText node={node} />;
  return <MilestoneText milestone={node.milestone} />;
}

function NowText({ node }: Readonly<{ node: Extract<NodeModel, { kind: "now" }> }>) {
  const t = useT();
  return (
    <>
      <span className="trail__title">{t("youAreHere")}</span>
      {node.range === null ? null : (
        <span className="trail__sub">{t("thisWeekDates", { dates: node.range })}</span>
      )}
      {node.week === null ? null : <WeekFeelings week={node.week} deleted={node.deleted} />}
    </>
  );
}

function MilestoneText({ milestone }: Readonly<{ milestone: Milestone }>) {
  const t = useT();
  const sub = milestoneSub(milestone, t);
  return (
    <>
      <span className="trail__title trail__title--milestone">{milestoneTitle(milestone, t)}</span>
      {sub === null ? null : <span className="trail__sub">{sub}</span>}
    </>
  );
}

function WeekText({ item }: Readonly<{ item: TrailWeek }>) {
  const t = useT();
  const { week, number, range, deleted } = item;
  return (
    <>
      <span className="trail__title">{t("weekNumber", { number })}</span>
      <span className="trail__sub">{range}</span>
      <WeekFeelings week={week} deleted={deleted} />
    </>
  );
}

/** A week's feelings as chips, on every week node, the orb included. A deleted week says so instead. */
function WeekFeelings({ week, deleted }: Readonly<{ week: JourneyWeek; deleted: boolean }>) {
  const t = useT();
  if (deleted) return <span className="trail__sub trail__sub--gone">{t("weekDeletedLabel")}</span>;
  return <FeelingChipList feelings={week.feelings ?? []} />;
}

function milestoneTitle(milestone: Milestone, t: Translate): string {
  switch (milestone.kind) {
    case "start":
      return t("milestoneStart");
    case "firstTalk":
      return t("milestoneFirstTalk");
    case "tenAnswers":
      return t("milestoneTenAnswers");
    case "task":
      return t("milestoneTask");
  }
}

function milestoneSub(milestone: Milestone, t: Translate): string | null {
  if (milestone.kind === "start") return t("milestoneStartSub");
  if (milestone.kind === "task") return `${milestone.task ?? ""} ✓`;
  return null;
}

function milestoneIcon(kind: Milestone["kind"]): string {
  switch (kind) {
    case "start":
      return "🌱";
    case "firstTalk":
      return "💬";
    case "tenAnswers":
      return "📝";
    case "task":
      return "🎯";
  }
}
