import boardWeek1 from "../mocks/boardWeek1.json";
import type { ApiResult, BoardMockResult, BoardViewModel } from "../types";
import { collectLessons, filterOptions } from "./model";

const mockBoard = boardWeek1 as BoardMockResult;

export async function getBoardMock(): Promise<ApiResult<BoardViewModel>> {
  const lessons = collectLessons(mockBoard.schedule, mockBoard.reserved_events);
  return {
    source: "mock",
    data: {
      run_id: mockBoard.run_id,
      semester_id: mockBoard.semester_id,
      status: mockBoard.status,
      lessons,
      unplaced: mockBoard.unplaced,
      filters: filterOptions(lessons),
      meta: mockBoard.meta,
    },
  };
}
