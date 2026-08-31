import {
  Button as AriaButton,
  type ButtonProps as AriaButtonProps,
} from "react-aria-components";
import type { ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "quiet" | "danger";
type ButtonSize = "small" | "medium";

export interface ButtonProps extends Omit<AriaButtonProps, "className"> {
  className?: string;
  variant?: ButtonVariant;
  size?: ButtonSize;
}

function classes(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}

export function Button({
  className,
  variant = "secondary",
  size = "medium",
  ...props
}: ButtonProps) {
  return (
    <AriaButton
      {...props}
      className={classes(
        "ui-button",
        `ui-button--${variant}`,
        `ui-button--${size}`,
        className,
      )}
    />
  );
}

export function IconButton({
  label,
  children,
  className,
  variant = "secondary",
  size = "medium",
  ...props
}: Omit<ButtonProps, "aria-label" | "children"> & {
  label: string;
  children: ReactNode;
}) {
  return (
    <Button
      {...props}
      aria-label={label}
      className={classes("ui-icon-button", className)}
      variant={variant}
      size={size}
    >
      {children}
    </Button>
  );
}
