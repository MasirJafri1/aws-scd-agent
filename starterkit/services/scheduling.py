"""Deterministic OR-Tools CP-SAT constraint scheduler with independent verification."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from starterkit.schemas.common import TaskContract, TimeInterval, ensure_utc


class ScheduleInputError(ValueError):
    """Raised when scheduler inputs are structurally invalid (e.g., cycles, bad horizon)."""


@dataclass(frozen=True)
class ScheduledBlock:
    task_id: str
    title: str
    start: datetime
    end: datetime
    is_fixed: bool
    priority: int


@dataclass(frozen=True)
class UnscheduledTask:
    task_id: str
    title: str
    reason: str


@dataclass
class ScheduleResult:
    status: str  # optimal | feasible | infeasible | timeout | unknown
    solver_status: str
    scheduled: list[ScheduledBlock] = field(default_factory=list)
    unscheduled: list[UnscheduledTask] = field(default_factory=list)
    skipped_completed: list[str] = field(default_factory=list)
    solve_time_ms: float = 0.0


def _detect_dependency_cycle(tasks: list[TaskContract]) -> list[str] | None:
    by_id = {t.id: t for t in tasks}
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(tid: str, path: list[str]) -> list[str] | None:
        state[tid] = 1
        task = by_id.get(tid)
        if task:
            for dep in task.dependencies:
                if dep not in by_id:
                    continue
                if state.get(dep, 0) == 1:
                    return [*path, dep]
                if state.get(dep, 0) == 0:
                    cyc = dfs(dep, [*path, dep])
                    if cyc:
                        return cyc
        state[tid] = 2
        return None

    for t in tasks:
        if state.get(t.id, 0) == 0:
            cyc = dfs(t.id, [t.id])
            if cyc:
                return cyc
    return None


def verify_schedule_result(
    result: ScheduleResult,
    tasks_by_id: dict[str, TaskContract],
) -> None:
    """Independently verify no overlaps, fixed blocks unchanged, deadlines & deps respected."""
    blocks = sorted(result.scheduled, key=lambda b: (b.start, b.end))
    for i in range(len(blocks) - 1):
        if blocks[i].end > blocks[i + 1].start:
            raise AssertionError(
                f"Schedule overlap detected: '{blocks[i].title}' ends {blocks[i].end} "
                f"> '{blocks[i + 1].title}' starts {blocks[i + 1].start}."
            )

    scheduled_map = {b.task_id: b for b in blocks}
    for block in blocks:
        task = tasks_by_id.get(block.task_id)
        if not task:
            continue
        if task.fixed_start is not None and task.fixed_end is not None:
            if block.start != task.fixed_start or block.end != task.fixed_end:
                raise AssertionError(f"Fixed task '{task.title}' was moved.")
        if task.deadline is not None and block.end > task.deadline:
            raise AssertionError(
                f"Task '{task.title}' ends {block.end} after deadline {task.deadline}."
            )
        for dep_id in task.dependencies:
            dep_task = tasks_by_id.get(dep_id)
            if dep_task and dep_task.completed:
                continue
            dep_block = scheduled_map.get(dep_id)
            if dep_block is None:
                raise AssertionError(
                    f"Task '{task.title}' scheduled without dependency '{dep_id}'."
                )
            if dep_block.end > block.start:
                raise AssertionError(
                    f"Task '{task.title}' starts before dependency '{dep_block.title}' finishes."
                )


def schedule_tasks(
    tasks: list[TaskContract],
    horizon_start: datetime,
    horizon_end: datetime,
    working_windows: list[TimeInterval] | None = None,
    breaks: list[TimeInterval] | None = None,
    previous_starts: dict[str, datetime] | None = None,
    max_solve_seconds: float = 3.0,
) -> ScheduleResult:
    """Solve constraint schedule with OR-Tools CP-SAT using integer minute slots."""
    h_start = ensure_utc(horizon_start)
    h_end = ensure_utc(horizon_end)
    assert h_start is not None and h_end is not None
    if h_end <= h_start:
        raise ScheduleInputError("horizon_end must be after horizon_start.")
    if max_solve_seconds <= 0:
        raise ScheduleInputError("max_solve_seconds must be positive.")

    horizon_mins = int((h_end - h_start).total_seconds() // 60)
    if horizon_mins <= 0:
        raise ScheduleInputError("Scheduling horizon must be at least 1 minute.")

    cycle = _detect_dependency_cycle(tasks)
    if cycle:
        raise ScheduleInputError(f"Dependency cycle detected: {' -> '.join(cycle)}")

    active_tasks = [t for t in tasks if not t.completed]
    completed_ids = [t.id for t in tasks if t.completed]
    tasks_by_id = {t.id: t for t in tasks}

    fixed_tasks = [t for t in active_tasks if t.fixed_start is not None and t.fixed_end is not None]
    flex_tasks = [t for t in active_tasks if t.fixed_start is None]

    # Check fixed-vs-fixed overlaps up front (fixed events cannot move)
    fixed_sorted = sorted(fixed_tasks, key=lambda t: t.fixed_start or h_start)
    for i in range(len(fixed_sorted) - 1):
        a, b = fixed_sorted[i], fixed_sorted[i + 1]
        assert a.fixed_end is not None and b.fixed_start is not None
        if a.fixed_end > b.fixed_start:
            return ScheduleResult(
                status="infeasible",
                solver_status="FIXED_EVENT_CONFLICT",
                unscheduled=[
                    UnscheduledTask(
                        task_id=t.id,
                        title=t.title,
                        reason=f"Fixed event conflict between '{a.title}' and '{b.title}'.",
                    )
                    for t in active_tasks
                ],
                skipped_completed=completed_ids,
            )

    def to_min(dt: datetime) -> int:
        u = ensure_utc(dt)
        assert u is not None
        return int((u - h_start).total_seconds() // 60)

    model = cp_model.CpModel()
    all_intervals: list[cp_model.IntervalVar] = []

    # Add breaks as fixed blocked intervals
    for idx, brk in enumerate(breaks or []):
        b_s = max(0, to_min(brk.start))
        b_e = min(horizon_mins, to_min(brk.end))
        if b_e > b_s:
            all_intervals.append(model.NewFixedSizeIntervalVar(b_s, b_e - b_s, f"break_{idx}"))

    scheduled_fixed: list[ScheduledBlock] = []
    unscheduled: list[UnscheduledTask] = []
    fixed_ends_min: dict[str, int] = {}

    for t in fixed_tasks:
        assert t.fixed_start is not None and t.fixed_end is not None
        s_m = to_min(t.fixed_start)
        e_m = to_min(t.fixed_end)
        if s_m < 0 or e_m > horizon_mins:
            unscheduled.append(
                UnscheduledTask(
                    task_id=t.id,
                    title=t.title,
                    reason="Fixed commitment lies outside scheduling horizon.",
                )
            )
            continue
        all_intervals.append(model.NewFixedSizeIntervalVar(s_m, e_m - s_m, f"fixed_{t.id}"))
        fixed_ends_min[t.id] = e_m
        scheduled_fixed.append(
            ScheduledBlock(
                task_id=t.id,
                title=t.title,
                start=t.fixed_start,
                end=t.fixed_end,
                is_fixed=True,
                priority=t.priority,
            )
        )

    # Allowed working windows for flexible tasks
    win_ranges: list[tuple[int, int]] = []
    if working_windows:
        for w in working_windows:
            ws = max(0, to_min(w.start))
            we = min(horizon_mins, to_min(w.end))
            if we > ws:
                win_ranges.append((ws, we))
    else:
        win_ranges = [(0, horizon_mins)]

    flex_vars: dict[
        str, tuple[TaskContract, cp_model.IntVar, cp_model.IntVar, cp_model.IntVar]
    ] = {}
    objective_terms: list[cp_model.LinearExpr] = []

    for idx, t in enumerate(flex_tasks):
        dur = t.duration_minutes
        if dur <= 0:
            unscheduled.append(
                UnscheduledTask(task_id=t.id, title=t.title, reason="Zero-duration task skipped.")
            )
            continue
        if dur > horizon_mins or not win_ranges:
            unscheduled.append(
                UnscheduledTask(
                    task_id=t.id,
                    title=t.title,
                    reason="Duration exceeds available working windows.",
                )
            )
            continue

        max_end = horizon_mins
        if t.deadline is not None:
            dl_min = to_min(t.deadline)
            if dl_min < dur:
                unscheduled.append(
                    UnscheduledTask(
                        task_id=t.id,
                        title=t.title,
                        reason="Deadline is earlier than required task duration.",
                    )
                )
                continue
            max_end = min(max_end, dl_min)

        present = model.NewBoolVar(f"present_{t.id}")
        start_v = model.NewIntVar(0, max(0, max_end - dur), f"start_{t.id}")
        end_v = model.NewIntVar(dur, max_end, f"end_{t.id}")
        interval_v = model.NewOptionalIntervalVar(
            start_v, dur, end_v, present, f"flex_{t.id}"
        )
        all_intervals.append(interval_v)
        flex_vars[t.id] = (t, present, start_v, end_v)

        # Restrict to working windows if present
        if len(win_ranges) == 1:
            ws, we = win_ranges[0]
            model.Add(start_v >= ws).OnlyEnforceIf(present)
            model.Add(end_v <= we).OnlyEnforceIf(present)
        else:
            win_bools = []
            for w_idx, (ws, we) in enumerate(win_ranges):
                wb = model.NewBoolVar(f"win_{t.id}_{w_idx}")
                model.Add(start_v >= ws).OnlyEnforceIf(wb)
                model.Add(end_v <= we).OnlyEnforceIf(wb)
                win_bools.append(wb)
            model.Add(sum(win_bools) == present)

        # Objective: maximize weighted completion, then minimize start time & disruption
        weight = (6 - t.priority) * 100_000 + (0 if t.optional else 50_000)
        objective_terms.append(present * weight)
        # Small tie-breaker favoring earlier completion + deterministic order
        objective_terms.append(-start_v * 10 - present * idx)

        if previous_starts and t.id in previous_starts:
            prev_m = max(0, min(horizon_mins, to_min(previous_starts[t.id])))
            diff = model.NewIntVar(0, horizon_mins, f"disrupt_{t.id}")
            model.Add(diff >= start_v - prev_m).OnlyEnforceIf(present)
            model.Add(diff >= prev_m - start_v).OnlyEnforceIf(present)
            objective_terms.append(-diff * 50)

    # Dependencies
    for _tid, (t, present, start_v, _end_v) in flex_vars.items():
        for dep_id in t.dependencies:
            dep_task = tasks_by_id.get(dep_id)
            if dep_task and dep_task.completed:
                continue
            if dep_id in fixed_ends_min:
                model.Add(start_v >= fixed_ends_min[dep_id]).OnlyEnforceIf(present)
            elif dep_id in flex_vars:
                _, dep_present, _, dep_end = flex_vars[dep_id]
                model.AddImplication(present, dep_present)
                model.Add(start_v >= dep_end).OnlyEnforceIf([present, dep_present])
            else:
                # Dependency could not be scheduled at all
                model.Add(present == 0)

    if all_intervals:
        model.AddNoOverlap(all_intervals)

    if objective_terms:
        model.Maximize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_solve_seconds
    solver.parameters.num_search_workers = 1  # deterministic tie-breaking

    status_code = solver.Solve(model)
    status_name = solver.StatusName(status_code)
    solve_ms = round(solver.WallTime() * 1000.0, 2)

    if status_code == cp_model.OPTIMAL:
        norm_status = "optimal"
    elif status_code == cp_model.FEASIBLE:
        norm_status = "feasible"
    elif status_code == cp_model.INFEASIBLE:
        norm_status = "infeasible"
    else:
        # UNKNOWN can indicate solver timeout before finding a solution
        norm_status = "timeout" if solver.WallTime() >= max_solve_seconds * 0.9 else "unknown"

    scheduled_blocks = list(scheduled_fixed)
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for tid, (t, present, start_v, end_v) in flex_vars.items():
            if solver.Value(present) == 1:
                s_dt = h_start + timedelta(minutes=solver.Value(start_v))
                e_dt = h_start + timedelta(minutes=solver.Value(end_v))
                scheduled_blocks.append(
                    ScheduledBlock(
                        task_id=tid,
                        title=t.title,
                        start=s_dt,
                        end=e_dt,
                        is_fixed=False,
                        priority=t.priority,
                    )
                )
            else:
                unscheduled.append(
                    UnscheduledTask(
                        task_id=tid,
                        title=t.title,
                        reason="Insufficient capacity within working windows or before deadline.",
                    )
                )
    else:
        for tid, (t, _p, _s, _e) in flex_vars.items():
            unscheduled.append(
                UnscheduledTask(
                    task_id=tid,
                    title=t.title,
                    reason=f"Solver did not find feasible assignment ({status_name}).",
                )
            )

    scheduled_blocks.sort(key=lambda b: (b.start, b.end, b.task_id))
    result = ScheduleResult(
        status=norm_status,
        solver_status=status_name,
        scheduled=scheduled_blocks,
        unscheduled=unscheduled,
        skipped_completed=completed_ids,
        solve_time_ms=solve_ms,
    )
    verify_schedule_result(result, tasks_by_id)
    return result
