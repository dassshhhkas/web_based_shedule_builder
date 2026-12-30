import type { CatalogResponse } from "../types";
import type { WishDraft } from "./api";
import { displayLessonType, displaySource, formatTimestamp } from "./model";
import "./WishForm.css";

const days = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота"];
const marks = ["можно", "нежелательно", "нельзя"];
const symbols = ["✓", "−", "×"];
const roomLabels: Record<string, string> = {
  м: "Мультимедийная", к: "Компьютерная", лаб: "Лабораторная", "без разницы": "Без разницы",
};
const equipmentLabels: Record<string, string> = {
  board: "Любая доска", whiteboard: "Маркерная доска", chalkboard: "Меловая доска",
  multimedia_board: "Мультимедиа доска", blinds: "Жалюзи", screen: "Экран",
  acoustic_system: "Акустическая система",
};
function labelFor(item: string) {
  return equipmentLabels[item] ?? item;
}

interface Props {
  value: WishDraft;
  catalog: CatalogResponse;
  saving: boolean;
  dirty: boolean;
  notice: { kind: string; text: string } | null;
  onChange: (value: WishDraft) => void;
  onSave: (value: WishDraft) => void;
}

export function WishForm({ value, catalog, saving, dirty, notice, onChange, onSave }: Props) {
  const branch = value.branch || "Тургенева";
  const pairs = Array.from({ length: branch === "Куйбышева" ? 6 : 7 }, (_, i) => i + 1);
  const equipment = [...new Set([...catalog.equipment_options, ...value.equipment].map(labelFor))];
  const noReason = !value.cannot_reason?.trim();
  const blocked = days.some(day => pairs.some(pair => value.grid[day]?.[pair] === "нельзя"));
  const change = (patch: Partial<WishDraft>) => onChange({ ...value, ...patch });

  function submit() {
    // Match server normalization in demo mode and discard hidden seventh pairs only on save.
    const grid: WishDraft["grid"] = {};
    for (const day of days) {
      grid[day] = {};
      for (const pair of pairs) {
        const mark = value.grid[day]?.[pair] || "можно";
        grid[day][pair] = noReason && mark === "нельзя" ? "нежелательно" : mark;
      }
    }
    onSave({ ...value, branch, grid, groups: value.groups.map(g => g.trim()).filter(Boolean) });
  }

  return (
    <form className="teacher-questionnaire-card wish-form" aria-label="Анкета преподавателя"
      onSubmit={event => { event.preventDefault(); submit(); }}>
      <div className="teacher-card-head">
        <div>
          <h2>{value.discipline}</h2>
          <p>{value.teacher} · {displayLessonType(value.lesson_type)}</p>
        </div>
        <span className="teacher-status-badge">{value.id ? displaySource(value.source || "") : "Новая анкета"}</span>
      </div>
      <fieldset disabled={saving}>
        <div className="wish-fields">
          <label>Филиал
            <select value={branch} onChange={e => change({ branch: e.target.value })}>
              <option>Тургенева</option><option>Куйбышева</option>
            </select>
          </label>
          <label>Группы через запятую
            <input value={value.groups.join(",")} placeholder="МЕН-160409, МЕН-160410"
              onChange={e => change({ groups: e.target.value.split(",") })} />
          </label>
        </div>
        <h3>Пожелания по времени</h3>
        <p>Нажимайте на ячейку, чтобы сменить отметку.</p>
        <div className="wish-legend">
          {marks.map((mark, i) => <span key={mark}><b data-mark={i}>{symbols[i]}</b>{mark}</span>)}
        </div>
        <table aria-label="Пожелания по времени">
          <thead><tr><th>Пара</th>{["Пн","Вт","Ср","Чт","Пт","Сб"].map(day =>
            <th key={day} scope="col">{day}</th>)}</tr></thead>
          <tbody>{pairs.map(pair => (
            <tr key={pair}>
              <th scope="row">{pair}</th>
              {days.map(day => {
                const index = Math.max(0, marks.indexOf(value.grid[day]?.[pair]));
                const title = `${day}, ${pair} пара, ${marks[index]}`;
                return <td key={day}>
                  <button type="button" aria-label={title} title={title} data-mark={index}
                    onClick={() => change({ grid: {
                      ...value.grid,
                      [day]: { ...value.grid[day], [pair]: marks[(index + 1) % marks.length] },
                    } })}>{symbols[index]}</button>
                </td>;
              })}
            </tr>
          ))}</tbody>
        </table>
        {pairs.length === 6 && days.some(day => ["нельзя", "нежелательно"].includes(value.grid[day]?.[7])) &&
          <p className="wish-warning">На Куйбышева шесть пар. При сохранении отметки седьмой пары удалятся.</p>}
        <label>Причина запрета времени
          <input value={value.cannot_reason ?? ""} placeholder="Например, занятие в другом корпусе"
            onChange={e => change({ cannot_reason: e.target.value })} />
        </label>
        {noReason && blocked && <p role="status" className="wish-warning">
          Без причины отметки «нельзя» сохранятся как «нежелательно».
        </p>}
        <h3>Аудитория</h3>
        <div className="wish-fields">
          <label>Корпус
            <select value={value.room_campus || "Без разницы"} onChange={e => change({ room_campus: e.target.value })}>
              <option>Без разницы</option><option>Тургенева 4</option><option>Куйбышева 48</option>
            </select>
          </label>
          <label>Номер аудитории
            <input placeholder="Например, 304" value={value.fixed_room ?? ""}
              onChange={e => change({ fixed_room: e.target.value || null })} />
          </label>
          <label>Тип аудитории
            <select value={value.room_type ?? ""} onChange={e => change({ room_type: e.target.value || null })}>
              <option value="">Не указан</option>
              {catalog.room_types.map(type => <option key={type} value={type}>{roomLabels[type] ?? type}</option>)}
            </select>
          </label>
          <label>Вместимость, мест
            <input type="number" min="0" step="1" value={value.capacity ?? ""}
              onChange={e => change({ capacity: e.target.value === "" ? null : Number(e.target.value) })} />
          </label>
        </div>
        <h3>Оснащение</h3>
        <div className="wish-equipment">
          {equipment.map(label => {
            const checked = value.equipment.some(item => labelFor(item) === label);
            return <label key={label}>
              <input type="checkbox" checked={checked} onChange={() => change({
                equipment: checked ? value.equipment.filter(item => labelFor(item) !== label) : [...value.equipment, label],
              })} />{label}
            </label>;
          })}
        </div>
        <label>Заметки для составителя
          <textarea rows={3} value={value.notes ?? ""} onChange={e => change({ notes: e.target.value })} />
        </label>
      </fieldset>
      {notice && <div className={`notice ${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
        {notice.text}
      </div>}
      <div className="form-footer">
        <small>{dirty ? "Есть несохранённые изменения" : value.id ? `Сохранено ${formatTimestamp(value.updated_at)}` : "Анкета ещё не сохранена"}</small>
        <button type="submit" className="primary-button" disabled={saving}>
          {saving ? "Сохраняем…" : "Сохранить анкету"}
        </button>
      </div>
    </form>
  );
}
