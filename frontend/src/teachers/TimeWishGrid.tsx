import { DAYS, SLOT_META, SLOT_STATUSES, countBlockedSlots, cycleSlotStatus, displayDay, pairsForBranch } from "./wishModel";
import type { SlotStatus, WishDraft } from "./wishModel";

interface TimeWishGridProps {
  draft: WishDraft;
  disabled: boolean;
  cannotReasonError?: string;
  onChange: (next: WishDraft) => void;
}

export function TimeWishGrid({ draft, disabled, cannotReasonError, onChange }: TimeWishGridProps) {
  const pairs = pairsForBranch(draft.branch);
  const blockedCount = countBlockedSlots(draft);

  function setSlot(day: string, pair: number, status: SlotStatus) {
    if (disabled) return;
    const nextGrid: WishDraft["grid"] = {};
    for (const dayName of DAYS) {
      nextGrid[dayName] = { ...(draft.grid[dayName] ?? {}) };
    }
    nextGrid[day][String(pair)] = status;
    onChange({ ...draft, grid: nextGrid });
  }

  return (
    <section className="wish-section" aria-labelledby="wish-time-title">
      <div className="wish-section-head">
        <div>
          <h3 id="wish-time-title">Пожелания по времени</h3>
          <p>
            Нажимайте на ячейку, чтобы переключить статус.
          </p>
        </div>
      </div>

      <div className="wish-legend" aria-label="Обозначения статусов">
        {SLOT_STATUSES.map((status) => (
          <span key={status} className={`wish-legend-item slot-${status}`}>
            <i aria-hidden="true">{SLOT_META[status].symbol}</i>
            {SLOT_META[status].label}
          </span>
        ))}
      </div>

      <div className="wish-grid-scroll">
        <table className="wish-grid">
          <thead>
            <tr>
              <th scope="col">День</th>
              {pairs.map((pair) => (
                <th key={pair} scope="col">
                  {pair} пара
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {DAYS.map((day) => (
              <tr key={day}>
                <th scope="row">{displayDay(day)}</th>
                {pairs.map((pair) => {
                  const status = draft.grid[day]?.[String(pair)] ?? "можно";
                  const nextStatus = cycleSlotStatus(status);
                  const meta = SLOT_META[status];
                  return (
                    <td key={pair}>
                      <button
                        type="button"
                        className={`wish-slot slot-${status}`}
                        disabled={disabled}
                        aria-label={`${displayDay(day)}, ${pair} пара: ${meta.label}. Нажмите, чтобы переключить на «${SLOT_META[nextStatus].label}»`}
                        title={`${meta.label}. Следующий статус: ${SLOT_META[nextStatus].label}`}
                        onClick={() => setSlot(day, pair, nextStatus)}
                      >
                        <span aria-hidden="true">{meta.symbol}</span>
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {blockedCount > 0 && (
        <label className="teacher-field wish-reason-field" htmlFor="wish-cannot-reason">
          <span className="field-label">
            Причина запрета времени
            <span className="asterisk"> *</span>
          </span>
          <textarea
            id="wish-cannot-reason"
            className={cannotReasonError ? "wish-input has-error" : "wish-input"}
            rows={3}
            value={draft.cannotReason}
            disabled={disabled}
            aria-invalid={cannotReasonError ? "true" : undefined}
            aria-describedby={cannotReasonError ? "wish-cannot-reason-error" : "wish-cannot-reason-help"}
            onChange={(event) => onChange({ ...draft, cannotReason: event.target.value })}
            placeholder="Например: по понедельникам участвую в заседании кафедры"
          />
          {cannotReasonError ? (
            <span className="field-error" id="wish-cannot-reason-error" role="alert">
              {cannotReasonError}
            </span>
          ) : (
            <span className="field-help" id="wish-cannot-reason-help">
              Отмечено слотов «Не могу»: {blockedCount}. Без причины сервер заменит их на «Нежелательно».
            </span>
          )}
        </label>
      )}
    </section>
  );
}
