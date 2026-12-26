import { setDing, useDingSetting } from "./ding";

export function DingSwitch({ className }: { className?: string | undefined }) {
  const on = useDingSetting();
  const label = "Ding when it is my turn";
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      title={`${label}: ${on ? "on" : "off"}`}
      className={`quiet ${className}`}
      onClick={() => setDing(!on)}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z" />
        <path d="M10 20.5a2.2 2.2 0 0 0 4 0" />
        {!on && <path d="M4 3l16 18" />}
      </svg>
    </button>
  );
}
