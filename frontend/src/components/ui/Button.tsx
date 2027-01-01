import React from "react";

type ButtonVariant = "primary" | "accent" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className = "",
  children,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: "sm" | "md";
  loading?: boolean;
}) {
  const variantStyles: Record<ButtonVariant, string> = {
    primary: "bg-[var(--action-bg)] text-[var(--action-ink)] hover:bg-[var(--action-hover)]",
    accent: "bg-[var(--accent-btn)] text-white hover:opacity-90",
    secondary:
      "border border-[var(--line-strong)] bg-[var(--card)] text-[var(--ink)] hover:bg-[var(--card-muted)]",
    ghost: "bg-transparent text-[var(--ink-2)] hover:bg-[var(--card-muted)] hover:text-[var(--ink)]",
    danger: "bg-[var(--crimson-btn)] text-white hover:opacity-90",
  };
  const sizeStyles = size === "sm" ? "px-3 py-1.5 text-[13px]" : "px-4 py-2 text-[14px]";

  return (
    <button
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-full font-semibold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 ${variantStyles[variant]} ${sizeStyles} ${className}`}
      {...rest}
    >
      {loading && (
        <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
      )}
      {children}
    </button>
  );
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Array<{ value: T; label: string }>;
  value: T;
  onChange: (val: T) => void;
}) {
  return (
    <div className="inline-flex rounded-full border border-[var(--line)] bg-[var(--card-muted)] p-1">
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            className={`rounded-full px-3 py-1 text-[13px] font-semibold transition ${
              active
                ? "bg-[var(--action-bg)] text-[var(--action-ink)] shadow-[var(--shadow-card)]"
                : "text-[var(--ink-2)] hover:text-[var(--ink)]"
            }`}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
