import { useState } from "react";
import { TimeWishGrid } from "./TimeWishGrid";
import {
  BRANCHES,
  ROOM_TYPES,
  changeDraftBranch,
} from "./wishModel";
import type { Branch, EquipmentOption, WishDraft, WishFieldErrors } from "./wishModel";

interface QuestionnaireEditorProps {
  draft: WishDraft;
  isNew: boolean;
  disabled: boolean;
  dirty: boolean;
  saveStatus: "idle" | "saving" | "saved" | "error";
  errors: WishFieldErrors;
  equipmentOptions: EquipmentOption[];
  onChange: (next: WishDraft) => void;
  onBranchDropped: (count: number) => void;
  onReset: () => void;
  onCancelCreate: () => void;
  onSave: () => void;
}

export function QuestionnaireEditor({
  draft,
  isNew,
  disabled,
  dirty,
  saveStatus,
  errors,
  equipmentOptions,
  onChange,
  onBranchDropped,
  onReset,
  onCancelCreate,
  onSave,
}: QuestionnaireEditorProps) {
  const saving = saveStatus === "saving";
  const [groupInput, setGroupInput] = useState("");

  function addGroup() {
    if (disabled) return;
    const value = groupInput.trim();
    if (!value) return;
    const key = value.toLocaleLowerCase("ru");
    const exists = draft.groups.some((group) => group.trim().toLocaleLowerCase("ru") === key);
    if (!exists) onChange({ ...draft, groups: [...draft.groups, value] });
    setGroupInput("");
  }

  function removeGroup(group: string) {
    if (disabled) return;
    onChange({ ...draft, groups: draft.groups.filter((item) => item !== group) });
  }

  function handleBranchChange(nextBranch: Branch) {
    const result = changeDraftBranch(draft, nextBranch);
    if (result.droppedMarks > 0) onBranchDropped(result.droppedMarks);
    onChange(result.draft);
  }

  function toggleEquipment(code: string) {
    if (disabled) return;
    const active = draft.equipment.includes(code);
    onChange({
      ...draft,
      equipment: active ? draft.equipment.filter((item) => item !== code) : [...draft.equipment, code],
    });
  }

  const statusTitle =
    saveStatus === "saving"
      ? "Сохраняем анкету"
      : saveStatus === "error"
        ? "Сохранение не удалось"
        : dirty
          ? "Есть несохранённые изменения"
          : saveStatus === "saved"
            ? "Анкета сохранена"
            : "Изменений нет";

  return (
    <div className="wish-form">
      <section className="wish-section wish-branch-section" aria-labelledby="wish-branch-title">
        <div className="wish-section-head">
          <div>
            <h3 id="wish-branch-title">Площадка преподавателя</h3>
            <p>Определяет число пар в сетке пожеланий и филиал аудитории.</p>
          </div>
        </div>
        <label className="teacher-field wish-branch-field" htmlFor="wish-branch">
          <span className="field-label">Площадка</span>
          <div className="select-wrap">
            <select
              id="wish-branch"
              value={draft.branch}
              disabled={disabled}
              onChange={(event) => handleBranchChange(event.target.value as Branch)}
            >
              {BRANCHES.map((branch) => (
                <option key={branch} value={branch}>
                  {branch}
                </option>
              ))}
            </select>
            <span className="select-chevron">⌄</span>
          </div>
        </label>
      </section>

      <section className="wish-section" aria-labelledby="wish-groups-title">
        <div className="wish-section-head">
          <div>
            <h3 id="wish-groups-title">Группы</h3>
            <p>Введите название группы и добавьте её в список.</p>
          </div>
        </div>

        {draft.groups.length > 0 && (
          <div className="wish-group-chips" aria-label="Выбранные группы">
            {draft.groups.map((group) => (
              <span key={group} className="wish-group-chip">
                {group}
                <button
                  type="button"
                  disabled={disabled}
                  aria-label={`Удалить группу ${group}`}
                  onClick={() => removeGroup(group)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="wish-group-add">
          <label className="visually-hidden" htmlFor="wish-group-input">
            Добавить группу
          </label>
          <input
            id="wish-group-input"
            className="wish-input"
            type="text"
            value={groupInput}
            disabled={disabled}
            placeholder="Например, МЕН-160409"
            onChange={(event) => setGroupInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                addGroup();
              }
            }}
          />
          <button
            type="button"
            className="ghost-button wish-group-add-button"
            disabled={disabled || !groupInput.trim()}
            onClick={addGroup}
          >
            Добавить
          </button>
        </div>
      </section>

      <TimeWishGrid
        draft={draft}
        disabled={disabled}
        cannotReasonError={errors.cannotReason}
        onChange={onChange}
      />

      <section className="wish-section" aria-labelledby="wish-room-title">
        <div className="wish-section-head">
          <div>
            <h3 id="wish-room-title">Аудитория</h3>
            <p>Пожелания к помещению, если они есть.</p>
          </div>
        </div>

        <div className="wish-field-grid">
          <label className="teacher-field" htmlFor="wish-fixed-room">
            <span className="field-label">Закреплённая аудитория</span>
            <input
              id="wish-fixed-room"
              className="wish-input"
              type="text"
              value={draft.fixedRoom}
              disabled={disabled}
              placeholder="Если вам всегда выделяют одну аудиторию, укажите ее"
              onChange={(event) => onChange({ ...draft, fixedRoom: event.target.value })}
            />
          </label>

          <label className="teacher-field" htmlFor="wish-room-type">
            <span className="field-label">Вид аудитории</span>
            <div className="select-wrap">
              <select
                id="wish-room-type"
                value={draft.roomType}
                disabled={disabled}
                onChange={(event) => onChange({ ...draft, roomType: event.target.value })}
              >
                {ROOM_TYPES.map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.label}
                  </option>
                ))}
              </select>
              <span className="select-chevron">⌄</span>
            </div>
          </label>

          <label className="teacher-field" htmlFor="wish-capacity">
            <span className="field-label">Минимальная вместимость</span>
            <input
              id="wish-capacity"
              className={errors.capacity ? "wish-input has-error" : "wish-input"}
              type="number"
              min={0}
              step={1}
              inputMode="numeric"
              value={draft.capacity}
              disabled={disabled}
              aria-invalid={errors.capacity ? "true" : undefined}
              aria-describedby={errors.capacity ? "wish-capacity-error" : undefined}
              placeholder="Например, 60"
              onChange={(event) => onChange({ ...draft, capacity: event.target.value })}
            />
            {errors.capacity && (
              <span className="field-error" id="wish-capacity-error" role="alert">
                {errors.capacity}
              </span>
            )}
          </label>
        </div>
      </section>

      <section className="wish-section" aria-labelledby="wish-equipment-title">
        <div className="wish-section-head">
          <div>
            <h3 id="wish-equipment-title">Оснащение</h3>
            <p>Отметьте всё, что необходимо в аудитории.</p>
          </div>
        </div>
        <div className="wish-equipment-grid" role="group" aria-labelledby="wish-equipment-title">
          {equipmentOptions.map((option) => {
            const checked = draft.equipment.includes(option.code);
            return (
              <label key={option.code} className={`wish-equipment-card ${checked ? "checked" : ""}`}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled}
                  onChange={() => toggleEquipment(option.code)}
                />
                <span>{option.label}</span>
              </label>
            );
          })}
        </div>
      </section>

      <section className="wish-section" aria-labelledby="wish-notes-title">
        <div className="wish-section-head">
          <div>
            <h3 id="wish-notes-title">Заметки</h3>
            <p>Текст для составителя расписания: он не участвует в расчёте, но виден составителю.</p>
          </div>
        </div>
        <label className="teacher-field" htmlFor="wish-notes">
          <span className="visually-hidden">Заметки для составителя</span>
          <textarea
            id="wish-notes"
            className="wish-input"
            rows={4}
            value={draft.notes}
            disabled={disabled}
            placeholder="Например: лекция читается потоку целиком, нужен доступ к демонстрационным опытам"
            onChange={(event) => onChange({ ...draft, notes: event.target.value })}
          />
        </label>
      </section>

      {isNew && (
        <div className="wish-saved-summary">
          Новая анкета для выбранной связки. После сохранения она появится в списке анкет преподавателя.
        </div>
      )}

      <div className="form-footer">
        <div className="readiness">
          <span className={`readiness-mark ${saveStatus === "saved" && !dirty ? "ready" : ""}`}>
            {saveStatus === "saved" && !dirty ? "✓" : "○"}
          </span>
          <span>
            <strong>{statusTitle}</strong>
          </span>
        </div>
        <div className="wish-actions">
          {isNew && (
            <button type="button" className="ghost-button" disabled={saving} onClick={onCancelCreate}>
              Отменить создание
            </button>
          )}
          <button
            type="button"
            className="ghost-button"
            disabled={disabled || !dirty}
            onClick={onReset}
          >
            Отменить изменения
          </button>
          <button type="button" className="primary-button" disabled={saving} onClick={onSave}>
            {saving ? (
              <>
                <span className="spinner" />
                Сохраняем…
              </>
            ) : (
              <>
                {isNew ? "Создать анкету" : "Сохранить анкету"} <span>→</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
