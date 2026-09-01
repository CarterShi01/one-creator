import type { Meta, StoryObj } from "@storybook/react-vite";
import { DeploymentProbeView } from "./DeploymentProbeView";

const meta = {
  title: "M1/Deployment probe",
  component: DeploymentProbeView,
  parameters: { layout: "fullscreen" },
  args: {
    channel: "next",
    buildRevision: "3d1dac89",
    overallState: "passed",
    legacyHref: "https://oc.enjoyapier.cloud",
    onRetry: () => undefined,
    lines: [
      { label: "Next bundle", state: "passed", detail: "revision 3d1dac89" },
      { label: "Panel API", state: "passed", detail: "已连接 · OC App facade" },
      { label: "Principal", state: "passed", detail: "founder:owner" },
      { label: "Legacy isolation", state: "passed", detail: "独立 origin；没有导入 Legacy UI" },
    ],
  },
} satisfies Meta<typeof DeploymentProbeView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Passed: Story = {};

export const Failed: Story = {
  args: {
    overallState: "failed",
    lines: [
      { label: "Next bundle", state: "passed", detail: "revision 3d1dac89" },
      { label: "Panel API", state: "failed", detail: "/health 返回 HTTP 502" },
      { label: "Principal", state: "failed", detail: "/me 返回 HTTP 502" },
      { label: "Legacy isolation", state: "passed", detail: "独立 origin；没有导入 Legacy UI" },
    ],
  },
};

export const Checking: Story = {
  args: {
    overallState: "checking",
    lines: [
      { label: "Next bundle", state: "passed", detail: "revision local" },
      { label: "Panel API", state: "checking", detail: "正在验证" },
      { label: "Principal", state: "checking", detail: "正在验证" },
      { label: "Legacy isolation", state: "passed", detail: "独立 origin；没有导入 Legacy UI" },
    ],
  },
};
