/** Primitives du design system Orphée. */
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

import * as Label from "@radix-ui/react-label";

type ButtonVariant = "primary" | "ghost" | "danger";

const buttonStyles: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-bg font-medium hover:bg-accent-bright active:translate-y-px " +
    "disabled:opacity-40 disabled:hover:bg-accent",
  ghost:
    "border border-line text-ink hover:border-line-strong hover:bg-raised " +
    "disabled:opacity-40",
  danger: "border border-danger/40 text-danger hover:bg-danger/10",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm
        transition-colors ${buttonStyles[variant]} ${className}`}
    />
  );
}

export function TextField({
  label,
  id,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; id: string }) {
  return (
    <div className="space-y-1.5">
      <Label.Root htmlFor={id} className="text-[0.8rem] font-medium text-muted">
        {label}
      </Label.Root>
      <input
        id={id}
        {...props}
        className="w-full rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink
          placeholder:text-faint focus:border-accent-dim"
      />
    </div>
  );
}

export function Card({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div className={`rounded-xl border border-line bg-surface ${className}`}>{children}</div>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <h2 className="font-display text-lg text-ink" style={{ fontWeight: 520 }}>
      {children}
    </h2>
  );
}

/** Un « la » qui s'accorde : trois barres animées, façon vumètre. */
export function TuningSpinner({ label = "Chargement…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 text-muted" role="status" aria-label={label}>
      <span className="flex h-4 items-end gap-[3px]">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="w-[3px] animate-pulse rounded-full bg-accent"
            style={{ height: `${8 + i * 4}px`, animationDelay: `${i * 150}ms` }}
          />
        ))}
      </span>
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="staff-backdrop rounded-xl border border-dashed border-line px-8 py-12 text-center">
      <p className="font-display text-lg text-muted" style={{ fontWeight: 480 }}>
        {title}
      </p>
      {children && <div className="mt-3 text-sm text-faint">{children}</div>}
    </div>
  );
}
