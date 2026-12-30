import { Fragment } from "react";
import type { BoardSlotSelection, SolverLesson } from "../types";
import {
  SLOT_INDEXES,
  SLOT_TIMES_SHEET,
  courseColor,
  courseLabel,
  displayRoom,
  displayTeacher,
  groupSizeHint,
  lessonTypeLabel,
  lessonsForGroupSlot,
  slotRange,
  weeksRangeLabel,
} from "./model";

interface ScheduleGridProps {
  lessons: SolverLesson[];
  sizeSource: SolverLesson[];
  groups: string[];
  days: string[];
  selectedSlot?: BoardSlotSelection | null;
  highlightGroups?: string[];
  onSelectSlot?: (selection: BoardSlotSelection) => void;
}

function LessonBlock({ lesson, continuation }: { lesson: SolverLesson; continuation: boolean }) {
  const weeks = weeksRangeLabel(lesson);
  const team = Number(lesson.subgroup_count || 1) > 1 ? `команда ${lesson.subgroup_index}` : "";
  return (
    <div className="k48-lesson-text">
      <strong>{continuation ? `↳ ${courseLabel(lesson)}` : courseLabel(lesson)}</strong>
      {!continuation && <span>{lessonTypeLabel(lesson)}</span>}
      {!continuation && displayTeacher(lesson) !== "закреплено заранее" && <span>{displayTeacher(lesson)}</span>}
      {team && <span>{team}</span>}
      {weeks && <span>{weeks}</span>}
      {lesson.is_preassigned && <span>закреплено</span>}
    </div>
  );
}

export function ScheduleGrid({
  lessons,
  sizeSource,
  groups,
  days,
  selectedSlot,
  highlightGroups = [],
  onSelectSlot,
}: ScheduleGridProps) {
  if (!groups.length) {
    return <div className="k48-empty">Нет групп для выбранных фильтров.</div>;
  }

  return (
    <table className="k48-grid">
      <thead>
        <tr>
          <th className="k48-day" rowSpan={2}>День</th>
          <th className="k48-time" rowSpan={2}>Время</th>
          {groups.map((group) => (
            <Fragment key={group}>
              <th className="k48-group">{group}</th>
              <th className="k48-room-head">Ауд.</th>
            </Fragment>
          ))}
        </tr>
        <tr>
          {groups.map((group) => (
            <Fragment key={`${group}-size`}>
              <th className="k48-size">{groupSizeHint(sizeSource, group)}</th>
              <th className="k48-size" />
            </Fragment>
          ))}
        </tr>
      </thead>
      <tbody>
        {days.map((day) => {
          const slotPlans = SLOT_INDEXES.map((slot) => {
            const byGroup = Object.fromEntries(
              groups.map((group) => [group, lessonsForGroupSlot(lessons, group, day, slot)]),
            ) as Record<string, SolverLesson[]>;
            const extra = Math.max(1, ...groups.map((group) => byGroup[group].length));
            return { slot, byGroup, extra };
          });
          const dayRowSpan = slotPlans.reduce((total, plan) => total + plan.extra, 0);
          let dayRendered = false;

          return slotPlans.flatMap((plan) =>
            Array.from({ length: plan.extra }, (_, extraIndex) => {
              const cells = [];
              if (!dayRendered) {
                cells.push(
                  <th className="k48-day" key={`${day}-label`} rowSpan={dayRowSpan}>
                    {day}
                  </th>,
                );
                dayRendered = true;
              }
              if (extraIndex === 0) {
                cells.push(
                  <th className="k48-time" key={`${day}-${plan.slot}-time`} rowSpan={plan.extra}>
                    {SLOT_TIMES_SHEET[plan.slot]}
                  </th>,
                );
              }

              for (const group of groups) {
                const lesson = plan.byGroup[group][extraIndex];
                const continuation = Boolean(lesson && slotRange(lesson).start < plan.slot);
                const fill = lesson ? courseColor(lesson) : undefined;
                const selected = selectedSlot?.day === day && selectedSlot.slot === plan.slot && selectedSlot.group_id === group;
                const highlighted = highlightGroups.includes(group);
                const className = [
                  "k48-lesson",
                  lesson ? "filled" : "",
                  onSelectSlot ? "selectable" : "",
                  selected ? "selected" : "",
                  highlighted ? "target-group" : "",
                ].filter(Boolean).join(" ");
                cells.push(
                  <td
                    className={className}
                    key={`${day}-${plan.slot}-${extraIndex}-${group}-lesson`}
                    style={fill ? { background: fill } : undefined}
                  >
                    {onSelectSlot ? (
                      <button
                        type="button"
                        className="k48-slot-button"
                        aria-label={`Выбрать слот ${day}, пара ${plan.slot}, группа ${group}`}
                        onClick={() => onSelectSlot({ day, slot: plan.slot, group_id: group })}
                      >
                        {lesson ? <LessonBlock lesson={lesson} continuation={continuation} /> : <span className="k48-slot-hint">Выбрать</span>}
                      </button>
                    ) : lesson ? <LessonBlock lesson={lesson} continuation={continuation} /> : null}
                  </td>,
                );
                cells.push(
                  <td
                    className={`k48-room ${lesson ? "filled" : ""} ${selected ? "selected" : ""}`}
                    key={`${day}-${plan.slot}-${extraIndex}-${group}-room`}
                    style={fill ? { background: fill } : undefined}
                    onClick={onSelectSlot ? () => onSelectSlot({ day, slot: plan.slot, group_id: group }) : undefined}
                  >
                    {lesson ? displayRoom(lesson.room_id) : ""}
                  </td>,
                );
              }

              return (
                <tr key={`${day}-${plan.slot}-${extraIndex}`}>
                  {cells}
                </tr>
              );
            }),
          );
        })}
      </tbody>
    </table>
  );
}
