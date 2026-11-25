import { Dialog as DialogBehavior, DropdownMenu, ContextMenu as ContextBehavior, Popover as PopoverBehavior, Tooltip as TooltipBehavior, Select } from "radix-ui";
import { Fragment, useId, useRef, useState, type ComponentProps, type ReactElement, type ReactNode, type RefObject } from "react";
import "./primitives.css";

export function Dialog({ open, onOpenChange, title, children, className = "", initialFocus, container, modal = true, ...props }: {
  readonly open: boolean; readonly onOpenChange: (open: boolean) => void; readonly title: string;
  readonly children: ReactNode; readonly className?: string; readonly initialFocus?: RefObject<HTMLElement | null>;
  readonly container?: HTMLElement | null;
  readonly modal?: boolean;
} & Omit<ComponentProps<typeof DialogBehavior.Content>, "children" | "title" | "asChild">) {
  const previous = useRef<HTMLElement | null>(null);
  const outside = useRef(false);
  return <DialogBehavior.Root open={open} onOpenChange={onOpenChange} modal={modal}>
    <DialogBehavior.Portal container={container}>{modal ? <DialogBehavior.Overlay className="oc-overlay" /> : null}
      <DialogBehavior.Content {...props} className={`oc-dialog ${className}`} data-primitive-dialog
        aria-describedby={undefined} onOpenAutoFocus={(event) => {
          const active = document.activeElement;
          outside.current = false;
          if (active instanceof HTMLElement && !(event.target instanceof Element && event.target.contains(active))) previous.current = active;
          props.onOpenAutoFocus?.(event);
          if (!event.defaultPrevented && initialFocus?.current) { event.preventDefault(); initialFocus.current.focus(); }
        }} onCloseAutoFocus={(event) => {
          props.onCloseAutoFocus?.(event);
          if (!event.defaultPrevented) {
            event.preventDefault();
            if ((modal || !outside.current) && previous.current?.isConnected) previous.current.focus({ preventScroll: true });
          }
        }} onInteractOutside={(event) => {
          outside.current = true;
          props.onInteractOutside?.(event);
        }}>
        <DialogBehavior.Title asChild><span className="oc-visually-hidden">{title}</span></DialogBehavior.Title>
        {children}
      </DialogBehavior.Content>
    </DialogBehavior.Portal>
  </DialogBehavior.Root>;
}

export interface MenuItem {
  readonly id: string; readonly label: string; readonly disabled?: boolean;
  readonly onSelect?: () => void; readonly href?: string; readonly shortcut?: string;
  /** A quiet note after the label, e.g. where the item opens. */
  readonly detail?: string;
  /** Draw a line above this item, starting a new group. */
  readonly separated?: boolean;
  /** A destructive item is drawn in the critical colour. */
  readonly tone?: "danger";
}
export function Menu({ trigger, items, label, header, side = "bottom", align = "end", className = "", open, onOpenChange }: {
  readonly trigger: ReactElement; readonly items: readonly MenuItem[]; readonly label: string;
  readonly header?: ReactNode; readonly side?: "top" | "bottom"; readonly align?: "start" | "end";
  readonly className?: string; readonly open?: boolean; readonly onOpenChange?: (open: boolean) => void;
}) {
  const source = useRef<HTMLButtonElement>(null);
  const select = (item: MenuItem) => { source.current?.focus({ preventScroll: true }); item.onSelect?.(); };
  return <DropdownMenu.Root open={open} onOpenChange={onOpenChange} modal={false}><DropdownMenu.Trigger ref={source} asChild>{trigger}</DropdownMenu.Trigger>
    <DropdownMenu.Portal><DropdownMenu.Content className={`oc-menu ${className}`} aria-label={label} side={side} align={align} sideOffset={8} collisionPadding={12}>
      {header ? <DropdownMenu.Label className="oc-menu__header">{header}</DropdownMenu.Label> : null}
      {items.map((item) => <Fragment key={item.id}>
        {item.separated ? <DropdownMenu.Separator className="oc-menu__separator" /> : null}
        {item.href
        ? <DropdownMenu.Item asChild disabled={item.disabled} onSelect={() => select(item)}><a href={item.href}>{item.label}{item.detail ? <small>{item.detail}</small> : null}</a></DropdownMenu.Item>
        : <DropdownMenu.Item asChild disabled={item.disabled} onSelect={() => select(item)}>
          <button type="button" disabled={item.disabled} data-tone={item.tone}>{item.label}{item.detail ? <small>{item.detail}</small> : null}{item.shortcut ? <kbd>{item.shortcut}</kbd> : null}</button>
        </DropdownMenu.Item>}</Fragment>)}
    </DropdownMenu.Content></DropdownMenu.Portal>
  </DropdownMenu.Root>;
}
/** One line of a `ChoiceMenu`: a name, a sentence under it and an optional badge. */
export interface ChoiceItem {
  readonly id: string;
  readonly label: string;
  readonly detail?: string;
  readonly badge?: string;
}
/**
 * A menu of ways to do one thing. Each line has a name and a sentence; the
 * footer shows what the highlighted line will do (`footer(id)`), so a person
 * sees the result before choosing. Keyboard: arrows move, Enter chooses,
 * Escape closes and returns focus to the trigger.
 */
