import type { Meta, StoryObj } from "@storybook/react-vite";
import { App } from "./App";

const meta = {
  title: "Architecture Review/Cockpit UI Spike",
  component: App,
  parameters: {
    layout: "fullscreen",
  },
} satisfies Meta<typeof App>;

export default meta;
type Story = StoryObj<typeof meta>;

export const StandardOperations: Story = {
  args: { initialPage: "assistant", initialTab: "automation" },
};

export const TreeBrowser: Story = {
  args: { initialPage: "system", initialTab: "files" },
};

export const EmbeddedWorkbench: Story = {
  args: { initialPage: "workbench", initialTab: "execution" },
};
