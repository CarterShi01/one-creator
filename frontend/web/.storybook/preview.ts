import type { Preview } from "@storybook/react-vite";
import "../../workspace/src/design/styles/framework.css";
import "../../workspace/src/design/styles/tokens.css";
import "../../workspace/src/design/styles/patternfly-theme.css";
import "../../workspace/src/design/styles/global.css";
import "../../workspace/src/design/styles/controls.css";
import "../../workspace/src/floorplans/floorplans.css";
import "../../workspace/src/ui/patterns/patterns.css";

const preview: Preview = {
  parameters: {
    layout: "fullscreen",
    a11y: { test: "error" },
  },
};

export default preview;