export function ChoiceMenu({ trigger, items, label, footer, onChoose, open, onOpenChange, className = "" }: {
  readonly trigger: ReactElement; readonly items: readonly ChoiceItem[]; readonly label: string;
  readonly footer?: (id: string) => ReactNode; readonly onChoose: (id: string) => void;
  readonly open?: boolean; readonly onOpenChange?: (open: boolean) => void; readonly className?: string;
}) {
  const [highlighted, setHighlighted] = useState(items[0]?.id ?? "");
  return <DropdownMenu.Root open={open} onOpenChange={(next) => { if (next) setHighlighted(items[0]?.id ?? ""); onOpenChange?.(next); }} modal={false}>
    <DropdownMenu.Trigger asChild>{trigger}</DropdownMenu.Trigger>
    <DropdownMenu.Portal><DropdownMenu.Content className={`oc-menu oc-choice-menu ${className}`} aria-label={label} side="bottom" align="start"
      sideOffset={6} collisionPadding={12}>
      {items.map((item) => <DropdownMenu.Item key={item.id} asChild onSelect={() => onChoose(item.id)} onFocus={() => setHighlighted(item.id)}>
        <button type="button" className="oc-choice-menu__item" data-highlighted-choice={highlighted === item.id || undefined}>
          <span className="oc-choice-menu__label">{item.label}{item.badge ? <em>{item.badge}</em> : null}</span>
          {item.detail ? <small>{item.detail}</small> : null}
        </button>
      </DropdownMenu.Item>)}
      {/* A menu may hold only items: the preview is a disabled item, skipped by the keyboard, read as what will be copied. */}
      {footer ? <DropdownMenu.Item disabled className="oc-choice-menu__footer" onSelect={(event) => event.preventDefault()}>
        <span className="oc-visually-hidden">将复制：</span>{footer(highlighted)}</DropdownMenu.Item> : null}
    </DropdownMenu.Content></DropdownMenu.Portal>
  </DropdownMenu.Root>;
}
export function ContextMenu({ children, items, label }: {
  readonly children: ReactElement; readonly items: readonly MenuItem[]; readonly label: string;
}) {
  return <ContextBehavior.Root><ContextBehavior.Trigger asChild>{children}</ContextBehavior.Trigger>
    <ContextBehavior.Portal><ContextBehavior.Content className="oc-menu" aria-label={label} collisionPadding={12}>
      {items.map((item) => <ContextBehavior.Item key={item.id} asChild disabled={item.disabled} onSelect={item.onSelect}>
        <button type="button" disabled={item.disabled}>{item.label}{item.shortcut ? <kbd>{item.shortcut}</kbd> : null}</button>
      </ContextBehavior.Item>)}
    </ContextBehavior.Content></ContextBehavior.Portal>
  </ContextBehavior.Root>;
}
export function Popover({ anchor, children, open, onOpenChange, label, className = "" }: {
  readonly anchor: ReactElement; readonly children: ReactNode; readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void; readonly label: string; readonly className?: string;
}) {
  return <PopoverBehavior.Root open={open} onOpenChange={onOpenChange}>
    <PopoverBehavior.Anchor asChild>{anchor}</PopoverBehavior.Anchor>
    <PopoverBehavior.Portal><PopoverBehavior.Content className={`oc-popover ${className}`} aria-label={label}
      align="end" sideOffset={8} collisionPadding={12} onOpenAutoFocus={(event) => event.preventDefault()}
      onCloseAutoFocus={(event) => event.preventDefault()}>{children}</PopoverBehavior.Content></PopoverBehavior.Portal>
  </PopoverBehavior.Root>;
}
export function Tooltip({ children, text }: { readonly children: ReactElement; readonly text: string }) {
  return <TooltipBehavior.Provider delayDuration={500}><TooltipBehavior.Root><TooltipBehavior.Trigger asChild>{children}</TooltipBehavior.Trigger>
    <TooltipBehavior.Portal><TooltipBehavior.Content className="oc-tooltip" sideOffset={6} collisionPadding={12}>
      {text}<TooltipBehavior.Arrow className="oc-tooltip__arrow" />
    </TooltipBehavior.Content></TooltipBehavior.Portal>
  </TooltipBehavior.Root></TooltipBehavior.Provider>;
}
/**
 * A tooltip with structured content: opens on hover and on keyboard focus,
 * never takes focus, and is described to assistive technology by its trigger.
 */
