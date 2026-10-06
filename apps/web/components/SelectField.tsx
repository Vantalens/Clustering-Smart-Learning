"use client";

import { Children, isValidElement, useEffect, useRef, useState } from "react";
import type { KeyboardEvent, ReactElement, ReactNode } from "react";
import styles from "./selectField.module.css";

interface SelectFieldOption {
  value: string;
  label: ReactNode;
  disabled: boolean;
}

interface SelectFieldProps {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  className?: string;
  children: ReactNode;
}

export function SelectField({ id, value, onChange, disabled = false, className, children }: SelectFieldProps) {
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(value);
  const rootRef = useRef<HTMLDivElement | null>(null);

  const options: SelectFieldOption[] = [];
  Children.forEach(children, (child) => {
    if (isValidElement(child) && (child as ReactElement).type === "option") {
      const props = (child as ReactElement<{ value?: string; disabled?: boolean; children?: ReactNode }>).props;
      if (typeof props.value === "string") {
        options.push({ value: props.value, label: props.children ?? props.value, disabled: Boolean(props.disabled) });
      }
    }
  });

  const selected = options.find((option) => option.value === value);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        rootRef.current?.querySelector("button")?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const move = (step: number) => {
    const enabled = options.filter((option) => !option.disabled);
    if (enabled.length === 0) return;
    const index = enabled.findIndex((option) => option.value === highlight);
    const next = enabled[(index + step + enabled.length) % enabled.length];
    setHighlight(next.value);
  };

  const choose = (option: SelectFieldOption) => {
    if (option.disabled) return;
    onChange(option.value);
    setOpen(false);
    rootRef.current?.querySelector("button")?.focus();
  };

  const onControlKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (disabled || open) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setHighlight(value);
      setOpen(true);
    }
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      move(1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      move(-1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      const target = options.find((option) => option.value === highlight);
      if (target) choose(target);
    }
  };

  return (
    <div ref={rootRef} className={[styles.field, className].filter(Boolean).join(" ")}>
      <button type="button" id={id} className={`${styles.control} ${open ? styles.open : ""}`}
        disabled={disabled} aria-haspopup="listbox" aria-expanded={open}
        onClick={() => {
          if (disabled) return;
          setHighlight(value);
          setOpen((current) => !current);
        }}
        onKeyDown={onControlKeyDown}>
        <span className={styles.value}>{selected?.label ?? value}</span>
        <span className={styles.arrow} aria-hidden="true">▾</span>
      </button>
      {open && (
        <ul className={styles.menu} role="listbox" tabIndex={-1} autoFocus onKeyDown={onMenuKeyDown}>
          {options.map((option) => (
            <li key={option.value} role="option" aria-selected={option.value === value}
              aria-disabled={option.disabled || undefined}
              className={[
                styles.option,
                option.value === value ? styles.selected : "",
                option.value === highlight ? styles.highlighted : "",
                option.disabled ? styles.disabled : "",
              ].filter(Boolean).join(" ")}
              onMouseEnter={() => {
                if (!option.disabled) setHighlight(option.value);
              }}
              onClick={(event) => {
                event.preventDefault();
                choose(option);
              }}>
              {option.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
