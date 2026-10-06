"use client";

import { Children, isValidElement, useEffect, useId, useRef, useState } from "react";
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
  const generatedId = useId();
  const controlId = id ?? generatedId;
  const listboxId = `${controlId}-listbox`;
  const optionDomId = (index: number) => `${listboxId}-option-${index}`;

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
  const activeIndex = options.findIndex((option) => option.value === highlight && !option.disabled);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const move = (step: number) => {
    const enabled = options.filter((option) => !option.disabled);
    if (enabled.length === 0) return;
    const index = enabled.findIndex((option) => option.value === highlight);
    const nextIndex = index < 0
      ? (step > 0 ? 0 : enabled.length - 1)
      : (index + step + enabled.length) % enabled.length;
    setHighlight(enabled[nextIndex].value);
  };

  const choose = (option: SelectFieldOption) => {
    if (option.disabled) return;
    onChange(option.value);
    setOpen(false);
  };

  const onControlKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;
    const key = event.key;
    if (!open) {
      if (!["ArrowDown", "ArrowUp", "Home", "End", "Enter", " "].includes(key)) return;
      event.preventDefault();
      const enabled = options.filter((option) => !option.disabled);
      if (enabled.length === 0) {
        setOpen(true);
        return;
      }
      const selectedIndex = enabled.findIndex((option) => option.value === value);
      const currentIndex = selectedIndex < 0 ? 0 : selectedIndex;
      if (key === "ArrowDown") {
        setHighlight(enabled[(currentIndex + 1) % enabled.length].value);
      } else if (key === "ArrowUp") {
        setHighlight(enabled[(currentIndex - 1 + enabled.length) % enabled.length].value);
      } else if (key === "Home") {
        setHighlight(enabled[0].value);
      } else if (key === "End") {
        setHighlight(enabled[enabled.length - 1].value);
      } else {
        setHighlight(enabled[currentIndex].value);
      }
      setOpen(true);
      return;
    }
    if (key === "ArrowDown") {
      event.preventDefault();
      move(1);
    } else if (key === "ArrowUp") {
      event.preventDefault();
      move(-1);
    } else if (key === "Home") {
      event.preventDefault();
      const first = options.find((option) => !option.disabled);
      if (first) setHighlight(first.value);
    } else if (key === "End") {
      event.preventDefault();
      const enabled = options.filter((option) => !option.disabled);
      if (enabled.length > 0) setHighlight(enabled[enabled.length - 1].value);
    } else if (key === "Enter" || key === " ") {
      event.preventDefault();
      const target = options.find((option) => option.value === highlight);
      if (target) choose(target);
    } else if (key === "Escape") {
      event.preventDefault();
      setOpen(false);
    } else if (key === "Tab") {
      setOpen(false);
    }
  };

  return (
    <div ref={rootRef} className={[styles.field, className].filter(Boolean).join(" ")}>
      <div onBlur={(event) => {
        if (!rootRef.current?.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}>
        <button type="button" id={controlId} className={`${styles.control} ${open ? styles.open : ""}`}
          disabled={disabled} role="combobox" aria-haspopup="listbox" aria-expanded={open}
          aria-controls={listboxId}
          aria-activedescendant={open && activeIndex >= 0 ? optionDomId(activeIndex) : undefined}
          onClick={() => {
            if (disabled) return;
            setHighlight(value);
            setOpen((current) => !current);
          }}
          onKeyDown={onControlKeyDown}>
          <span className={styles.value}>{selected?.label ?? value}</span>
          <span className={styles.arrow} aria-hidden="true">▾</span>
        </button>
      </div>
      <ul id={listboxId} aria-labelledby={controlId} hidden={!open} className={styles.menu} role="listbox">
        {options.map((option, index) => (
          <li id={optionDomId(index)} key={option.value} role="option" aria-selected={option.value === value}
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
            onMouseDown={(event) => {
              // Keep focus on the combobox so the blur-close wrapper does not
              // hide the listbox between mousedown and click.
              event.preventDefault();
            }}
            onClick={(event) => {
              event.preventDefault();
              choose(option);
            }}>
            {option.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
