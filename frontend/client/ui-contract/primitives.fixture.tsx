import { createRoot } from "react-dom/client";
import { useState } from "react";
import { AccessibleTree, ComboBox, ContextMenu, Dialog, InlineEdit, Menu, SplitPane, Tooltip, VirtualList } from "@/ui/primitives";
import "@/design/styles/framework.css";
import "@/design/styles/tokens.css";
import "@/design/styles/global.css";
import "@/design/styles/controls.css";
import "@/ui/patterns/patterns.css";

const count = Number(new URLSearchParams(location.search).get("count")) || 1000;
const rows = Array.from({ length: count }, (_, index) => ({ id: `row-${index}`, depth: 0, label: `条目 ${index}`, disabled: index === 1 }));
function Fixture() {
  const [dialog, setDialog] = useState(false), [mode, setMode] = useState("tree");
  const [selected, setSelected] = useState(""), [title, setTitle] = useState("原名称"), [failure, setFailure] = useState(false);
  return <main style={{ padding: 16 }}>
    <h1>统一控件验收</h1>
    <button onClick={() => setDialog(true)}>打开对话框</button>
    <Dialog open={dialog} onOpenChange={setDialog} title="控件对话框"><label>名称<input /></label><button onClick={() => setDialog(false)}>关闭</button></Dialog>
    <Menu label="操作菜单" trigger={<button>菜单</button>} items={[{ id: "disabled", label: "不可用", disabled: true }, { id: "choose", label: "选择第一项", onSelect: () => setSelected("menu") }]} />
    <Tooltip text="这是提示"><button>查看提示</button></Tooltip>
    <ComboBox label="列表类型" value={mode} options={[{ value: "tree", label: "树" }, { value: "list", label: "列表" }]} onChange={setMode} />
    <label><input type="checkbox" checked={failure} onChange={(event) => setFailure(event.target.checked)} />模拟保存失败</label>
    <InlineEdit value={title} label="名称" onSave={async (value) => { if (failure) throw new Error("fixture rejection"); setTitle(value); }} />
    <p role="status">已选：{selected}</p>
    <ContextMenu label="右键操作" items={[{ id: "select", label: "右键选择", onSelect: () => setSelected("context") }]}><button>右键目标</button></ContextMenu>
    <SplitPane label="验收分栏" primary={<p>主内容</p>} secondary={<p>详情内容</p>} />
    {mode === "tree" ? <AccessibleTree rows={rows} label="验收树" onSelect={setSelected} onToggle={() => {}} />
      : <VirtualList items={rows} itemKey={(row) => row.id} label="验收列表" estimateSize={44}>
        {(row) => <button style={{ width: "100%", height: 44 }} onClick={() => setSelected(row.id)}>{row.label}</button>}
      </VirtualList>}
  </main>;
}
const root = document.getElementById("root");
if (!root) throw new Error("Missing primitive acceptance root");
createRoot(root).render(<Fixture />);
