/** The background tasks. A laptop shows all of them on the right, a phone only the most urgent one. */
import { TaskCard } from "./TaskCard";
import type { Task } from "./types";

type Props = {
  tasks: Task[];
  onDecide: (task: Task, yes: boolean) => void;
};

const URGENCY = { waiting: 0, running: 1, done: 2, failed: 2, cancelled: 2 };

export function TaskList({ tasks, onDecide }: Props) {
  if (!tasks.length) return null;
  const urgentFirst = tasks.toSorted(
    (a, b) => URGENCY[a.state] - URGENCY[b.state],
  );

  return (
    <ul
      aria-label="Tasks"
      className="fixed inset-x-0 top-18 z-20 mx-auto flex max-h-[60dvh] max-w-md flex-col gap-3 overflow-y-auto px-4 pt-1 pb-6 lg:right-4 lg:left-auto lg:mx-0 lg:max-h-[calc(100dvh-5rem)] lg:w-88"
    >
      {urgentFirst.map((task) => (
        <li key={task.id} className="max-lg:not-first:hidden">
          <TaskCard
            key={task.approval?.id}
            task={task}
            onDecide={(yes) => onDecide(task, yes)}
          />
        </li>
      ))}
    </ul>
  );
}