export function HoverCard({ children, content, className = "", label }: {
  readonly children: ReactElement; readonly content: ReactNode; readonly className?: string; readonly label?: string;
}) {
  return <TooltipBehavior.Provider delayDuration={300} skipDelayDuration={200}><TooltipBehavior.Root>
    <TooltipBehavior.Trigger asChild>{children}</TooltipBehavior.Trigger>
    <TooltipBehavior.Portal><TooltipBehavior.Content className={`oc-hover-card ${className}`} aria-label={label}
      side="bottom" align="start" sideOffset={6} collisionPadding={12}>{content}</TooltipBehavior.Content></TooltipBehavior.Portal>
  </TooltipBehavior.Root></TooltipBehavior.Provider>;
}
export function ComboBox({ label, value, options, onChange, disabled }: {
  readonly label: string; readonly value: string;
  readonly options: readonly { readonly value: string; readonly label: string; readonly disabled?: boolean }[];
  readonly onChange: (value: string) => void; readonly disabled?: boolean;
}) {
  const id = useId(), index = options.findIndex((option) => option.value === value);
  return <Select.Root value={index < 0 ? "" : String(index)} disabled={disabled}
    onValueChange={(selected) => {
      const option = options[Number(selected)];
      if (!option) throw new RangeError("Unknown combination option");
      onChange(option.value);
    }}>
    <Select.Trigger className="oc-combobox" aria-label={label} aria-controls={id}><Select.Value placeholder="请选择" /><Select.Icon aria-hidden>⌄</Select.Icon></Select.Trigger>
    <Select.Portal><Select.Content id={id} className="oc-menu oc-combobox__options" position="popper" sideOffset={4} collisionPadding={12}>
      <Select.ScrollUpButton aria-label="向上滚动">⌃</Select.ScrollUpButton><Select.Viewport>
        {options.map((option, position) => <Select.Item key={option.value} value={String(position)} disabled={option.disabled} className="oc-combobox__option">
          <Select.ItemText>{option.label}</Select.ItemText><Select.ItemIndicator aria-hidden>✓</Select.ItemIndicator>
        </Select.Item>)}
      </Select.Viewport><Select.ScrollDownButton aria-label="向下滚动">⌄</Select.ScrollDownButton>
    </Select.Content></Select.Portal>
  </Select.Root>;
}
