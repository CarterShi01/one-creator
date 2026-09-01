import type { Preview } from "@storybook/react-vite";
import "../src/design/styles/framework.css";
import "../src/design/styles/tokens.css";
import "../src/design/styles/patternfly-theme.css";
import "../src/design/styles/global.css";
import "../src/floorplans/floorplans.css";
import "../src/ui/patterns/patterns.css";

const preview: Preview = {
  parameters: {
    layout: "fullscreen",
    a11y: { test: "error" },
  },
};

export default preview;
