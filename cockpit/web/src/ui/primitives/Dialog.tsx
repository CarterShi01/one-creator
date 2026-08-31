import {
  Dialog as AriaDialog,
  Heading,
  Modal,
  ModalOverlay,
} from "react-aria-components";
import type { ReactNode } from "react";

export function Dialog({
  isOpen,
  onOpenChange,
  title,
  description,
  children,
  footer,
  size = "medium",
  placement = "center",
  isDismissable = true,
}: {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: (close: () => void) => ReactNode;
  size?: "small" | "medium" | "large";
  placement?: "center" | "top" | "drawer";
  isDismissable?: boolean;
}) {
  return (
    <ModalOverlay
      className={`ui-modal-overlay ui-modal-overlay--${placement}`}
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      isDismissable={isDismissable}
    >
      <Modal className={`ui-dialog-modal ui-dialog-modal--${size} ui-dialog-modal--${placement}`}>
        <AriaDialog className="ui-dialog">
          {({ close }) => (
            <>
              <header className="ui-dialog-header">
                <Heading slot="title">{title}</Heading>
                {description ? <p>{description}</p> : null}
              </header>
              <div className="ui-dialog-body">{children}</div>
              {footer ? <footer className="ui-dialog-footer">{footer(close)}</footer> : null}
            </>
          )}
        </AriaDialog>
      </Modal>
    </ModalOverlay>
  );
}
