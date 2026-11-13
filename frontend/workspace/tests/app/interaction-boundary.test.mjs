import assert from "node:assert/strict";
import test from "node:test";
import { interactionViolations } from "../../scripts/check-architecture.mjs";

test("only shared primitives may import the single behavior library or its underlying packages", () => {
  for (const source of ["radix-ui", "@radix-ui/react-dialog", "../../node_modules/radix-ui/dist/index.mjs",
    "@tanstack/react-virtual", "react-resizable-panels"]) {
    for (const path of ["src/surfaces/space/test.tsx", "../client/src/ui/primitives/test.tsx", "../web/src/mobile-next/test.tsx"]) {
      assert.equal(interactionViolations(path, `import { Dialog } from "${source}";`).length, 1, `${path}: ${source}`);
    }
    assert.deepEqual(interactionViolations("src/ui/primitives/overlays.tsx", `import { Dialog } from "${source}";`), []);
  }
});

test("surfaces and chrome cannot reintroduce handwritten modals or menus", () => {
  for (const content of ['<dialog open />', '<section role="alertdialog">', '<div\n role="dialog">', '<aside role="menu">',
    'window.confirm("confirm")', 'panel.showModal()']) {
    assert.equal(interactionViolations("src/surfaces/work/test.tsx", content).length, 1, content);
  }
  assert.deepEqual(interactionViolations("src/surfaces/work/test.tsx", '<Dialog open title="Confirm" role="alertdialog" />'), []);
});
