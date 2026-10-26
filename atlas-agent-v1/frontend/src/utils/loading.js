// What the app is loading right now, for the progress bar under the top bar (useLoading): every backend call made
// through api/client.js is tracked here with a short label ("map", "incident log"...). Polls are not tracked.
let tasks = [];
const listeners = new Set();
let next = 0;

const emit = () => listeners.forEach(fn => fn(tasks));

export function track(label, promise) {
  if (!label) return promise;
  const task = { id: ++next, label, started: Date.now() };
  tasks = [...tasks, task];
  emit();
  const done = () => { tasks = tasks.filter(t => t !== task); emit(); };
  promise.then(done, done);
  return promise;
}

export function subscribe(fn) {
  listeners.add(fn);
  fn(tasks);
  return () => listeners.delete(fn);
}
