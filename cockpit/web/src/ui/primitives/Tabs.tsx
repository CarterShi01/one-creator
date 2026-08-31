import {
  Tab,
  TabList,
  TabPanel,
  Tabs,
  ToggleButton,
  ToggleButtonGroup,
  type Key,
  type Selection,
} from "react-aria-components";
import type { ReactNode } from "react";

export interface PageTabItem {
  key: string;
  label: string;
  badge?: number;
  hint?: string;
}

export function PageTabs({
  items,
  selectedKey,
  onSelectionChange,
  ariaLabel,
  children,
}: {
  items: PageTabItem[];
  selectedKey: string;
  onSelectionChange: (key: string) => void;
  ariaLabel: string;
  children: ReactNode;
}) {
  const select = (key: Key) => onSelectionChange(String(key));
  return (
    <Tabs className="ui-page-tabs" selectedKey={selectedKey} onSelectionChange={select}>
      <TabList className="ui-page-tab-list" aria-label={ariaLabel} items={items}>
        {(item) => (
          <Tab id={item.key} className="ui-page-tab">
            <span>{item.label}</span>
            {item.badge ? <span className="ui-page-tab-badge">{item.badge}</span> : null}
          </Tab>
        )}
      </TabList>
      {items.map((item) => (
        <TabPanel key={item.key} id={item.key} className="ui-page-tab-panel">
          {item.key === selectedKey ? children : null}
        </TabPanel>
      ))}
    </Tabs>
  );
}

export function Segment({
  items,
  value,
  onChange,
  ariaLabel,
}: {
  items: PageTabItem[];
  value: string;
  onChange: (value: string) => void;
  ariaLabel: string;
}) {
  const select = (keys: Selection) => {
    if (keys === "all") return;
    const next = [...keys][0];
    if (next != null) onChange(String(next));
  };
  return (
    <ToggleButtonGroup
      className="ui-segment"
      aria-label={ariaLabel}
      selectionMode="single"
      disallowEmptySelection
      selectedKeys={new Set([value])}
      onSelectionChange={select}
    >
      {items.map((item) => (
        <ToggleButton
          key={item.key}
          id={item.key}
          aria-label={item.hint ? `${item.label}：${item.hint}` : item.label}
        >
          {item.label}
          {item.badge ? <span className="ui-segment-badge">{item.badge}</span> : null}
        </ToggleButton>
      ))}
    </ToggleButtonGroup>
  );
}
