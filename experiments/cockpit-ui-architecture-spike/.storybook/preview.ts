import type { Preview } from "@storybook/react-vite";
import "../src/styles.css";

const preview: Preview = {
  parameters: {
    layout: "fullscreen",
    a11y: {
      test: "error",
    },
    viewport: {
      options: {
        desktop: { name: "Desktop 1440", styles: { width: "1440px", height: "960px" } },
        tablet: { name: "Tablet 1024", styles: { width: "1024px", height: "820px" } },
        mobile: { name: "Mobile 390", styles: { width: "390px", height: "844px" } },
      },
    },
  },
};

export default preview;
